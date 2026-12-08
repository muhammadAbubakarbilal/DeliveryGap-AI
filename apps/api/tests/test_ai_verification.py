import json
from pathlib import Path

import httpx
from app.ai_gateway import GeminiGateway
from app.config import Settings
from app.grounded_analysis import rank_candidates, run_analysis
from test_grounded_analysis import authorized_baseline, queued


def test_changed_queued_prompt_is_rejected_before_provider(client, login, database, monkeypatch):
    base, saved = authorized_baseline(client, login, database)
    operation = queued(client, base, saved).json()
    monkeypatch.setattr("app.grounded_analysis.PROMPT", "changed prompt")

    def forbidden(_):
        raise AssertionError("Provider must not execute drifted configuration")

    run_analysis(database, operation["id"], forbidden, forbidden)
    result = client.get(base + f"/operations/{operation['id']}").json()
    assert result["status"] == "failed"
    assert "configuration differs" in result["error"]


def test_database_rankings_preserve_rrf_without_python_vectors():
    documents = [{"id": "a", "text": "alpha"}, {"id": "b", "text": "beta"}]
    actual = rank_candidates(documents, "alpha", [1.0, 0.0], {}, [("b", 1.0), ("a", 0.5)])
    assert [row["id"] for row in actual["semantic"]] == ["b", "a"]
    assert actual["hybrid"][0]["id"] == "a"
    assert actual["hybrid"][0]["rrf_score"] == 1 / 61 + 1 / 62


def test_changed_evaluation_prompt_rejected_before_provider(client, login, database, monkeypatch):
    from app.domains.evaluation import evaluation_service
    from test_operations import post

    base, _ = authorized_baseline(client, login, database)
    operation = post(
        client,
        base + "/evaluation-jobs",
        {"fixture_id": "shopflow-v1", "confirm_synthetic_provider_send": True},
    ).json()
    monkeypatch.setattr(evaluation_service, "PROMPT", "changed")
    evaluation_service.run_evaluation(database, operation["id"])
    result = client.get(base + f"/operations/{operation['id']}").json()
    assert result["status"] == "failed"
    assert "configuration or dataset changed" in result["error"]


def test_usage_is_allowlisted_and_no_prompt_or_key_is_recorded():
    gateway = GeminiGateway(
        Settings(gemini_api_key="secret-probe"),
        httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": "{}"}]}}],
                    "usageMetadata": {
                        "promptTokenCount": 12,
                        "candidatesTokenCount": 3,
                        "totalTokenCount": 15,
                        "unsafe": "secret-probe",
                    },
                },
            )
        ),
    )
    assert gateway.complete("synthetic prompt") == "{}"
    assert gateway.observations[0]["usage"]["totalTokenCount"] == 15
    assert gateway.observations[0]["measured_cost"] is None
    assert "secret-probe" not in json.dumps(gateway.observations)
    assert "synthetic prompt" not in json.dumps(gateway.observations)


def test_candidate_datasets_have_resolvable_sources_and_honest_review_status():
    root = Path(__file__).resolve().parents[3] / "datasets/eval"
    families = set()
    for name in ("clinic-v1", "fleet-v1", "archive-v1"):
        fixture = json.loads((root / f"{name}.json").read_text())
        families.add(fixture["family_id"])
        assert fixture["review_status"] == "pending_human_review"
        assert fixture["split"] == "held_out_candidate"
        assert len(fixture["requirements"]) > 5
        source = (root / fixture["source_path"]).read_text()
        codes = {row["code"] for row in fixture["requirements"]}
        spans = {row["span_id"] for row in fixture["requirements"]}
        assert all(row["quote"] in source for row in fixture["requirements"])
        assert len({row["expected_class"] for row in fixture["cases"]}) == 5
        for case in fixture["cases"]:
            assert set(case["relevant_requirement_codes"]) <= codes
            assert set(case["gold_evidence_span_ids"]) <= spans
            assert case["human_citation_support"] is None
    assert len(families) == 3
