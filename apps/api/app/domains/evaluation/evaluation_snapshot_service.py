"""Immutable evaluation snapshots computed only from saved human annotations."""

import hashlib
import json
import math
import statistics

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.commands import lock_write
from app.domains.evaluation.evaluation_models import (
    EvaluationReviewerAnnotation,
    EvaluationSnapshot,
)
from app.models import new_id
from app.operation_models import Operation
from app.security import Principal, audit, project_access

LABELS = (
    "IN_SCOPE",
    "POTENTIAL_SCOPE_ADDITION",
    "CONFLICT",
    "AMBIGUOUS",
    "INSUFFICIENT_EVIDENCE",
)
METHODS = ("lexical", "semantic", "hybrid")


def _unavailable(reason: str) -> dict[str, object]:
    return {"status": "unavailable", "reason": reason, "value": None}


def _classification_metrics(
    examples: list[tuple[str, str]],
) -> dict[str, object]:
    if not examples:
        return _unavailable("No annotated cases have a saved model prediction.")
    confusion = {actual: {predicted: 0 for predicted in LABELS} for actual in LABELS}
    for actual, predicted in examples:
        confusion[actual][predicted] += 1
    per_class: dict[str, object] = {}
    precisions: list[float] = []
    recalls: list[float] = []
    f1s: list[float] = []
    for label in LABELS:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in LABELS if other != label)
        fn = sum(confusion[label][other] for other in LABELS if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": tp + fn,
        }
        precisions.append(precision)
        recalls.append(recall)
        f1s.append(f1)
    correct = sum(actual == predicted for actual, predicted in examples)
    return {
        "status": "measured",
        "cases_scored": len(examples),
        "accuracy": correct / len(examples),
        "macro_precision": sum(precisions) / len(LABELS),
        "macro_recall": sum(recalls) / len(LABELS),
        "macro_f1": sum(f1s) / len(LABELS),
        "per_class": per_class,
        "confusion_matrix": confusion,
        "label_source": "saved_human_annotations",
        "denominator": "all frozen cases; one blind human label and completed prediction per case",
        "averaging": "macro average over the fixed five-label taxonomy; absent labels score zero",
    }


def _retrieval_metrics(
    reviewed: list[tuple[set[str], dict[str, object]]],
) -> dict[str, object]:
    positive = [(relevant, case) for relevant, case in reviewed if relevant]
    if not positive:
        return {
            **_unavailable(
                "No reviewed case has a relevant requirement; Recall@K and MRR are undefined."
            ),
            "positive_relevance_cases": 0,
            "reviewed_no_relevant_cases": len(reviewed),
            "recall_denominator": "cases with at least one independently relevant requirement",
            "mrr_denominator": (
                "all cases with at least one independently relevant requirement; misses score zero"
            ),
            "label_source": "saved_human_annotations",
        }
    output: dict[str, object] = {}
    for method in METHODS:
        recall_by_k: dict[int, list[float]] = {k: [] for k in (1, 3, 5)}
        reciprocal_ranks: list[float] = []
        for relevant, case in positive:
            rankings = case.get("retrieval_rankings")
            rows = rankings.get(method, []) if isinstance(rankings, dict) else []
            ranked: list[str] = []
            seen: set[str] = set()
            for item in rows if isinstance(rows, list) else []:
                requirement_id = item.get("requirement_code") if isinstance(item, dict) else None
                if isinstance(requirement_id, str) and requirement_id not in seen:
                    ranked.append(requirement_id)
                    seen.add(requirement_id)
            ranked = ranked[:5]
            for k in recall_by_k:
                recall_by_k[k].append(len(set(ranked[:k]).intersection(relevant)) / len(relevant))
            matching_ranks = [
                index
                for index, requirement_id in enumerate(ranked, 1)
                if requirement_id in relevant
            ]
            reciprocal_ranks.append(1 / matching_ranks[0] if matching_ranks else 0.0)
        output[method] = {
            "cases_scored": len(positive),
            "recall_at_k": {
                str(k): sum(values) / len(values) if values else None
                for k, values in recall_by_k.items()
            },
            "recall_at_1": sum(recall_by_k[1]) / len(positive),
            "recall_at_3": sum(recall_by_k[3]) / len(positive),
            "recall_at_5": sum(recall_by_k[5]) / len(positive),
            "mrr_at_5": sum(reciprocal_ranks) / len(reciprocal_ranks),
            "relevance_unit": "requirement_version_id",
            "averaging": "macro_average_of_per_case_recall; misses score zero",
        }
    return {
        "status": "measured",
        "methods": output,
        "positive_relevance_cases": len(positive),
        "reviewed_no_relevant_cases": len(reviewed) - len(positive),
        "recall_denominator": "cases with at least one independently relevant requirement",
        "mrr_denominator": (
            "all cases with at least one independently relevant requirement; misses score zero"
        ),
        "label_source": "saved_human_annotations",
    }


def _method_outputs(case: dict[str, object], primary_method: str) -> dict[str, dict[str, object]]:
    raw = case.get("classification_results")
    if isinstance(raw, dict):
        return {
            method: output
            for method, output in raw.items()
            if method in METHODS and isinstance(output, dict)
        }
    if "predicted_classification" in case or "citation_valid" in case:
        saved_status = case.get("classification_status")
        known_statuses = {
            "succeeded",
            "provider_failed",
            "provider_failed_before_classification",
            "invalid_output",
            "invalid_structured_output",
            "invalid_input_or_output",
        }
        if isinstance(saved_status, str) and saved_status.startswith("not_attempted"):
            status = saved_status
        elif isinstance(saved_status, str) and saved_status in known_statuses:
            status = saved_status
        elif case.get("predicted_classification") in LABELS:
            status = "succeeded"
        else:
            status = "not_attempted_missing_result"
        timings = case.get("stage_timings_ms")
        completion_latency = timings.get("completion") if isinstance(timings, dict) else None
        return {
            primary_method: {
                "status": status,
                "predicted_classification": case.get("predicted_classification"),
                "citation_valid": case.get("citation_valid"),
                "latency_ms": completion_latency,
            }
        }
    return {}


def _completion_metrics(
    cases: list[dict[str, object]], primary_method: str
) -> dict[str, dict[str, object]]:
    outputs = [_method_outputs(case, primary_method) for case in cases]
    methods = sorted({method for result in outputs for method in result})
    report: dict[str, dict[str, object]] = {}
    for method in methods:
        statuses = [
            result.get(method, {}).get("status", "not_attempted_missing_result")
            for result in outputs
        ]
        completed = sum(
            result.get(method, {}).get("status") == "succeeded"
            and isinstance(result.get(method, {}).get("predicted_classification"), str)
            and result[method]["predicted_classification"] in LABELS
            for result in outputs
        )
        abstained = sum(
            result.get(method, {}).get("status") == "succeeded"
            and result.get(method, {}).get("predicted_classification") == "INSUFFICIENT_EVIDENCE"
            for result in outputs
        )
        citation_downgrade_abstentions = sum(
            result.get(method, {}).get("status") == "succeeded"
            and result.get(method, {}).get("predicted_classification") == "INSUFFICIENT_EVIDENCE"
            and result.get(method, {}).get("citation_valid") is False
            for result in outputs
        )
        attempted_statuses = {
            "succeeded",
            "provider_failed",
            "provider_failed_before_classification",
            "invalid_output",
            "invalid_structured_output",
            "invalid_input_or_output",
        }
        attempted = sum(status in attempted_statuses for status in statuses)
        failed = sum(status in attempted_statuses and status != "succeeded" for status in statuses)
        preclassification_failures = sum(
            status == "provider_failed_before_classification" for status in statuses
        )
        not_attempted = len(cases) - attempted
        report[method] = {
            "status": "measured" if cases else "unavailable",
            "total_cases": len(cases),
            "attempted_calls": attempted,
            "completed_predictions": completed,
            "abstained_predictions": abstained,
            "citation_downgrade_abstentions": citation_downgrade_abstentions,
            "model_abstentions": abstained - citation_downgrade_abstentions,
            "failed_attempts": failed,
            "preclassification_failures": preclassification_failures,
            "not_attempted": not_attempted,
            "completion_coverage": completed / len(cases) if cases else None,
            "call_attempt_rate": attempted / len(cases) if cases else None,
            "failure_rate_of_attempted_calls": failed / attempted if attempted else None,
            "denominator": "all frozen evaluation cases",
            "completion_definition": "valid classification output with succeeded status",
        }
    return report


def _latency_metrics(
    cases: list[dict[str, object]], primary_method: str
) -> dict[str, dict[str, float | int | None]]:
    samples: dict[str, list[float]] = {}
    for case in cases:
        for method, output in _method_outputs(case, primary_method).items():
            latency = output.get("latency_ms")
            if isinstance(latency, (int, float)):
                samples.setdefault(method, []).append(float(latency))
    result: dict[str, dict[str, float | int | None]] = {}
    for method, values in samples.items():
        ordered = sorted(values)
        result[method] = {
            "samples": len(ordered),
            "mean_ms": round(statistics.fmean(ordered), 3),
            "p50_ms": round(ordered[math.ceil(len(ordered) * 0.5) - 1], 3),
            "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3),
            "max_ms": round(ordered[-1], 3),
        }
    return result


def _citation_metrics(
    cases: list[dict[str, object]], primary_method: str
) -> dict[str, dict[str, object]]:
    values: dict[str, list[bool]] = {}
    for case in cases:
        for method, output in _method_outputs(case, primary_method).items():
            valid = output.get("citation_valid")
            if isinstance(valid, bool):
                values.setdefault(method, []).append(valid)
    return {
        method: {
            "status": "measured" if values.get(method) else "unavailable",
            "valid": sum(values.get(method, [])),
            "validation_observations": len(values.get(method, [])),
            "unmeasured_cases": len(cases) - len(values.get(method, [])),
            "rate": (sum(values[method]) / len(values[method]) if values.get(method) else None),
            "denominator": "predictions with a recorded structural citation-validation result",
            "meaning": "Structural citation validation only; not semantic support.",
        }
        for method in METHODS
    }


def _semantic_support_metrics(
    annotations_by_case: dict[str, list[EvaluationReviewerAnnotation]],
    cases_by_id: dict[str, dict[str, object]],
    primary_method: str,
) -> dict[str, dict[str, object]]:
    reviewed_values: dict[str, list[bool]] = {}
    reviewed_cases: dict[str, set[str]] = {}
    independently_reviewed_cases: dict[str, set[str]] = {}
    valid_citation_counts: dict[str, int] = {}
    for case_id, case in cases_by_id.items():
        outputs = _method_outputs(case, primary_method)
        for method, output in outputs.items():
            if output.get("citation_valid") is True:
                valid_citation_counts[method] = valid_citation_counts.get(method, 0) + 1
        reviews = annotations_by_case.get(case_id, [])
        for method, output in outputs.items():
            if output.get("citation_valid") is not True:
                continue
            judgments = [
                review.semantic_support_by_method[method]
                for review in reviews
                if method in review.semantic_support_reviewed_methods
                and method in review.semantic_support_by_method
            ]
            if judgments:
                reviewed_cases.setdefault(method, set()).add(case_id)
                reviewed_values.setdefault(method, []).extend(judgments)
            if len(judgments) >= 2:
                independently_reviewed_cases.setdefault(method, set()).add(case_id)
    methods = set(METHODS)
    return {
        method: {
            "status": "measured" if reviewed_values.get(method) else "unavailable",
            "supported": sum(reviewed_values.get(method, [])),
            "review_votes": len(reviewed_values.get(method, [])),
            "reviewed_valid_citations": len(reviewed_cases.get(method, set())),
            "independently_reviewed_valid_citations": len(
                independently_reviewed_cases.get(method, set())
            ),
            "valid_citations_in_run": valid_citation_counts.get(method, 0),
            "unreviewed_valid_citations": (
                valid_citation_counts.get(method, 0) - len(reviewed_cases.get(method, set()))
            ),
            "review_coverage": (
                len(reviewed_cases.get(method, set())) / valid_citation_counts[method]
                if valid_citation_counts.get(method, 0)
                else None
            ),
            "rate": (
                sum(reviewed_values[method]) / len(reviewed_values[method])
                if reviewed_values.get(method)
                else None
            ),
            "denominator": "human-reviewed structurally valid citations only",
        }
        for method in methods
    }


def _review_consensus(
    annotations: list[EvaluationReviewerAnnotation],
    case_ids: set[str],
) -> tuple[dict[str, str], dict[str, set[str]], dict[str, object]]:
    by_case: dict[str, list[EvaluationReviewerAnnotation]] = {}
    for annotation in annotations:
        if annotation.case_id in case_ids and annotation.classification_reviewed:
            by_case.setdefault(annotation.case_id, []).append(annotation)

    classification_consensus: dict[str, str] = {}
    relevance_consensus: dict[str, set[str]] = {}
    label_pairs: list[tuple[str, str]] = []
    relevance_pairs: list[tuple[set[str], set[str]]] = []
    label_disagreements: list[dict[str, object]] = []
    relevance_disagreements: list[dict[str, object]] = []
    reviewer_ids: set[str] = set()

    for case_id, reviews in by_case.items():
        ordered = sorted(reviews, key=lambda row: row.reviewer_id)
        reviewer_ids.update(row.reviewer_id for row in ordered)
        labels = [row.label for row in ordered if row.label in LABELS]
        if len(labels) >= 2:
            if len(set(labels)) == 1:
                classification_consensus[case_id] = labels[0]
            for left_index in range(len(ordered)):
                for right_index in range(left_index + 1, len(ordered)):
                    left, right = ordered[left_index], ordered[right_index]
                    if left.label in LABELS and right.label in LABELS:
                        label_pairs.append((left.label, right.label))
            if len(set(labels)) > 1:
                label_disagreements.append(
                    {
                        "case_id": case_id,
                        "reviewers": [
                            {"reviewer_id": row.reviewer_id, "label": row.label} for row in ordered
                        ],
                        "status": "requires_adjudication",
                    }
                )

        retrieval_reviews = [row for row in ordered if row.retrieval_reviewed]
        if len(retrieval_reviews) >= 2:
            relevant_sets = [set(row.relevant_requirement_version_ids) for row in retrieval_reviews]
            if all(value == relevant_sets[0] for value in relevant_sets[1:]):
                relevance_consensus[case_id] = relevant_sets[0]
            for left_index in range(len(relevant_sets)):
                for right_index in range(left_index + 1, len(relevant_sets)):
                    relevance_pairs.append((relevant_sets[left_index], relevant_sets[right_index]))
            if any(value != relevant_sets[0] for value in relevant_sets[1:]):
                relevance_disagreements.append(
                    {
                        "case_id": case_id,
                        "reviewers": [
                            {
                                "reviewer_id": row.reviewer_id,
                                "relevant_requirement_version_ids": sorted(
                                    row.relevant_requirement_version_ids
                                ),
                            }
                            for row in retrieval_reviews
                        ],
                        "status": "requires_adjudication",
                    }
                )

    classification_pair_count = len(
        {
            case_id
            for case_id, reviews in by_case.items()
            if sum(row.label in LABELS for row in reviews) >= 2
        }
    )
    relevance_pair_count = len(
        {
            case_id
            for case_id, reviews in by_case.items()
            if sum(row.retrieval_reviewed for row in reviews) >= 2
        }
    )
    blind_review_complete = (
        bool(case_ids)
        and classification_pair_count == len(case_ids)
        and relevance_pair_count == len(case_ids)
    )
    comparisons = len(label_pairs)
    if comparisons and blind_review_complete:
        observed = sum(left == right for left, right in label_pairs) / comparisons
        left_counts = {label: sum(left == label for left, _ in label_pairs) for label in LABELS}
        right_counts = {label: sum(right == label for _, right in label_pairs) for label in LABELS}
        expected = sum(left_counts[label] * right_counts[label] for label in LABELS) / (
            comparisons * comparisons
        )
        kappa = (
            (observed - expected) / (1 - expected)
            if expected < 1 and len(reviewer_ids) == 2
            else None
        )
        classification_agreement: dict[str, object] = {
            "status": "measured",
            "paired_cases": classification_pair_count,
            "pairwise_comparisons": comparisons,
            "exact_agreement": observed,
            "cohen_kappa": kappa,
            "kappa_status": (
                "requires_exactly_two_reviewers"
                if len(reviewer_ids) != 2
                else "undefined_perfect_prevalence"
                if expected == 1
                else "measured"
            ),
        }
    else:
        classification_agreement = {
            **_unavailable(
                "Agreement is withheld until two independent classification and retrieval "
                "judgments are saved for every frozen case."
            ),
            "paired_cases": classification_pair_count,
            "pairwise_comparisons": comparisons,
        }

    relevance_comparisons = len(relevance_pairs)
    relevance_agreement = {
        "status": "measured" if relevance_comparisons and blind_review_complete else "unavailable",
        "reason": None
        if relevance_comparisons and blind_review_complete
        else "Two independent blind reviews are required for every frozen case.",
        "paired_cases": relevance_pair_count,
        "pairwise_comparisons": relevance_comparisons,
        "exact_set_agreement": (
            sum(left == right for left, right in relevance_pairs) / relevance_comparisons
            if relevance_comparisons and blind_review_complete
            else None
        ),
    }

    return (
        classification_consensus,
        relevance_consensus,
        {
            "reviewer_count": len(reviewer_ids),
            "blind_review_complete": blind_review_complete,
            "classification": classification_agreement,
            "relevance_set": relevance_agreement,
            "classification_disagreements": label_disagreements if blind_review_complete else [],
            "relevance_disagreements": relevance_disagreements if blind_review_complete else [],
            "adjudication_required_case_ids": sorted(
                {
                    str(row["case_id"])
                    for row in (
                        [*label_disagreements, *relevance_disagreements]
                        if blind_review_complete
                        else []
                    )
                }
            ),
            "label_source": "independent_saved_reviewer_annotations",
        },
    )


def _abstention_metrics(
    classification_consensus: dict[str, str],
    cases_by_id: dict[str, dict[str, object]],
    primary_method: str,
    total_cases: int,
) -> dict[str, dict[str, object]]:
    methods = sorted(
        {
            method
            for case in cases_by_id.values()
            for method in _method_outputs(case, primary_method)
        }
    )
    output: dict[str, dict[str, object]] = {}
    for method in methods:
        judged = []
        for case_id, case in cases_by_id.items():
            prediction = (
                _method_outputs(case, primary_method)
                .get(method, {})
                .get("predicted_classification")
            )
            expected_label = classification_consensus.get(case_id)
            if expected_label in LABELS and prediction in LABELS:
                judged.append(
                    (
                        expected_label == "INSUFFICIENT_EVIDENCE",
                        prediction == "INSUFFICIENT_EVIDENCE",
                    )
                )
        if len(judged) != total_cases:
            output[method] = _unavailable(
                "Abstention correctness requires at least two agreeing independent labels and "
                "a completed prediction for every case."
            )
            continue
        expected = [item[0] for item in judged]
        predicted = [item[1] for item in judged]
        correct = sum(actual and guess for actual, guess in judged)
        false = sum(not actual and guess for actual, guess in judged)
        missed = sum(actual and not guess for actual, guess in judged)
        output[method] = {
            "status": "measured",
            "cases_scored": len(judged),
            "abstention_rate": sum(predicted) / len(predicted),
            "expected_insufficient_evidence_cases": sum(expected),
            "correct_abstentions": correct,
            "false_abstentions": false,
            "missed_abstentions": missed,
            "insufficient_evidence_precision": (
                correct / (correct + false) if correct + false else 0.0
            ),
            "insufficient_evidence_recall": (
                correct / (correct + missed) if correct + missed else 0.0
            ),
        }
    return output


def snapshots(db: Session, auth: Principal, project_id: str) -> list[EvaluationSnapshot]:
    project_access(db, auth, project_id)
    return list(
        db.scalars(
            select(EvaluationSnapshot)
            .where(EvaluationSnapshot.project_id == project_id)
            .order_by(EvaluationSnapshot.created_at.desc(), EvaluationSnapshot.id)
            .limit(100)
        )
    )


def create_snapshot(
    db: Session, auth: Principal, project_id: str, operation_id: str
) -> EvaluationSnapshot:
    lock_write(db, auth, project_id, lead=True)
    operation = db.scalar(
        select(Operation).where(
            Operation.project_id == project_id,
            Operation.id == operation_id,
            Operation.kind == "evaluation",
            Operation.status == "succeeded",
        )
    )
    if operation is None:
        raise HTTPException(404, "Completed evaluation run not found")
    result = operation.result or {}
    cases = result.get("cases")
    if not isinstance(cases, list):
        raise HTTPException(422, "Evaluation run has no saved cases")
    case_by_id = {
        str(case["case_id"]): case
        for case in cases
        if isinstance(case, dict) and isinstance(case.get("case_id"), str)
    }
    annotations = list(
        db.scalars(
            select(EvaluationReviewerAnnotation)
            .where(
                EvaluationReviewerAnnotation.project_id == project_id,
                EvaluationReviewerAnnotation.operation_id == operation_id,
            )
            .order_by(
                EvaluationReviewerAnnotation.case_id,
                EvaluationReviewerAnnotation.reviewer_id,
            )
        )
    )
    annotations_by_case: dict[str, list[EvaluationReviewerAnnotation]] = {}
    for annotation in annotations:
        if annotation.case_id in case_by_id:
            annotations_by_case.setdefault(annotation.case_id, []).append(annotation)

    classification_consensus, relevance_consensus, reviewer_agreement = _review_consensus(
        annotations, set(case_by_id)
    )
    classification_disagreements = reviewer_agreement["classification_disagreements"]
    relevance_disagreements = reviewer_agreement["relevance_disagreements"]
    classification_disagreement_count = (
        len(classification_disagreements) if isinstance(classification_disagreements, list) else 0
    )
    relevance_disagreement_count = (
        len(relevance_disagreements) if isinstance(relevance_disagreements, list) else 0
    )
    reviewed_case_count = len(annotations_by_case)
    cases_with_two_classification_reviews = {
        case_id
        for case_id, rows in annotations_by_case.items()
        if sum(row.classification_reviewed for row in rows) >= 2
    }
    classification_cases_ready = len(cases_with_two_classification_reviews) == len(
        case_by_id
    ) and len(classification_consensus) == len(case_by_id)
    retrieval_reviewed = [
        (relevant, case_by_id[case_id])
        for case_id, relevant in relevance_consensus.items()
        if case_id in case_by_id
    ]
    dataset = result.get("dataset")
    dataset = dataset if isinstance(dataset, dict) else {}
    dataset_version = str(dataset.get("version", "unknown"))
    dataset_sha256 = str(dataset.get("sha256", ""))
    config = result.get("config")
    config = config if isinstance(config, dict) else {}
    configured_method = config.get("classification_retrieval_method", "hybrid")
    primary_method = configured_method if configured_method in METHODS else "hybrid"
    case_rows = list(case_by_id.values())
    completion = _completion_metrics(case_rows, primary_method)

    classification_by_method: dict[str, dict[str, object]] = {}
    for method, coverage in completion.items():
        predictions = [
            _method_outputs(case, primary_method).get(method, {}).get("predicted_classification")
            for case in case_rows
        ]
        if not classification_cases_ready:
            classification_by_method[method] = _unavailable(
                "Two independent reviewers must label every frozen case and agree, or an "
                "adjudication process must be recorded before classification quality is measured."
            )
        elif coverage["completed_predictions"] != len(case_rows) or any(
            value not in LABELS for value in predictions
        ):
            classification_by_method[method] = _unavailable(
                "A completed, valid prediction is required for every frozen case."
            )
        elif not case_rows:
            classification_by_method[method] = _unavailable(
                "The frozen evaluation set contains no cases."
            )
        else:
            examples = [
                (classification_consensus[case_id], str(prediction))
                for case_id, prediction in zip(case_by_id, predictions, strict=True)
            ]
            classification_by_method[method] = _classification_metrics(examples)
            classification_by_method[method]["claim_scope"] = (
                "synthetic_development"
                if dataset.get("synthetic") is True
                else str(dataset.get("split", "unknown"))
            )
    classification = classification_by_method.get(primary_method) or _unavailable(
        "No eligible classification metric is available."
    )
    citation_by_method = _citation_metrics(case_rows, primary_method)
    semantic_by_method = _semantic_support_metrics(annotations_by_case, case_by_id, primary_method)
    abstention_by_method = _abstention_metrics(
        classification_consensus, case_by_id, primary_method, len(case_rows)
    )
    retrieval_metrics = (
        _retrieval_metrics(retrieval_reviewed)
        if len(relevance_consensus) == len(case_by_id)
        else {
            **_unavailable(
                "Two independent reviewers must agree on relevant requirement versions for "
                "every frozen case before retrieval quality is measured."
            ),
            "reviewed_cases_with_relevance_consensus": len(relevance_consensus),
            "total_cases": len(case_by_id),
            "label_source": "saved_human_annotations",
        }
    )
    latency_by_method = _latency_metrics(case_rows, primary_method)
    provider_failures_by_method = {
        method: {
            "attempted_calls": metrics["attempted_calls"],
            "failed_attempts": metrics["failed_attempts"],
            "not_attempted": metrics["not_attempted"],
        }
        for method, metrics in completion.items()
    }
    primary_citation = citation_by_method.get(primary_method) or _unavailable(
        "No citation-validation results were recorded."
    )
    primary_semantic = semantic_by_method.get(primary_method) or _unavailable(
        "No semantic citation reviews were recorded."
    )
    annotation_payload = [
        {
            "case_id": annotation.case_id,
            "reviewer_id": annotation.reviewer_id,
            "label": annotation.label,
            "classification_reviewed": annotation.classification_reviewed,
            "classification_rationale": annotation.classification_rationale,
            "relevant_requirement_version_ids": sorted(annotation.relevant_requirement_version_ids),
            "grounding_supported": annotation.grounding_supported,
            "grounding_reviewed": annotation.grounding_reviewed,
            "semantic_support_by_method": annotation.semantic_support_by_method,
            "semantic_support_reviewed_methods": sorted(
                annotation.semantic_support_reviewed_methods
            ),
            "semantic_reviewer_id": annotation.semantic_reviewer_id,
            "relevant_evidence_span_ids": sorted(annotation.relevant_evidence_span_ids),
            "retrieval_reviewed": annotation.retrieval_reviewed,
            "revision": annotation.revision,
            "created_at": annotation.created_at.isoformat(),
        }
        for annotation in annotations
        if annotation.case_id in case_by_id
    ]
    annotation_sha256 = hashlib.sha256(
        json.dumps(annotation_payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    metrics: dict[str, object] = {
        "reviewed_dataset": {
            "version": dataset_version,
            "sha256": dataset_sha256,
            "reviewed_cases": reviewed_case_count,
            "cases_with_two_classification_reviews": len(cases_with_two_classification_reviews),
            "cases_with_consensus_classification": len(classification_consensus),
            "classification_disagreement_cases": classification_disagreement_count,
            "relevance_disagreement_cases": relevance_disagreement_count,
            "total_cases": len(case_rows),
            "synthetic": dataset.get("synthetic") is True,
            "split": dataset.get("split", "unknown"),
            "review_status": dataset.get("review_status", "unknown"),
            "family_id": dataset.get("family_id"),
            "held_out_of": dataset.get("held_out_of", []),
            "snapshot_status": "frozen",
            "interpretation": (
                "Held-out family claims depend on reviewer-declared provenance; the system cannot "
                "verify prior exposure or family independence."
            ),
        },
        "classification": classification,
        "classification_by_method": classification_by_method,
        "reviewer_agreement": reviewer_agreement,
        "abstention": abstention_by_method.get(primary_method)
        or _unavailable("No abstention data is available."),
        "abstention_by_method": abstention_by_method,
        "citation_validity": primary_citation,
        "citation_validity_by_method": citation_by_method,
        "human_semantic_support": primary_semantic,
        "human_semantic_support_by_method": semantic_by_method,
        "retrieval": retrieval_metrics,
        "completion": completion.get(primary_method)
        or _unavailable("No completion coverage is available."),
        "completion_by_method": completion,
        "provider_failures_by_method": provider_failures_by_method,
        "latency_by_method": latency_by_method,
        "experiment": {
            "config_sha256": result.get("config_sha256"),
            "config": config,
            "source_manifest": result.get("source_manifest", {}),
        },
        "annotation_sha256": annotation_sha256,
    }
    snapshot = EvaluationSnapshot(
        id=new_id(),
        project_id=project_id,
        operation_id=operation_id,
        dataset_version=dataset_version,
        dataset_sha256=dataset_sha256,
        annotation_sha256=annotation_sha256,
        metrics=metrics,
        created_by=auth.user.id,
    )
    db.add(snapshot)
    db.flush()
    audit(
        db,
        auth.user,
        "evaluation.snapshot_created",
        snapshot.id,
        project_id,
        operation_id=operation_id,
        reviewed_cases=reviewed_case_count,
    )
    db.commit()
    return snapshot


def compare_snapshots(
    db: Session, auth: Principal, project_id: str, snapshot_a_id: str, snapshot_b_id: str
) -> dict[str, object]:
    project_access(db, auth, project_id)
    a = db.scalar(
        select(EvaluationSnapshot).where(
            EvaluationSnapshot.project_id == project_id,
            EvaluationSnapshot.id == snapshot_a_id,
        )
    )
    b = db.scalar(
        select(EvaluationSnapshot).where(
            EvaluationSnapshot.project_id == project_id,
            EvaluationSnapshot.id == snapshot_b_id,
        )
    )
    if a is None or b is None:
        raise HTTPException(404, "One or both snapshots not found")

    def _classification_delta(
        metrics_a: dict[str, object], metrics_b: dict[str, object]
    ) -> dict[str, object]:
        ca = metrics_a.get("classification", {})
        cb = metrics_b.get("classification", {})
        if not isinstance(ca, dict) or not isinstance(cb, dict):
            return {}
        if ca.get("status") != "measured" or cb.get("status") != "measured":
            return {
                "status": "unavailable",
                "reason": "Classification metrics unavailable in one or both snapshots.",
            }
        return {
            "status": "measured",
            "accuracy_delta": float(cb.get("accuracy", 0)) - float(ca.get("accuracy", 0)),
            "macro_f1_delta": float(cb.get("macro_f1", 0)) - float(ca.get("macro_f1", 0)),
            "macro_precision_delta": float(cb.get("macro_precision", 0))
            - float(ca.get("macro_precision", 0)),
            "macro_recall_delta": float(cb.get("macro_recall", 0))
            - float(ca.get("macro_recall", 0)),
            "a_accuracy": ca.get("accuracy"),
            "b_accuracy": cb.get("accuracy"),
            "a_macro_f1": ca.get("macro_f1"),
            "b_macro_f1": cb.get("macro_f1"),
            "a_cases_scored": ca.get("cases_scored"),
            "b_cases_scored": cb.get("cases_scored"),
        }

    def _retrieval_delta(
        metrics_a: dict[str, object], metrics_b: dict[str, object]
    ) -> dict[str, object]:
        ra = metrics_a.get("retrieval", {})
        rb = metrics_b.get("retrieval", {})
        if not isinstance(ra, dict) or not isinstance(rb, dict):
            return {}
        if ra.get("status") != "measured" or rb.get("status") != "measured":
            return {
                "status": "unavailable",
                "reason": "Retrieval metrics unavailable in one or both snapshots.",
            }
        methods_a = ra.get("methods", {})
        methods_b = rb.get("methods", {})
        if not isinstance(methods_a, dict) or not isinstance(methods_b, dict):
            return {}
        deltas: dict[str, object] = {}
        for method in ("lexical", "semantic", "hybrid"):
            ma = methods_a.get(method, {})
            mb = methods_b.get(method, {})
            if isinstance(ma, dict) and isinstance(mb, dict):
                deltas[method] = {
                    "recall_at_5_delta": float(mb.get("recall_at_5", 0))
                    - float(ma.get("recall_at_5", 0)),
                    "mrr_at_5_delta": float(mb.get("mrr_at_5", 0)) - float(ma.get("mrr_at_5", 0)),
                    "a_recall_at_5": ma.get("recall_at_5"),
                    "b_recall_at_5": mb.get("recall_at_5"),
                    "a_mrr_at_5": ma.get("mrr_at_5"),
                    "b_mrr_at_5": mb.get("mrr_at_5"),
                }
        return {"status": "measured", "by_method": deltas}

    a_metrics = a.metrics if isinstance(a.metrics, dict) else {}
    b_metrics = b.metrics if isinstance(b.metrics, dict) else {}
    return {
        "snapshot_a": {
            "id": a.id,
            "dataset_version": a.dataset_version,
            "created_at": a.created_at.isoformat(),
            "annotation_sha256": a.annotation_sha256,
        },
        "snapshot_b": {
            "id": b.id,
            "dataset_version": b.dataset_version,
            "created_at": b.created_at.isoformat(),
            "annotation_sha256": b.annotation_sha256,
        },
        "same_dataset": a.dataset_sha256 == b.dataset_sha256,
        "same_annotations": a.annotation_sha256 == b.annotation_sha256,
        "classification_delta": _classification_delta(a_metrics, b_metrics),
        "retrieval_delta": _retrieval_delta(a_metrics, b_metrics),
        "disclaimer": (
            "Deltas are computed from frozen human annotations. "
            "A positive delta means snapshot B performs better on those annotated cases. "
            "Results are only as reliable as the annotation quality and coverage."
        ),
    }
