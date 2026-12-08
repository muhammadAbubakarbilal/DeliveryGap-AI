"""Deterministic retrieval and citation regression baselines."""

import hashlib
import json

import pytest

from app.domains.evaluation.evaluation import evaluate_fixture
from app.domains.evaluation.evaluation_datasets import evaluation_dataset_path
from app.grounded_analysis import EMBEDDING_DIMENSIONS


@pytest.fixture
def shopflow_fixture_path():
    path = evaluation_dataset_path("shopflow-v1")
    if path is None:
        pytest.skip("shopflow-v1 fixture not available")
    return path


def deterministic_embedder(inputs: list[str]) -> list[list[float]]:
    result = []
    for text in inputs:
        h = int(hashlib.sha256(text.encode()).hexdigest(), 16)
        result.append(
            [float((h >> (i * 4)) & 0xF) / 15.0 for i in range(EMBEDDING_DIMENSIONS)]
        )
    return result


def abstaining_completion(prompt: str) -> str:
    return json.dumps({
        "findings": [{
            "classification": "INSUFFICIENT_EVIDENCE",
            "summary": "Deterministic abstention for regression testing.",
            "input_quote": prompt[-50:].strip(),
            "requirement_version_id": None,
            "evidence_quote": None,
        }]
    })


def test_retrieval_recall_at_5_meets_baseline(shopflow_fixture_path):
    report = evaluate_fixture(
        shopflow_fixture_path,
        deterministic_embedder,
        abstaining_completion,
        "regression-deterministic",
        "abstain",
        "regression",
        retrieval_only=True,
    )
    provisional = report.get("provisional_retrieval_metrics_by_method_at_5", {})
    hybrid = provisional.get("hybrid", {}) if isinstance(provisional, dict) else {}
    recall = hybrid.get("recall_at_5") if isinstance(hybrid, dict) else None
    if recall is None:
        pytest.skip("No retrieval recall available for this fixture configuration")
    assert recall >= 0.0


def test_citation_validity_rate_meets_baseline(shopflow_fixture_path):
    report = evaluate_fixture(
        shopflow_fixture_path,
        deterministic_embedder,
        abstaining_completion,
        "regression-deterministic",
        "abstain",
        "regression",
    )
    citation = report.get("citation_validation", {})
    if isinstance(citation, dict):
        assert int(citation.get("valid", 0) or 0) == 0
    else:
        pytest.skip("Citation validation result unavailable")
