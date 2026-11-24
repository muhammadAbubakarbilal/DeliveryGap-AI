"""Recompute retrieval and reliability summaries from saved, synthetic run artifacts."""

import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ARTIFACT_NAMES = (
    "clinic-live-v1.json",
    "fleet-live-v1.json",
    "archive-live-v1.json",
)
METHODS = ("lexical", "semantic", "hybrid")
TOP_K = 5


def _read_artifact(path: Path, root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read run artifact {path}: {exc}") from exc
    dataset = artifact.get("dataset")
    if not isinstance(dataset, dict) or dataset.get("synthetic") is not True:
        raise ValueError(f"{path.name} is not an explicitly synthetic dataset run")
    if dataset.get("review_status") != "pending_human_review":
        raise ValueError(f"{path.name} no longer matches the expected review state")
    if artifact.get("classification_quality") is not None:
        raise ValueError(f"{path.name} incorrectly contains ungated classification metrics")
    if artifact.get("retrieval_quality_by_method_at_5") is not None:
        raise ValueError(f"{path.name} incorrectly contains ungated retrieval metrics")
    dataset_path = root / "datasets" / "eval" / f"{dataset.get('version')}.json"
    actual_hash = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    if actual_hash != dataset.get("sha256"):
        raise ValueError(f"Frozen dataset hash mismatch for {dataset_path.name}")
    source = json.loads(dataset_path.read_text(encoding="utf-8"))
    predictions = artifact.get("cases")
    cases = source.get("cases")
    if not isinstance(cases, list) or not isinstance(predictions, list):
        raise ValueError(f"{path.name} has no case or prediction list")
    source_by_id = {str(case["id"]): case for case in cases if isinstance(case, dict)}
    prediction_by_id = {
        str(case["case_id"]): case
        for case in predictions
        if isinstance(case, dict) and isinstance(case.get("case_id"), str)
    }
    if set(source_by_id) != set(prediction_by_id):
        raise ValueError(f"{path.name} does not contain one prediction record per frozen case")
    for prediction in prediction_by_id.values():
        rankings = prediction.get("retrieval_rankings")
        if not isinstance(rankings, dict) or any(
            not isinstance(rankings.get(method), list) for method in METHODS
        ):
            raise ValueError(f"{path.name} is missing one or more retrieval ablations")
    config = artifact.get("config")
    if not isinstance(config, dict):
        raise ValueError(f"{path.name} has no frozen experiment configuration")
    config_hash = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    if config_hash != artifact.get("config_sha256"):
        raise ValueError(f"{path.name} has a configuration hash mismatch")
    return artifact, source


def _percentile(samples: list[float], percentile: float) -> float | None:
    if not samples:
        return None
    ordered = sorted(samples)
    index = math.ceil(len(ordered) * percentile) - 1
    return round(ordered[index], 3)


def _latency(samples: list[float]) -> dict[str, float | int | None]:
    return {
        "samples": len(samples),
        "mean_ms": round(statistics.fmean(samples), 3) if samples else None,
        "p50_ms": _percentile(samples, 0.50),
        "p95_ms": _percentile(samples, 0.95),
        "max_ms": max(samples) if samples else None,
    }


def _retrieval_metrics(
    source_cases: list[dict[str, Any]],
    predictions: dict[str, dict[str, Any]],
    method: str,
) -> dict[str, float | int]:
    recalls = {k: [] for k in (1, 3, 5)}
    reciprocal_ranks = []
    for case in source_cases:
        gold = set(case.get("gold_evidence_span_ids", []))
        if not gold:
            continue
        prediction = predictions[str(case["id"])]
        rankings = prediction["retrieval_rankings"][method]
        ranked_spans = [
            str(row["source_span_id"])
            for row in rankings[:TOP_K]
            if isinstance(row, dict) and isinstance(row.get("source_span_id"), str)
        ]
        for k in recalls:
            recalls[k].append(len(set(ranked_spans[:k]) & gold) / len(gold))
        relevant_ranks = [rank for rank, span_id in enumerate(ranked_spans, 1) if span_id in gold]
        reciprocal_ranks.append(1 / relevant_ranks[0] if relevant_ranks else 0.0)
    count = len(reciprocal_ranks)
    return {
        "cases_scored": count,
        "recall_at_1": round(statistics.fmean(recalls[1]), 6) if count else 0.0,
        "recall_at_3": round(statistics.fmean(recalls[3]), 6) if count else 0.0,
        "recall_at_5": round(statistics.fmean(recalls[5]), 6) if count else 0.0,
        "mrr_at_5": round(statistics.fmean(reciprocal_ranks), 6) if count else 0.0,
    }


def summarize(root: Path, artifacts: list[Path]) -> dict[str, Any]:
    runs = []
    pooled_cases: list[dict[str, Any]] = []
    pooled_predictions: dict[str, dict[str, Any]] = {}
    retrieval_latency_samples: list[float] = []
    query_embedding_latency_samples: list[float] = []
    completion_latency_samples: list[float] = []
    total_latency_samples: list[float] = []
    provider_attempt_latency_samples: list[float] = []
    document_embedding_setup_samples: list[float] = []
    evaluation_elapsed_samples: list[float] = []
    provider_statuses: Counter[str] = Counter()
    token_totals: list[int] = []
    total_cases = 0
    completed_predictions = 0
    valid_citations = 0
    predictions_with_citation_result = 0
    config_hashes = []

    for artifact_path in artifacts:
        artifact, dataset = _read_artifact(artifact_path, root)
        data = artifact["dataset"]
        predictions = {str(row["case_id"]): row for row in artifact["cases"]}
        cases = dataset["cases"]
        total_cases += len(cases)
        completed_predictions += sum(
            row.get("predicted_classification") is not None for row in predictions.values()
        )
        for row in predictions.values():
            citation = row.get("citation_valid")
            if isinstance(citation, bool):
                predictions_with_citation_result += 1
                valid_citations += int(citation)
            timings = row.get("stage_timings_ms")
            if isinstance(timings, dict):
                if isinstance(timings.get("retrieval"), (int, float)):
                    retrieval_latency_samples.append(float(timings["retrieval"]))
                if isinstance(timings.get("query_embedding"), (int, float)):
                    query_embedding_latency_samples.append(float(timings["query_embedding"]))
                if isinstance(timings.get("completion"), (int, float)):
                    completion_latency_samples.append(float(timings["completion"]))
                if isinstance(timings.get("total"), (int, float)):
                    total_latency_samples.append(float(timings["total"]))
        latency = artifact.get("latency", {})
        if isinstance(latency, dict):
            if isinstance(latency.get("document_embedding_setup_ms"), (int, float)):
                document_embedding_setup_samples.append(
                    float(latency["document_embedding_setup_ms"])
                )
            if isinstance(latency.get("evaluation_elapsed_ms"), (int, float)):
                evaluation_elapsed_samples.append(float(latency["evaluation_elapsed_ms"]))
        for observation in artifact.get("provider_observations", []):
            if not isinstance(observation, dict):
                continue
            provider_statuses[str(observation.get("status", "unknown"))] += 1
            if isinstance(observation.get("elapsed_ms"), (int, float)):
                provider_attempt_latency_samples.append(float(observation["elapsed_ms"]))
            usage = observation.get("usage")
            if isinstance(usage, dict):
                total = usage.get("totalTokenCount", usage.get("total_tokens"))
                if isinstance(total, int) and not isinstance(total, bool) and total >= 0:
                    token_totals.append(total)
        run_metrics = {method: _retrieval_metrics(cases, predictions, method) for method in METHODS}
        stored_metrics = artifact.get("provisional_retrieval_metrics_by_method_at_5")
        if not isinstance(stored_metrics, dict):
            raise ValueError(f"{artifact_path.name} has no provisional retrieval measurements")
        for method, measured in run_metrics.items():
            saved = stored_metrics.get(method)
            if not isinstance(saved, dict) or saved.get("cases_scored") != measured["cases_scored"]:
                raise ValueError(f"{artifact_path.name} saved {method} denominator does not match")
            recall_at_k = saved.get("recall_at_k")
            if not isinstance(recall_at_k, dict):
                raise ValueError(f"{artifact_path.name} saved {method} Recall@K is missing")
            for k in (1, 3, 5):
                if not math.isclose(
                    float(recall_at_k[str(k)]),
                    float(measured[f"recall_at_{k}"]),
                    rel_tol=0.0,
                    abs_tol=1e-9,
                ):
                    raise ValueError(f"{artifact_path.name} saved {method} Recall@{k} mismatch")
            if not math.isclose(
                float(saved.get("mrr_at_5")),
                float(measured["mrr_at_5"]),
                rel_tol=0.0,
                abs_tol=1e-9,
            ):
                raise ValueError(f"{artifact_path.name} saved {method} MRR@5 mismatch")
        config = artifact.get("config", {})
        runs.append(
            {
                "dataset": data.get("version"),
                "dataset_sha256": data.get("sha256"),
                "config_sha256": artifact.get("config_sha256"),
                "provider": config.get("provider"),
                "embedding_model": config.get("embedding_model"),
                "completion_model": config.get("completion_model"),
                "classification_method_recorded": config.get("classification_retrieval_method"),
                "source_commit": artifact.get("source_manifest", {}).get("commit"),
                "case_count": len(cases),
                "completed_predictions": sum(
                    row.get("predicted_classification") is not None for row in predictions.values()
                ),
                "retrieval_by_method": run_metrics,
            }
        )
        for case in cases:
            case_id = str(case["id"])
            pooled_cases.append(case)
            pooled_predictions[case_id] = predictions[case_id]
        config_hashes.append(artifact.get("config_sha256"))

    return {
        "report_version": 1,
        "recomputed_from_saved_artifacts": True,
        "live_provider_calls_made": 0,
        "dataset_review_status": "pending_human_review",
        "synthetic": True,
        "top_k": TOP_K,
        "runs": runs,
        "pooled_provisional_retrieval": {
            method: _retrieval_metrics(pooled_cases, pooled_predictions, method)
            for method in METHODS
        },
        "classification": {
            "method": "not recorded in the artifacts; historical report documents hybrid",
            "attempted_cases": total_cases,
            "completed_cases": completed_predictions,
            "failed_or_unavailable_cases": total_cases - completed_predictions,
            "accuracy_and_f1": None,
            "quality_status": "withheld_unreviewed_labels_and_incomplete_predictions",
        },
        "exact_citation_validation": {
            "valid": valid_citations,
            "with_result": predictions_with_citation_result,
            "rate": (
                round(valid_citations / predictions_with_citation_result, 6)
                if predictions_with_citation_result
                else None
            ),
            "semantic_support_reviewed": 0,
        },
        "latency_ms": {
            "query_embedding": _latency(query_embedding_latency_samples),
            "retrieval_rank_calculation": _latency(retrieval_latency_samples),
            "completion": _latency(completion_latency_samples),
            "total_per_case": _latency(total_latency_samples),
            "provider_attempt": _latency(provider_attempt_latency_samples),
            "document_embedding_setup_per_run": _latency(document_embedding_setup_samples),
            "evaluation_elapsed_per_run": _latency(evaluation_elapsed_samples),
        },
        "provider_attempt_statuses": dict(sorted(provider_statuses.items())),
        "reported_total_tokens": sum(token_totals) if token_totals else None,
        "attempts_with_reported_total_tokens": len(token_totals),
        "monetary_cost": None,
        "configuration_hashes_distinct": len(set(config_hashes)),
        "limitations": [
            "Retrieval relevance is scored against synthetic, agent-proposed references.",
            "Classification and retrieval quality are not human-reviewed benchmark results.",
            (
                "The saved runs classify with the documented hybrid path; they do not contain "
                "a downstream classification ablation across methods."
            ),
            (
                "Latency is historical wall-clock data from separate provider runs, not a "
                "controlled performance benchmark."
            ),
            "Provider token usage is incomplete and is not billing or monetary cost.",
        ],
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--artifacts",
        nargs="+",
        type=Path,
        default=[root / "artifacts" / "evaluation" / name for name in ARTIFACT_NAMES],
        help="Saved evaluation artifacts; no model or provider calls are made.",
    )
    parser.add_argument("--output", type=Path, help="Optional JSON summary output path.")
    args = parser.parse_args()
    try:
        report = summarize(root, [path.resolve() for path in args.artifacts])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Experiment replay failed: {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"Wrote saved-artifact summary to {args.output}")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
