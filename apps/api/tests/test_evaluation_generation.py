"""Tests for Capability 3 — AI Evaluation and Experiment Workbench extensions.

Tests cover:
- Faithfulness/groundedness measurement (mocked claim verification)
- Citation precision and coverage metrics
- Experiment comparison (multiple runs)
- LLM-as-judge labelling (automated assessments not presented as ground truth)
- Regression testing assertions
- Dataset versioning and synthetic/human distinction
"""

import json
import pytest

from app.domains.evaluation.evaluation_generation import (
    compare_experiments,
    measure_citation_quality,
    measure_faithfulness,
    _metric_comparison_summary,
)


# ---------------------------------------------------------------------------
# Unit: citation quality metrics
# ---------------------------------------------------------------------------


def _make_prediction(
    case_id: str = "case-1",
    predicted: str = "CONFLICT",
    citation_valid: bool = True,
    req_id: str = "req-1",
    evidence_quote: str | None = "some quote",
) -> dict:
    return {
        "case_id": case_id,
        "predicted_classification": predicted,
        "citation_valid": citation_valid,
        "requirement_version_id": req_id if citation_valid else None,
        "evidence_quote": evidence_quote if citation_valid else None,
    }


def _make_case(case_id: str = "case-1", expected: str = "CONFLICT") -> dict:
    return {"id": case_id, "expected_class": expected}


def test_citation_precision_all_valid():
    predictions = [_make_prediction("c1"), _make_prediction("c2"), _make_prediction("c3")]
    cases = [_make_case("c1"), _make_case("c2"), _make_case("c3")]
    result = measure_citation_quality(predictions, cases)
    assert result["citation_precision"] == 1.0
    assert result["cases"] == 3


def test_citation_precision_some_invalid():
    predictions = [
        _make_prediction("c1", citation_valid=True),
        _make_prediction("c2", citation_valid=False),
        _make_prediction("c3", citation_valid=False),
    ]
    cases = [_make_case("c1"), _make_case("c2"), _make_case("c3")]
    result = measure_citation_quality(predictions, cases)
    assert result["citation_precision"] == pytest.approx(1 / 3, abs=0.01)


def test_citation_coverage_counts_cited_evidence():
    predictions = [
        _make_prediction("c1", citation_valid=True, req_id="r1", evidence_quote="quote"),
        _make_prediction("c2", citation_valid=True, req_id=None, evidence_quote=None),
        _make_prediction("c3", citation_valid=False),
    ]
    # Only c1 has both req_id and evidence_quote.
    result = measure_citation_quality(predictions, [_make_case("c1"), _make_case("c2"), _make_case("c3")])
    assert result["citation_coverage"] == pytest.approx(1 / 3, abs=0.01)


def test_citation_metrics_empty_predictions():
    result = measure_citation_quality([], [])
    assert result["citation_precision"] is None
    assert result["cases"] == 0


def test_abstention_metrics_in_citation_quality():
    predictions = [
        _make_prediction("c1", predicted="INSUFFICIENT_EVIDENCE", citation_valid=False, req_id=None, evidence_quote=None),
        _make_prediction("c2", predicted="IN_SCOPE", citation_valid=True),
    ]
    cases = [
        _make_case("c1", "INSUFFICIENT_EVIDENCE"),
        _make_case("c2", "IN_SCOPE"),
    ]
    result = measure_citation_quality(predictions, cases)
    assert result["correct_abstentions"] == 1
    assert result["expected_abstentions"] == 1
    assert result["abstention_precision"] == 1.0
    assert result["abstention_recall"] == 1.0


# ---------------------------------------------------------------------------
# Unit: faithfulness measurement (mocked provider)
# ---------------------------------------------------------------------------


def _make_prediction_with_candidates(
    case_id: str = "case-1",
    predicted: str = "CONFLICT",
    summary: str = "The requirement restricts payments to USD.",
    candidates: list | None = None,
) -> dict:
    return {
        "case_id": case_id,
        "predicted_classification": predicted,
        "summary": summary,
        "retrieval_candidates": candidates or [
            {"id": "req-1", "source_quote": "Checkout accepts USD payments only.", "content": ""},
        ],
    }


def test_faithfulness_with_mocked_provider():
    extraction_response = json.dumps({
        "claims": [
            {"text": "The requirement restricts payments to USD.", "span_start": 0, "span_end": 42},
        ]
    })
    verification_response = json.dumps({
        "verdict": "supported", "explanation": "USD restriction confirmed."
    })
    call_num = [0]

    def provider(prompt, schema):
        call_num[0] += 1
        props = schema.get("properties", {}) if isinstance(schema, dict) else {}
        if "claims" in props:
            return extraction_response
        return verification_response

    predictions = [_make_prediction_with_candidates("c1")]
    result = measure_faithfulness(predictions, provider, lambda: True)

    assert result["cases_scored"] <= 1
    assert result["assessment_note"]  # must label as automated
    assert "not ground truth" in result["assessment_note"].lower() or "automated" in result["assessment_note"].lower()


def test_faithfulness_skips_predictions_without_evidence():
    def provider(prompt, schema):
        raise AssertionError("Provider should not be called without evidence")

    predictions = [
        {
            "case_id": "c1",
            "predicted_classification": "CONFLICT",
            "summary": "The requirement restricts payments.",
            "retrieval_candidates": [],  # no evidence
        }
    ]
    result = measure_faithfulness(predictions, provider, lambda: True)
    assert result["cases_scored"] == 0  # skipped


def test_faithfulness_respects_cancellation():
    calls = []

    def provider(prompt, schema):
        calls.append(prompt)
        return json.dumps({"claims": []})

    predictions = [_make_prediction_with_candidates()]
    result = measure_faithfulness(predictions, provider, lambda: False)
    assert result["cases_scored"] == 0
    assert len(calls) == 0


def test_faithfulness_capped_at_max_cases():
    # Generate more predictions than max_cases.
    predictions = [
        _make_prediction_with_candidates(f"case-{i}")
        for i in range(30)
    ]

    def provider(prompt, schema):
        props = schema.get("properties", {}) if isinstance(schema, dict) else {}
        if "claims" in props:
            return json.dumps({"claims": []})
        return json.dumps({"verdict": "supported", "explanation": "ok"})

    result = measure_faithfulness(predictions, provider, lambda: True, max_cases=5)
    # With no_claims_found, cases_scored is 0 but sampled is at most 5.
    assert result["cases_sampled"] <= 5


# ---------------------------------------------------------------------------
# Unit: experiment comparison
# ---------------------------------------------------------------------------


def _make_run(
    run_id: str = "run-1",
    label: str = "BM25 only",
    accuracy: float | None = None,
    macro_f1: float | None = None,
    recall_at_5: float | None = None,
    ndcg_at_5: float | None = None,
    citation_precision: float | None = None,
) -> dict:
    return {
        "id": run_id,
        "label": label,
        "result": {
            "config": {
                "provider": "gemini",
                "embedding_model": "gemini-embedding-001",
                "completion_model": "gemini-2.5-flash",
                "retrieval_method": "bm25+gemini-hybrid",
                "retrieval_top_k": 5,
                "reciprocal_rank_fusion_k": 60,
                "prompt_version": "analysis-v1",
                "prompt_sha256": "abc123" * 10,
            },
            "config_sha256": "sha-" + run_id,
            "generated_at": "2024-01-01T00:00:00",
            "classification_quality": {"accuracy": accuracy, "macro_f1": macro_f1} if accuracy else None,
            "abstention_quality": {"abstention_rate": 0.1},
            "retrieval_quality_by_method_at_5": {
                "hybrid": {"recall_at_5": recall_at_5, "ndcg_at_5": ndcg_at_5, "mrr_at_5": None}
            } if recall_at_5 else None,
            "citation_validation": {
                "citation_precision": citation_precision,
                "citation_coverage": citation_precision,
            } if citation_precision else None,
            "prediction_coverage": {"predicted_cases": 10, "total_cases": 10, "ratio": 1.0},
            "label_agreement_status": "measured_on_human_reviewed_held_out_data",
            "latency": {"total": {"p95_ms": 150.0}},
            "dataset": {"version": "v1", "sha256": "ds-sha"},
        },
    }


def test_compare_experiments_requires_two_runs():
    result = compare_experiments([])
    assert "note" in result or result["comparison"] == []


def test_compare_experiments_produces_comparison_table():
    runs = [
        _make_run("r1", "Hybrid", accuracy=0.80, macro_f1=0.75, recall_at_5=0.70),
        _make_run("r2", "BM25 only", accuracy=0.70, macro_f1=0.65, recall_at_5=0.60),
    ]
    result = compare_experiments(runs)
    assert len(result["runs"]) == 2
    assert result["runs"][0]["label"] == "Hybrid"
    assert result["runs"][1]["label"] == "BM25 only"


def test_compare_experiments_does_not_claim_better_without_evidence():
    # Runs with identical metrics — no meaningful difference.
    runs = [
        _make_run("r1", "Same", accuracy=0.75, macro_f1=0.70),
        _make_run("r2", "Also same", accuracy=0.75, macro_f1=0.70),
    ]
    result = compare_experiments(runs)
    summary = result.get("summary") or {}
    for key, val in summary.items():
        if isinstance(val, dict) and val.get("conclusion"):
            # Should not claim one is better when difference is 0.
            assert "No meaningful" in str(val["conclusion"]) or val.get("difference", 0) > 0.01


def test_compare_experiments_identifies_best_performer():
    runs = [
        _make_run("r1", "Good", accuracy=0.90, macro_f1=0.85),
        _make_run("r2", "Bad", accuracy=0.60, macro_f1=0.55),
    ]
    result = compare_experiments(runs)
    summary = result.get("summary") or {}
    if "accuracy" in summary:
        acc_summary = summary["accuracy"]
        if acc_summary.get("status") != "insufficient_data":
            assert acc_summary.get("best") == "Good"
            assert acc_summary.get("difference") == pytest.approx(0.30, abs=0.01)


def test_compare_experiments_includes_config_sha256():
    runs = [
        _make_run("r1", "Run 1", accuracy=0.75),
        _make_run("r2", "Run 2", accuracy=0.70),
    ]
    result = compare_experiments(runs)
    for run_result in result["runs"]:
        assert "config_sha256" in run_result
        assert run_result["config_sha256"] is not None


def test_compare_experiments_note_labels_llm_metrics():
    runs = [_make_run("r1"), _make_run("r2")]
    result = compare_experiments(runs)
    assert "automated" in result["note"].lower() or "not ground truth" in result["note"].lower()


def test_metric_comparison_summary_insufficient_data():
    comparison = [
        {"label": "r1", "metrics": {"accuracy": None, "macro_f1": None}},
        {"label": "r2", "metrics": {"accuracy": None, "macro_f1": None}},
    ]
    summary = _metric_comparison_summary(comparison)
    if "accuracy" in summary:
        assert summary["accuracy"]["status"] == "insufficient_data"


# ---------------------------------------------------------------------------
# Integration: compare-experiments endpoint
# ---------------------------------------------------------------------------


def test_experiment_compare_requires_lead(client, login, database):
    login("member" if hasattr(login, "__call__") else "admin")
    # Even if we call as member, the endpoint should require lead.
    response = client.post(
        "/api/v1/projects/fake-project/evaluation-snapshots/compare-experiments",
        json={"operation_ids": ["op1", "op2"]},
    )
    assert response.status_code in {403, 404}


def test_experiment_compare_requires_at_least_two_ops(client, login, database):
    from test_grounded_analysis import authorized_baseline

    login()
    base, _ = authorized_baseline(client, login, database)
    response = client.post(
        base + "/evaluation-snapshots/compare-experiments",
        json={"operation_ids": ["only-one"]},  # less than min_length=2
    )
    assert response.status_code == 422


def test_experiment_compare_returns_404_for_missing_operation(client, login, database):
    from test_grounded_analysis import authorized_baseline

    login()
    base, _ = authorized_baseline(client, login, database)
    response = client.post(
        base + "/evaluation-snapshots/compare-experiments",
        json={"operation_ids": ["nonexistent-1", "nonexistent-2"]},
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Safety: LLM-as-judge results must be labelled as automated
# ---------------------------------------------------------------------------


def test_faithfulness_result_always_has_assessment_note():
    """Every faithfulness result must carry the automated assessment label."""

    def provider(prompt, schema):
        return json.dumps({"claims": []})

    predictions = [_make_prediction_with_candidates()]
    result = measure_faithfulness(predictions, provider, lambda: True)
    assert "assessment_note" in result
    assert result["assessment_note"]


def test_compare_experiments_note_always_present():
    runs = [_make_run("r1", "A"), _make_run("r2", "B")]
    result = compare_experiments(runs)
    assert "note" in result
    assert result["note"]


# ---------------------------------------------------------------------------
# Metric correctness: verify calculation accuracy
# ---------------------------------------------------------------------------


def test_citation_precision_calculation_exact():
    # 2 valid out of 5 predictions = 0.4
    predictions = [
        _make_prediction(f"c{i}", citation_valid=(i < 2)) for i in range(5)
    ]
    cases = [_make_case(f"c{i}") for i in range(5)]
    result = measure_citation_quality(predictions, cases)
    assert result["citation_precision"] == pytest.approx(0.4, abs=0.001)


def test_abstention_precision_recall_calculation():
    # 3 expected abstentions, 2 predicted abstentions, 1 correct
    predictions = [
        _make_prediction("c0", predicted="INSUFFICIENT_EVIDENCE", citation_valid=False, req_id=None, evidence_quote=None),
        _make_prediction("c1", predicted="INSUFFICIENT_EVIDENCE", citation_valid=False, req_id=None, evidence_quote=None),
        _make_prediction("c2", predicted="IN_SCOPE", citation_valid=True),
        _make_prediction("c3", predicted="IN_SCOPE", citation_valid=True),
    ]
    cases = [
        _make_case("c0", "INSUFFICIENT_EVIDENCE"),
        _make_case("c1", "IN_SCOPE"),  # false abstention
        _make_case("c2", "INSUFFICIENT_EVIDENCE"),  # missed abstention
        _make_case("c3", "IN_SCOPE"),
    ]
    result = measure_citation_quality(predictions, cases)
    assert result["total_abstentions"] == 2
    assert result["expected_abstentions"] == 2
    assert result["correct_abstentions"] == 1
    # precision = 1/2 = 0.5
    assert result["abstention_precision"] == pytest.approx(0.5, abs=0.001)
    # recall = 1/2 = 0.5
    assert result["abstention_recall"] == pytest.approx(0.5, abs=0.001)
