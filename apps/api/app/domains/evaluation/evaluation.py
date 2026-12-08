"""Build a reproducible per-case artifact for the synthetic development fixture."""

import hashlib
import json
import math
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import cast

from pydantic import ValidationError

from app.ai_gateway import GatewayUnavailable
from app.domains.evaluation.experiment_manifest import experiment_manifest
from app.grounded_analysis import (
    EMBEDDING_DIMENSIONS,
    PROMPT,
    QUERY_INSTRUCTION,
    REPRESENTATION_VERSION,
    RETRIEVAL_CANDIDATE_LIMIT,
    RETRIEVAL_TOP_K,
    RRF_K,
    EmbeddingProvider,
    Output,
    embed_bounded,
    rank_candidates,
    retrieval_text,
    validate_citations,
)
from app.models import now

CompletionProvider = Callable[[str], str]
CLASSIFICATIONS = (
    "IN_SCOPE",
    "POTENTIAL_SCOPE_ADDITION",
    "CONFLICT",
    "AMBIGUOUS",
    "INSUFFICIENT_EVIDENCE",
)
RETRIEVAL_METHODS = ("lexical", "semantic", "hybrid")


class EvaluationStopped(Exception):
    pass


class RetrievalOnlyComplete(Exception):
    """Skip completion while retaining the case's retrieval and timing records."""


class EvaluationProviderBlocked(Exception):
    """No provider request is attempted after a non-retryable failure."""


def _classification_metrics(
    expected: list[str], predicted: list[str], labels: tuple[str, ...] = CLASSIFICATIONS
) -> dict[str, object]:
    if len(expected) != len(predicted) or not expected:
        raise ValueError("Classification metrics require equal, non-empty predictions")
    if any(label not in labels for label in [*expected, *predicted]):
        raise ValueError("Classification metrics contain an unsupported label")

    per_class: dict[str, dict[str, float | int]] = {}
    confusion = {label: {candidate: 0 for candidate in labels} for label in labels}
    for actual, result in zip(expected, predicted, strict=True):
        confusion[actual][result] += 1

    f1_scores: list[float] = []
    for label in labels:
        true_positive = confusion[label][label]
        false_positive = sum(confusion[actual][label] for actual in labels if actual != label)
        false_negative = sum(confusion[label][result] for result in labels if result != label)
        support = true_positive + false_negative
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        recall = true_positive / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
        }
        f1_scores.append(f1)

    correct = sum(actual == result for actual, result in zip(expected, predicted, strict=True))
    report: dict[str, object] = {
        "cases_scored": len(expected),
        "accuracy": correct / len(expected),
        "macro_precision": sum(float(row["precision"]) for row in per_class.values()) / len(labels),
        "macro_recall": sum(float(row["recall"]) for row in per_class.values()) / len(labels),
        "macro_f1": sum(f1_scores) / len(labels),
        "per_class": per_class,
        "confusion_matrix": confusion,
    }
    return report


def _retrieval_metrics(
    cases: list[dict[str, object]],
    predictions: list[dict[str, object]],
    method: str,
) -> dict[str, object]:
    prediction_by_id = {str(row["case_id"]): row for row in predictions}
    recalls_by_k: dict[int, list[float]] = {1: [], 3: [], 5: []}
    reciprocal_ranks: list[float] = []
    discounted_gains: list[float] = []
    precisions_by_k: dict[int, list[float]] = {1: [], 3: [], 5: []}
    hits = 0
    for case in cases:
        relevant_requirement_ids = case.get("relevant_requirement_version_ids")
        if isinstance(relevant_requirement_ids, list) and relevant_requirement_ids:
            gold = {str(value) for value in relevant_requirement_ids}
            ranking_key = "requirement_code"
        else:
            gold = set(cast(list[str], case["gold_evidence_span_ids"]))
            ranking_key = "source_span_id"
        if not gold:
            continue
        prediction = prediction_by_id.get(str(case["id"]), {})
        rankings = prediction.get("retrieval_rankings")
        if isinstance(rankings, dict):
            candidate_rows = cast(list[dict[str, object]], rankings.get(method, []))
        else:
            candidate_rows = cast(
                list[dict[str, object]], prediction.get("retrieval_candidates", [])
            )
        ranked_items = []
        seen_items: set[str] = set()
        for row in candidate_rows[:RETRIEVAL_TOP_K]:
            if ranking_key not in row:
                continue
            item = str(row[ranking_key])
            if item not in seen_items:
                seen_items.add(item)
                ranked_items.append(item)
        relevant_ranks = [rank for rank, item in enumerate(ranked_items, 1) if item in gold]
        for k in recalls_by_k:
            retrieved = set(ranked_items[:k]).intersection(gold)
            recalls_by_k[k].append(len(retrieved) / len(gold))
            precisions_by_k[k].append(len(retrieved) / k)
        hits += int(bool(relevant_ranks))
        reciprocal_ranks.append(1 / relevant_ranks[0] if relevant_ranks else 0.0)
        ideal_count = min(len(gold), RETRIEVAL_TOP_K)
        dcg = sum(1 / math.log2(rank + 1) for rank in relevant_ranks)
        idcg = sum(1 / math.log2(rank + 1) for rank in range(1, ideal_count + 1))
        discounted_gains.append(dcg / idcg if idcg else 0.0)

    eligible = len(recalls_by_k[5])
    report: dict[str, object] = {
        "cases_scored": eligible,
        "recall_at_k": {
            str(k): sum(values) / len(values) if values else None
            for k, values in recalls_by_k.items()
        },
        "precision_at_k": {
            str(k): sum(values) / len(values) if values else None
            for k, values in precisions_by_k.items()
        },
        "recall_at_5": (sum(recalls_by_k[5]) / eligible if eligible else None),
        "hit_rate_at_5": hits / eligible if eligible else None,
        "mrr_at_5": sum(reciprocal_ranks) / eligible if eligible else None,
        "ndcg_at_5": sum(discounted_gains) / eligible if eligible else None,
        "interpretation": (
            "Ranking metrics against human-reviewed evidence references; not confidence."
        ),
    }
    return report


def _latency_summary(samples: list[float]) -> dict[str, float | int | None]:
    if not samples:
        return {"samples": 0, "mean_ms": None, "p50_ms": None, "p95_ms": None, "max_ms": None}
    ordered = sorted(samples)
    return {
        "samples": len(ordered),
        "mean_ms": round(sum(ordered) / len(ordered), 3),
        "p50_ms": round(ordered[math.ceil(len(ordered) * 0.50) - 1], 3),
        "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3),
        "max_ms": round(ordered[-1], 3),
    }


def _abstention_metrics(expected: list[str], predicted: list[str]) -> dict[str, object]:
    if len(expected) != len(predicted) or not expected:
        raise ValueError("Abstention metrics require equal, non-empty predictions")
    abstentions = [result == "INSUFFICIENT_EVIDENCE" for result in predicted]
    expected_abstentions = [label == "INSUFFICIENT_EVIDENCE" for label in expected]
    true_abstentions = sum(
        predicted_abstention and expected_abstention
        for predicted_abstention, expected_abstention in zip(
            abstentions, expected_abstentions, strict=True
        )
    )
    false_abstentions = sum(
        predicted_abstention and not expected_abstention
        for predicted_abstention, expected_abstention in zip(
            abstentions, expected_abstentions, strict=True
        )
    )
    missed_abstentions = sum(
        not predicted_abstention and expected_abstention
        for predicted_abstention, expected_abstention in zip(
            abstentions, expected_abstentions, strict=True
        )
    )
    return {
        "abstention_rate": sum(abstentions) / len(abstentions),
        "expected_insufficient_evidence_cases": sum(expected_abstentions),
        "correct_abstentions": true_abstentions,
        "false_abstentions": false_abstentions,
        "missed_abstentions": missed_abstentions,
        "insufficient_evidence_precision": (
            true_abstentions / (true_abstentions + false_abstentions)
            if true_abstentions + false_abstentions
            else 0.0
        ),
        "insufficient_evidence_recall": (
            true_abstentions / (true_abstentions + missed_abstentions)
            if true_abstentions + missed_abstentions
            else 0.0
        ),
    }


def _human_reviewed_held_out(fixture: dict[str, object]) -> bool:
    review = fixture.get("review")
    held_out_of = fixture.get("held_out_of")
    family_id = fixture.get("family_id")
    common_review = bool(
        fixture.get("split") in {"held_out", "test"}
        and fixture.get("review_status") == "human_reviewed"
        and isinstance(review, dict)
        and isinstance(review.get("reviewer"), str)
        and review["reviewer"].strip()
        and isinstance(review.get("reviewed_at"), str)
        and review["reviewed_at"].strip()
        and isinstance(review.get("adjudication"), str)
        and review["adjudication"].strip()
    )
    if not common_review or not isinstance(family_id, str):
        return False
    if fixture.get("synthetic") is True:
        return bool(
            isinstance(held_out_of, list)
            and held_out_of
            and all(isinstance(item, str) and item.strip() for item in held_out_of)
            and family_id not in held_out_of
        )
    cases = fixture.get("cases")
    return bool(
        fixture.get("synthetic") is False
        and isinstance(fixture.get("project_id"), str)
        and isinstance(held_out_of, list)
        and held_out_of
        and all(isinstance(item, str) and item.strip() for item in held_out_of)
        and family_id not in held_out_of
        and isinstance(cases, list)
        and cases
        and all(
            isinstance(case, dict)
            and case.get("review_status") == "human_reviewed"
            and case.get("classification_reviewed") is True
            and isinstance(case.get("review"), dict)
            and case["review"].get("adjudication") == case.get("expected_class")
            and case["review"].get("classification_reviewed") is True
            and case["review"].get("relevance_reviewed") is True
            and case["review"].get("rationale_reviewed") is True
            for case in cases
        )
    )


def evaluate_fixture(
    fixture_path: Path | None,
    embedder: EmbeddingProvider,
    completion: CompletionProvider,
    embedding_model: str,
    completion_model: str,
    provider_name: str = "configured",
    should_continue: Callable[[], bool] | None = None,
    retrieval_only: bool = False,
    classification_method: str = "hybrid",
    candidate_limit: int = RETRIEVAL_CANDIDATE_LIMIT,
    rrf_k: int = RRF_K,
    fixture_data: dict[str, object] | None = None,
    structured_provider: Callable[[str, dict[str, object]], str] | None = None,
) -> dict[str, object]:
    if classification_method not in {*RETRIEVAL_METHODS, "all"}:
        raise ValueError("Unsupported classification retrieval method")
    methods_to_classify = (
        RETRIEVAL_METHODS if classification_method == "all" else (classification_method,)
    )
    primary_method = "hybrid" if classification_method == "all" else classification_method
    can_continue = should_continue or (lambda: True)
    evaluation_started = perf_counter()
    if not can_continue():
        raise EvaluationStopped
    if fixture_data is None:
        if fixture_path is None:
            raise ValueError("An evaluation dataset is required")
        raw_fixture = fixture_path.read_bytes()
        fixture = json.loads(raw_fixture)
    else:
        fixture = fixture_data
        raw_fixture = json.dumps(
            fixture_data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    requirements = cast(list[dict[str, str]], fixture["requirements"])
    cases = cast(list[dict[str, object]], fixture["cases"])
    documents = [
        {
            "id": requirement["code"],
            "code": requirement["code"],
            "title": requirement["code"],
            "content": requirement["quote"],
            "source_quote": requirement["quote"],
            "source_span_id": requirement["span_id"],
            "text": retrieval_text(
                {
                    "title": requirement["code"],
                    "content": requirement["quote"],
                    "source_quote": requirement["quote"],
                }
            ),
        }
        for requirement in requirements
    ]
    embedding_setup_started = perf_counter()
    document_vectors = embed_bounded(
        [retrieval_text(document) for document in documents],
        embedder,
        can_continue,
    )
    embedding_setup_ms = (perf_counter() - embedding_setup_started) * 1000
    embeddings = {
        document["id"]: vector for document, vector in zip(documents, document_vectors, strict=True)
    }
    predictions = []
    class_counts: Counter[str] = Counter()
    candidate_coverage = 0
    candidate_eligible = 0
    citation_valid_count = 0
    cases_with_prediction = 0
    cited_cases = 0
    quality_predictions: list[str] = []
    quality_expected: list[str] = []
    quality_predictions_by_method: dict[str, list[str]] = {
        method: [] for method in methods_to_classify
    }
    quality_expected_by_method: dict[str, list[str]] = {
        method: [] for method in methods_to_classify
    }
    method_prediction_counts = dict.fromkeys(methods_to_classify, 0)
    method_citation_counts = dict.fromkeys(methods_to_classify, 0)
    method_provider_failures = dict.fromkeys(methods_to_classify, 0)
    method_completion_latency: dict[str, list[float]] = {
        method: [] for method in methods_to_classify
    }
    per_case_latency: list[float] = []
    query_embedding_latency: list[float] = []
    retrieval_latency: list[float] = []
    completion_latency: list[float] = []
    faithfulness_evidence_by_case: dict[str, list[dict[str, object]]] = {}
    provider_failure_count = 0
    provider_blocked = False

    for case in cases:
        if not can_continue():
            raise EvaluationStopped
        case_started = perf_counter()
        request_text = str(case["input_text"])
        candidates: list[dict[str, object]] = []
        rankings_by_method: dict[str, list[dict[str, object]]] = {
            "lexical": [],
            "semantic": [],
            "hybrid": [],
        }
        method_prompt_hashes: dict[str, str] = {}
        prediction: dict[str, object] = {
            "case_id": case["id"],
            "request_text": request_text,
            "proposed_label": case["expected_class"],
            "expected_relevant_requirement_version_ids": case.get(
                "relevant_requirement_version_ids", []
            ),
            "predicted_classification": None,
            "citation_valid": None,
            "input_quote": None,
            "requirement_version_id": None,
            "evidence_quote": None,
            "retrieval_candidates": [],
            "retrieval_rankings": rankings_by_method,
            "classification_results": {},
        }
        stage_timings: dict[str, object] = {
            "query_embedding": None,
            "retrieval": None,
            "completion": None,
            "completion_by_method_ms": {},
            "method_prompt_sha256": method_prompt_hashes,
            "total": None,
        }
        try:
            if provider_blocked:
                raise EvaluationProviderBlocked
            stage_started = perf_counter()
            try:
                query_embedding = embed_bounded([QUERY_INSTRUCTION + request_text], embedder)[0]
            finally:
                query_embedding_ms = (perf_counter() - stage_started) * 1000
                stage_timings["query_embedding"] = round(query_embedding_ms, 3)
                query_embedding_latency.append(query_embedding_ms)
            stage_started = perf_counter()
            try:
                rankings = rank_candidates(
                    documents,
                    request_text,
                    query_embedding,
                    embeddings,
                    candidate_limit=candidate_limit,
                    rrf_k=rrf_k,
                )
            finally:
                retrieval_ms = (perf_counter() - stage_started) * 1000
                stage_timings["retrieval"] = round(retrieval_ms, 3)
                retrieval_latency.append(retrieval_ms)
            candidates = rankings[primary_method][:RETRIEVAL_TOP_K]
            faithfulness_evidence_by_case[str(case["id"])] = candidates
            prediction["retrieval_candidates"] = [
                {
                    "requirement_code": candidate["code"],
                    "source_span_id": candidate["source_span_id"],
                    "lexical_rank": candidate["lexical_rank"],
                    "bm25_score": candidate["bm25_score"],
                    "semantic_rank": candidate["semantic_rank"],
                    "cosine_similarity": candidate["cosine_similarity"],
                    "fused_rank": candidate.get("fused_rank"),
                    "rrf_score": candidate.get("rrf_score"),
                }
                for candidate in candidates
            ]
            prediction["retrieval_rankings"] = {
                method: [
                    {
                        "requirement_code": candidate["code"],
                        "source_span_id": candidate["source_span_id"],
                    }
                    for candidate in method_candidates[:RETRIEVAL_TOP_K]
                ]
                for method, method_candidates in rankings.items()
            }
            if retrieval_only:
                prediction["classification_status"] = "not_attempted_retrieval_only"
                prediction["classification_results"] = {
                    method: {"status": "not_attempted_retrieval_only"}
                    for method in methods_to_classify
                }
                raise RetrievalOnlyComplete
            completion_times: dict[str, float | None] = {}
            for method in methods_to_classify:
                method_result: dict[str, object] = {"status": "not_attempted"}
                if provider_blocked:
                    method_result = {
                        "status": "not_attempted_provider_blocked",
                        "error": "Not attempted after a non-retryable provider failure",
                    }
                    cast(dict[str, object], prediction["classification_results"])[method] = (
                        method_result
                    )
                    continue
                method_candidates = rankings[method][:RETRIEVAL_TOP_K]
                prompt_evidence = [
                    {
                        key: candidate[key]
                        for key in ("id", "title", "content", "source_quote", "source_span_id")
                    }
                    for candidate in method_candidates
                ]
                prompt = PROMPT + json.dumps(
                    {"request": request_text, "evidence": prompt_evidence}, ensure_ascii=False
                )
                method_prompt_hashes[method] = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
                if not can_continue():
                    raise EvaluationStopped
                stage_started = perf_counter()
                try:
                    raw_output = completion(prompt)
                    completion_ms = (perf_counter() - stage_started) * 1000
                    completion_times[method] = round(completion_ms, 3)
                    completion_latency.append(completion_ms)
                    method_completion_latency[method].append(completion_ms)
                    if len(raw_output) > 50000:
                        raise ValueError("Provider output exceeds the configured limit")
                    proposals = Output.model_validate_json(raw_output).findings
                    if len(proposals) != 1:
                        raise ValueError("Provider output must contain exactly one finding")
                    proposal = proposals[0]
                    valid, input_cited, cited = validate_citations(
                        proposal, request_text, method_candidates
                    )
                    predicted = proposal.classification if valid else "INSUFFICIENT_EVIDENCE"
                    method_result = {
                        "status": "succeeded",
                        "predicted_classification": predicted,
                        "summary": proposal.summary,
                        "citation_valid": valid,
                        "input_quote": proposal.input_quote if input_cited else None,
                        "requirement_version_id": (
                            proposal.requirement_version_id if valid and cited else None
                        ),
                        "evidence_quote": (proposal.evidence_quote if valid and cited else None),
                        "retrieval_method": method,
                        "latency_ms": completion_times[method],
                    }
                    quality_predictions_by_method[method].append(predicted)
                    quality_expected_by_method[method].append(str(case["expected_class"]))
                    method_prediction_counts[method] += 1
                    method_citation_counts[method] += int(valid)
                    if method == primary_method:
                        prediction.update(
                            {
                                "predicted_classification": predicted,
                                "citation_valid": valid,
                                "input_quote": method_result["input_quote"],
                                "requirement_version_id": method_result["requirement_version_id"],
                                "evidence_quote": method_result["evidence_quote"],
                                "summary": method_result["summary"],
                                "classification_status": "succeeded",
                            }
                        )
                        class_counts[predicted] += 1
                        cases_with_prediction += 1
                        citation_valid_count += int(valid)
                        cited_cases += int(
                            method_result["requirement_version_id"] is not None
                            and method_result["evidence_quote"] is not None
                        )
                        quality_expected.append(str(case["expected_class"]))
                        quality_predictions.append(predicted)
                except GatewayUnavailable as exc:
                    elapsed_ms = (perf_counter() - stage_started) * 1000
                    if method not in completion_times:
                        completion_times[method] = round(elapsed_ms, 3)
                        completion_latency.append(elapsed_ms)
                        method_completion_latency[method].append(elapsed_ms)
                    provider_failure_count += 1
                    method_provider_failures[method] += 1
                    method_result = {
                        "status": "provider_failed",
                        "error": str(exc),
                        "failure": exc.diagnostic(),
                        "latency_ms": completion_times[method],
                    }
                    provider_blocked = not exc.retryable or bool(exc.retry_after)
                except ValidationError:
                    elapsed_ms = (perf_counter() - stage_started) * 1000
                    if method not in completion_times:
                        completion_times[method] = round(elapsed_ms, 3)
                        completion_latency.append(elapsed_ms)
                        method_completion_latency[method].append(elapsed_ms)
                    method_result = {
                        "status": "invalid_structured_output",
                        "error": (
                            "Provider output failed schema or citation validation; "
                            "no prediction saved"
                        ),
                        "latency_ms": completion_times[method],
                    }
                except ValueError:
                    elapsed_ms = (perf_counter() - stage_started) * 1000
                    if method not in completion_times:
                        completion_times[method] = round(elapsed_ms, 3)
                        completion_latency.append(elapsed_ms)
                        method_completion_latency[method].append(elapsed_ms)
                    method_result = {
                        "status": "invalid_output",
                        "error": (
                            "Provider output exceeded limits or did not contain exactly "
                            "one finding; no prediction saved"
                        ),
                        "latency_ms": completion_times[method],
                    }
                cast(dict[str, object], prediction["classification_results"])[method] = (
                    method_result
                )
            stage_timings["completion_by_method_ms"] = completion_times
            stage_timings["completion"] = (
                round(sum(value for value in completion_times.values() if value is not None), 3)
                if completion_times
                else None
            )
            if prediction["predicted_classification"] is None:
                primary_result = cast(
                    dict[str, dict[str, object]], prediction["classification_results"]
                ).get(primary_method, {})
                if primary_result.get("error"):
                    prediction["error"] = primary_result["error"]
                    prediction["classification_status"] = primary_result.get("status")
        except RetrievalOnlyComplete:
            pass
        except EvaluationProviderBlocked:
            prediction["error"] = "Not attempted after a non-retryable provider failure"
            prediction["classification_status"] = "not_attempted_provider_blocked"
            prediction["classification_results"] = {
                method: {"status": "not_attempted_provider_blocked"}
                for method in methods_to_classify
            }
        except GatewayUnavailable as exc:
            provider_failure_count += 1
            prediction["error"] = str(exc)
            prediction["failure"] = exc.diagnostic()
            provider_blocked = not exc.retryable or bool(exc.retry_after)
            prediction["classification_results"] = {
                method: {
                    "status": "provider_failed_before_classification",
                    "error": str(exc),
                    "failure": exc.diagnostic(),
                }
                for method in methods_to_classify
            }
        except ValidationError:
            prediction["error"] = (
                "Provider output failed schema or citation validation; no prediction saved"
            )
            prediction["classification_results"] = {
                method: {"status": "invalid_structured_output", "error": prediction["error"]}
                for method in methods_to_classify
            }
        except ValueError:
            prediction["error"] = (
                "Embedding output was invalid or provider output exceeded limits; "
                "no prediction saved"
            )
            prediction["classification_results"] = {
                method: {"status": "invalid_input_or_output", "error": prediction["error"]}
                for method in methods_to_classify
            }
        finally:
            total_ms = (perf_counter() - case_started) * 1000
            stage_timings["total"] = round(total_ms, 3)
            prediction["stage_timings_ms"] = stage_timings
            per_case_latency.append(total_ms)

        gold_span_ids = cast(list[str], case["gold_evidence_span_ids"])
        if gold_span_ids:
            candidate_eligible += 1
            retrieved_spans = {
                str(candidate["source_span_id"]) for candidate in candidates[:RETRIEVAL_TOP_K]
            }
            candidate_coverage += int(bool(retrieved_spans.intersection(gold_span_ids)))
        predictions.append(prediction)

    config = {
        "provider": provider_name,
        "retrieval_method": f"bm25+{provider_name}+{embedding_model}-rrf-v1",
        "embedding_model": embedding_model,
        "embedding_dimensions": EMBEDDING_DIMENSIONS,
        "completion_model": completion_model,
        "retrieval_top_k": RETRIEVAL_TOP_K,
        "lexical_candidate_limit": candidate_limit,
        "semantic_candidate_limit": candidate_limit,
        "reciprocal_rank_fusion_k": rrf_k,
        "prompt_version": "analysis-v1",
        "prompt_sha256": hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(),
        "generation_settings": {
            "max_output_tokens": 4000,
            "temperature": 0
            if provider_name == "gemini"
            else "provider_default_not_explicitly_configured",
        },
        "executed_prompt_template": PROMPT,
        "query_instruction": QUERY_INSTRUCTION,
        "representation_version": REPRESENTATION_VERSION,
        "retrieval_only": retrieval_only,
        "classification_retrieval_method": classification_method,
    }
    quality_eligible = _human_reviewed_held_out(fixture)
    classification_quality_by_method = {
        method: (
            _classification_metrics(
                quality_expected_by_method[method], quality_predictions_by_method[method]
            )
            if quality_eligible and len(quality_predictions_by_method[method]) == len(cases)
            else None
        )
        for method in methods_to_classify
    }
    abstention_quality_by_method = {
        method: (
            _abstention_metrics(
                quality_expected_by_method[method], quality_predictions_by_method[method]
            )
            if quality_eligible and len(quality_predictions_by_method[method]) == len(cases)
            else None
        )
        for method in methods_to_classify
    }
    classification_quality = classification_quality_by_method[primary_method]
    abstention_quality = abstention_quality_by_method[primary_method]
    classification_coverage_by_method = {}
    citation_validation_by_method = {}
    classification_latency_by_method = {}
    for method in methods_to_classify:
        method_rows: list[dict[str, object]] = []
        for row in predictions:
            results = row.get("classification_results")
            saved_result = results.get(method) if isinstance(results, dict) else None
            method_rows.append(saved_result if isinstance(saved_result, dict) else {})
        completed = method_prediction_counts[method]
        classification_coverage_by_method[method] = {
            "predicted_cases": completed,
            "total_cases": len(cases),
            "ratio": completed / len(cases) if cases else None,
            "failed_cases": sum(
                row.get("status")
                in {
                    "provider_failed",
                    "provider_failed_before_classification",
                    "invalid_structured_output",
                    "invalid_output",
                    "invalid_input_or_output",
                }
                for row in method_rows
            ),
            "not_attempted_cases": sum(
                str(row.get("status", "")).startswith("not_attempted") for row in method_rows
            ),
            "provider_failures": method_provider_failures[method],
        }
        citation_validation_by_method[method] = {
            "valid": method_citation_counts[method],
            "cases_with_prediction": completed,
            "validity_rate": (method_citation_counts[method] / completed if completed else None),
        }
        classification_latency_by_method[method] = _latency_summary(
            method_completion_latency[method]
        )
    retrieval_quality = (
        {
            method: _retrieval_metrics(cases, predictions, method)
            for method in ("lexical", "semantic", "hybrid")
        }
        if quality_eligible
        else None
    )
    provisional_retrieval = {
        method: _retrieval_metrics(cases, predictions, method)
        for method in ("lexical", "semantic", "hybrid")
    }
    for metrics in provisional_retrieval.values():
        metrics["interpretation"] = (
            "Against agent-proposed references, not independently reviewed ground truth."
        )
    report: dict[str, object] = {
        "schema_version": 1,
        "source_manifest": experiment_manifest(),
        "human_citation_support": {
            "reviewed_predictions": 0,
            "supported": None,
            "status": "pending_human_review",
        },
        "dataset": {
            "version": fixture["dataset_version"],
            "sha256": hashlib.sha256(raw_fixture).hexdigest(),
            "family_id": fixture["family_id"],
            "split": fixture["split"],
            "review_status": fixture["review_status"],
            "synthetic": fixture["synthetic"],
        },
        "config": config,
        "config_sha256": hashlib.sha256(
            json.dumps(config, sort_keys=True).encode("utf-8")
        ).hexdigest(),
        "generated_at": now().isoformat(),
        "label_agreement": (
            classification_quality["accuracy"] if classification_quality is not None else None
        ),
        "label_agreement_status": (
            "measured_on_human_reviewed_held_out_data"
            if classification_quality is not None
            else "withheld_pending_human_review_or_held_out_split"
            if not quality_eligible
            else "withheld_incomplete_prediction_coverage"
        ),
        "classification_quality": classification_quality,
        "classification_quality_by_method": classification_quality_by_method,
        "abstention_quality": abstention_quality,
        "abstention_quality_by_method": abstention_quality_by_method,
        "classification_coverage_by_method": classification_coverage_by_method,
        "classification_latency_by_method": classification_latency_by_method,
        "citation_validation_by_method": citation_validation_by_method,
        "retrieval_quality_by_method_at_5": retrieval_quality,
        "provisional_retrieval_metrics_by_method_at_5": provisional_retrieval,
        "prediction_coverage": {
            "predicted_cases": cases_with_prediction,
            "total_cases": len(cases),
            "ratio": cases_with_prediction / len(cases) if cases else None,
        },
        "provisional_candidate_coverage_at_5": {
            "hits": candidate_coverage,
            "eligible_cases": candidate_eligible,
            "ratio": (candidate_coverage / candidate_eligible if candidate_eligible else None),
            "interpretation": "Coverage against agent-proposed references, not ground truth.",
        },
        "predicted_class_counts": dict(sorted(class_counts.items())),
        "citation_validation": {
            "valid": citation_valid_count,
            "cases_with_prediction": cases_with_prediction,
            "validity_rate": (
                citation_valid_count / cases_with_prediction if cases_with_prediction else None
            ),
            "citation_precision": (
                citation_valid_count / cases_with_prediction if cases_with_prediction else 0.0
            ),
            "citation_coverage": (
                cited_cases / cases_with_prediction if cases_with_prediction else 0.0
            ),
            "unsupported_claims": cases_with_prediction - citation_valid_count,
            "interpretation": (
                "Precision and coverage count structural quote/reference validity, "
                "not independently reviewed semantic support."
            ),
        },
        "latency": {
            "total": _latency_summary(per_case_latency),
            "query_embedding": _latency_summary(query_embedding_latency),
            "retrieval": _latency_summary(retrieval_latency),
            "completion": _latency_summary(completion_latency),
            "completion_by_method": classification_latency_by_method,
            "document_embedding_setup_ms": round(embedding_setup_ms, 3),
            "evaluation_elapsed_ms": round((perf_counter() - evaluation_started) * 1000, 3),
            "provider_failures": provider_failure_count,
            "failed_cases": sum("error" in row for row in predictions),
        },
        "failed_cases": [
            {
                "case_id": row["case_id"],
                "status": row.get("classification_status"),
                "error": row.get("error"),
                "failure": row.get("failure"),
            }
            for row in predictions
            if "error" in row or row.get("classification_status") not in {None, "succeeded"}
        ],
        "warning": (
            (
                "Synthetic predictions only. "
                if fixture["synthetic"]
                else "Project dataset predictions; labels were supplied by a project reviewer. "
            )
            + "Classification and retrieval quality metrics are reported only for explicitly "
            "human-reviewed held-out datasets. Any metrics apply only to this dataset and config; "
            "retrieval scores are not confidence."
        ),
        "cases": predictions,
    }
    # --- Optional: faithfulness / groundedness measurement ---
    # Runs only when a structured_provider is supplied.  It is best-effort: any
    # provider failure or malformed output is silently recorded as unavailable.
    # It never blocks or corrupts the main result.
    if structured_provider is not None and not retrieval_only and cases_with_prediction > 0:
        try:
            from app.domains.evaluation.evaluation_generation import measure_faithfulness
            faithfulness = measure_faithfulness(
                predictions,
                structured_provider,
                can_continue,
                max_cases=min(cases_with_prediction, 20),
                evidence_by_case=faithfulness_evidence_by_case,
            )
            report["faithfulness"] = faithfulness
        except Exception:
            report["faithfulness"] = {
                "status": "unavailable",
                "reason": "faithfulness_measurement_failed",
                "assessment_note": (
                    "Faithfulness measurement is an automated assessment, not ground truth."
                ),
            }
    return report
