import json

import pytest
from app.ai_gateway import GatewayUnavailable
from app.assistant_service import run_assistant
from test_grounded_analysis import authorized_baseline
from test_operations import post


@pytest.mark.parametrize("mode", ["valid", "invalid", "quota", "embedding_quota", "cancel"])
def test_assistant_grounding_failure_cancellation_and_replay(
    client, login, database, monkeypatch, mode
):
    base, baseline = authorized_baseline(client, login, database)
    response = post(
        client,
        base + "/assistant",
        {"question": "What checkout requirement was approved?", "baseline_id": baseline["id"]},
        "question",
    )
    assert response.status_code == 202, response.text
    identifier = response.json()["id"]
    calls = []

    class Gateway:
        observations = []
        should_continue = None

        def embed_many(self, inputs, **_kwargs):
            if mode == "embedding_quota":
                raise GatewayUnavailable("HTTP 429", category="quota_exhausted", retryable=False)
            return [[1.0, *([0.0] * 1023)] for _ in inputs]

        def complete(self, prompt, **kwargs):
            calls.append(prompt)
            if mode == "quota":
                raise GatewayUnavailable("HTTP 429", category="quota_exhausted", retryable=False)
            if mode == "cancel":
                assert client.post(base + f"/operations/{identifier}/cancel").status_code == 200
            records = json.loads(prompt.split("QUESTION AND RECORDS:\n")[1])["records"]
            assert records
            assert any(row["code"] == "source_document" for row in records)
            return json.dumps(
                {
                    "statements": [
                        {
                            "text": "Synthetic fixture answer",
                            "record_id": records[0]["id"],
                            "quote": "invented" if mode == "invalid" else records[0]["content"],
                        }
                    ],
                    "insufficient_evidence": False,
                }
            )

    monkeypatch.setattr("app.assistant_service.get_ai_provider", lambda _: Gateway())
    run_assistant(database, identifier)
    run_assistant(database, identifier)
    assert len(calls) == (0 if mode == "embedding_quota" else 1)
    saved = client.get(base + f"/operations/{identifier}").json()
    assert saved["status"] == (
        "succeeded" if mode == "valid" else "cancelled" if mode == "cancel" else "failed"
    )
    if mode in {"invalid", "quota", "embedding_quota"}:
        assert "answer" not in saved["result"]
    if mode == "valid":
        source_records = [
            row for row in saved["result"]["records"] if row["code"] == "source_document"
        ]
        assert source_records
        assert source_records[0]["source_span_id"] == source_records[0]["id"]
        result = saved["result"]
        assert result["retrieval"] == "project_hybrid_bm25_embedding_rrf"
        assert result["retrieval_parameters"]["embedding_dimensions"] == 1024
        assert result["retrieval_rankings"]["hybrid"]
        assert result["retrieval_provenance"]["scores_are_confidence"] is False
        assert "retrieval_embedding" in result["stage_timings_ms"]
        assert "completion" in result["stage_timings_ms"]
        assert "citation_validation" in result["stage_timings_ms"]
    if mode in {"quota", "embedding_quota"}:
        assert saved["display_status"] == "Quota exhausted"
    login("outsider")
    assert client.get(base + f"/operations/{identifier}").status_code == 404
