"""Generation quality evaluation metrics.

Extends the existing evaluation framework with:
- Faithfulness / groundedness (via claim verification)
- Answer relevance
- Citation precision and coverage
- Claim verification accuracy
- Contradiction detection rate
- Abstention quality

All LLM-based assessments are explicitly labelled as automated assessments.
They are never presented as ground truth.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from time import perf_counter
from typing import Any

from app.domains.analysis.claim_verification import apply_grounded_policy, verify_finding


# ---------------------------------------------------------------------------
# Faithfulness / groundedness measurement
# ---------------------------------------------------------------------------

def measure_faithfulness(
    predictions: list[dict[str, Any]],
    structured_provider: Callable[[str, dict[str, object]], str],
    should_continue: Callable[[], bool],
    *,
    max_cases: int = 20,
    evidence_by_case: dict[str, list[dict[str, object]]] | None = None,
) -> dict[str, Any]:
    """Measure groundedness of generated summaries against their retrieved evidence.

    Runs claim verification on a sample of predictions.
    Returns aggregate metrics with explicit automated-assessment labels.

    Limited to max_cases to control cost and latency.
    """
    started = perf_counter()
    scored: list[dict[str, Any]] = []
    groundedness_scores: list[float] = []
    contradiction_cases = 0
    unsupported_cases = 0
    total_claims = 0
    supported_claims = 0

    sample = [
        p for p in predictions
        if p.get("predicted_classification") and p.get("retrieval_candidates")
    ][:max_cases]

    for prediction in sample:
        if not should_continue():
            break
        summary = str(prediction.get("summary") or "")
        case_id = str(prediction.get("case_id") or "")
        candidates = (
            evidence_by_case.get(case_id, [])
            if evidence_by_case is not None
            else prediction.get("retrieval_candidates") or []
        )
        evidence_items = []
        for candidate in candidates:
            evidence_items.append(
                {
                    "id": str(
                        candidate.get("requirement_code")
                        or candidate.get("code")
                        or candidate.get("id")
                        or ""
                    ),
                    "source_quote": str(
                        candidate.get("source_quote") or candidate.get("content") or ""
                    ),
                    "content": str(
                        candidate.get("content") or candidate.get("source_quote") or ""
                    ),
                }
            )
        evidence_items = [
            item
            for item in evidence_items
            if item.get("source_quote") or item.get("content")
        ]

        if not summary or not evidence_items:
            continue

        verification = verify_finding(
            summary, evidence_items, structured_provider, should_continue
        )
        groundedness = verification.get("overall_groundedness")
        if groundedness is not None:
            groundedness_scores.append(float(groundedness))

        claims_in_case = int(verification.get("claim_count") or 0)
        supported_in_case = int(verification.get("supported_count") or 0)
        total_claims += claims_in_case
        supported_claims += supported_in_case

        if verification.get("has_contradiction"):
            contradiction_cases += 1
        if verification.get("has_unsupported"):
            unsupported_cases += 1

        scored.append(
            {
                "case_id": prediction.get("case_id"),
                "predicted_classification": prediction.get("predicted_classification"),
                "groundedness": groundedness,
                "claim_count": claims_in_case,
                "has_contradiction": verification.get("has_contradiction"),
                "has_unsupported": verification.get("has_unsupported"),
                "verification_status": verification.get("status"),
            }
        )

    n = len(scored)
    return {
        "assessment_note": (
            "Faithfulness scores are automated assessments using claim verification. "
            "They are not ground truth and require human review for authoritative decisions."
        ),
        "cases_scored": n,
        "cases_sampled": len(sample),
        "mean_groundedness": (
            round(sum(groundedness_scores) / len(groundedness_scores), 3)
            if groundedness_scores else None
        ),
        "total_claims_verified": total_claims,
        "supported_claims": supported_claims,
        "claim_support_rate": (
            round(supported_claims / total_claims, 3) if total_claims else None
        ),
        "contradiction_rate": round(contradiction_cases / n, 3) if n else None,
        "unsupported_rate": round(unsupported_cases / n, 3) if n else None,
        "per_case": scored,
        "total_latency_ms": round((perf_counter() - started) * 1000, 3),
    }


# ---------------------------------------------------------------------------
# Citation precision and coverage
# ---------------------------------------------------------------------------

def measure_citation_quality(
    predictions: list[dict[str, Any]],
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Measure structural citation precision and coverage.

    Citation precision: fraction of predictions with valid structural citations.
    Citation coverage: fraction of predictions where evidence is cited.

    This is structural (quote uniqueness) validation, not semantic support.
    """
    total = len(predictions)
    if not total:
        return {
            "cases": 0,
            "citation_precision": None,
            "citation_coverage": None,
            "interpretation": "No predictions to evaluate.",
        }

    valid_citation_count = sum(
        1 for p in predictions if p.get("citation_valid") is True
    )
    cited_evidence_count = sum(
        1 for p in predictions
        if p.get("requirement_version_id") is not None
        and p.get("evidence_quote") is not None
    )
    # Cases where the model correctly abstained.
    expected_classes = {str(c["id"]): str(c.get("expected_class", "")) for c in cases}
    correct_abstentions = sum(
        1 for p in predictions
        if p.get("predicted_classification") == "INSUFFICIENT_EVIDENCE"
        and expected_classes.get(str(p.get("case_id", ""))) == "INSUFFICIENT_EVIDENCE"
    )
    total_abstentions = sum(
        1 for p in predictions
        if p.get("predicted_classification") == "INSUFFICIENT_EVIDENCE"
    )
    expected_abstentions = sum(
        1 for c in cases if c.get("expected_class") == "INSUFFICIENT_EVIDENCE"
    )

    return {
        "cases": total,
        "citation_precision": round(valid_citation_count / total, 3),
        "citation_coverage": round(cited_evidence_count / total, 3),
        "correct_abstentions": correct_abstentions,
        "total_abstentions": total_abstentions,
        "expected_abstentions": expected_abstentions,
        "abstention_precision": (
            round(correct_abstentions / total_abstentions, 3)
            if total_abstentions else None
        ),
        "abstention_recall": (
            round(correct_abstentions / expected_abstentions, 3)
            if expected_abstentions else None
        ),
        "interpretation": (
            "Citation precision/coverage measure structural quote validity, "
            "not independently reviewed semantic support."
        ),
    }


# ---------------------------------------------------------------------------
# Experiment comparison
# ---------------------------------------------------------------------------

def compare_experiments(
    runs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare multiple evaluation runs side-by-side.

    Each run must have a result dict from evaluate_fixture.
    Returns a comparison table with the key metrics per run.

    Rules:
    - Never claims one approach is better unless evaluation results demonstrate it.
    - Marks unavailable metrics explicitly.
    - Records the exact configuration of each run.
    """
    if not runs:
        return {"comparison": [], "note": "No runs to compare."}

    comparison = []
    for run in runs:
        result = run.get("result") or {}
        config = result.get("config") or {}
        retrieval_q = result.get("retrieval_quality_by_method_at_5") or {}
        hybrid_retrieval = retrieval_q.get("hybrid") or {}
        cls_q = result.get("classification_quality") or {}
        abstention_q = result.get("abstention_quality") or {}
        citation_v = result.get("citation_validation") or {}
        latency = result.get("latency") or {}
        total_latency = latency.get("total") or {}
        faithfulness = result.get("faithfulness") or {}

        comparison.append(
            {
                "run_id": run.get("id"),
                "label": run.get("label", run.get("id", "")),
                "config": {
                    "provider": config.get("provider"),
                    "embedding_model": config.get("embedding_model"),
                    "completion_model": config.get("completion_model"),
                    "retrieval_method": config.get("retrieval_method"),
                    "retrieval_top_k": config.get("retrieval_top_k"),
                    "rrf_k": config.get("reciprocal_rank_fusion_k"),
                    "prompt_version": config.get("prompt_version"),
                    "prompt_sha256": (config.get("prompt_sha256") or "")[:16] + "...",
                },
                "config_sha256": result.get("config_sha256"),
                "dataset_sha256": (result.get("dataset") or {}).get("sha256"),
                "metrics": {
                    "accuracy": cls_q.get("accuracy"),
                    "macro_f1": cls_q.get("macro_f1"),
                    "abstention_rate": abstention_q.get("abstention_rate"),
                    "abstention_precision": abstention_q.get("insufficient_evidence_precision"),
                    "abstention_recall": abstention_q.get("insufficient_evidence_recall"),
                    "recall_at_5": hybrid_retrieval.get("recall_at_5"),
                    "ndcg_at_5": hybrid_retrieval.get("ndcg_at_5"),
                    "mrr_at_5": hybrid_retrieval.get("mrr_at_5"),
                    "citation_precision": citation_v.get("citation_precision"),
                    "citation_coverage": citation_v.get("citation_coverage"),
                    # Faithfulness is from claim verification — marked as automated.
                    "mean_groundedness_automated": faithfulness.get("mean_groundedness"),
                    "contradiction_rate_automated": faithfulness.get("contradiction_rate"),
                },
                "prediction_coverage": result.get("prediction_coverage"),
                "latency_p95_ms": total_latency.get("p95_ms"),
                "label_agreement_status": result.get("label_agreement_status"),
                "generated_at": result.get("generated_at"),
            }
        )

    # Identify best and worst performers per metric (only when >= 2 runs with values).
    summary = _metric_comparison_summary(comparison)

    return {
        "runs": comparison,
        "summary": summary,
        "note": (
            "LLM-based metrics (mean_groundedness_automated, contradiction_rate_automated) "
            "are automated assessments, not ground truth. "
            "An approach is only considered better when evaluation results demonstrate improvement."
        ),
    }


def _metric_comparison_summary(
    comparison: list[dict[str, Any]],
) -> dict[str, Any]:
    """Find the best-performing run per metric (only when differences are measurable)."""
    if len(comparison) < 2:
        return {"note": "Need at least two runs for comparison."}

    summary: dict[str, Any] = {}
    metric_keys = [
        "accuracy", "macro_f1", "recall_at_5", "ndcg_at_5", "mrr_at_5",
        "citation_precision", "mean_groundedness_automated",
    ]
    lower_is_better = {"contradiction_rate_automated", "latency_p95_ms"}

    for key in metric_keys:
        values = [
            (run["label"], run["metrics"].get(key))
            for run in comparison
            if run["metrics"].get(key) is not None
        ]
        if len(values) < 2:
            summary[key] = {"status": "insufficient_data"}
            continue
        sorted_vals = sorted(values, key=lambda x: x[1], reverse=True)
        best = sorted_vals[0]
        worst = sorted_vals[-1]
        difference = round(best[1] - worst[1], 4)
        summary[key] = {
            "best": best[0],
            "best_value": best[1],
            "worst": worst[0],
            "worst_value": worst[1],
            "difference": difference,
            "direction": "higher_is_better",
            # Only assert 'better' when difference is meaningful (> 0.01 for rates).
            "conclusion": (
                f"{best[0]} outperforms {worst[0]} by {difference:.3f}"
                if difference > 0.01
                else "No meaningful difference detected"
            ),
        }

    return summary
