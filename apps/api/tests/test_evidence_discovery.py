import json

import pytest
from app.ai_gateway import GatewayUnavailable
from app.domains.evidence.evidence_discovery import run_discovery
from test_grounded_analysis import authorized_baseline, fixed_embeddings
from test_operations import post


@pytest.mark.parametrize("mode", ["valid", "rejected", "invented", "failure", "stale"])
def test_discovery_unlinked_evidence_review_and_isolation(
    client, login, database, monkeypatch, mode
):
    base, baseline = authorized_baseline(client, login, database)
    artifact = post(
        client,
        base + "/artifacts",
        {
            "kind": "test",
            "external_id": "USD-acceptance",
            "title": "Checkout USD acceptance",
            "description": "USD checkout rejected",
            "status": "failed",
        },
    ).json()
    requirement = baseline["items"][0]["requirement_version_id"]
    body = {"baseline_id": baseline["id"], "requirement_version_id": requirement}

    class Gateway:
        observations = []

        def embed_many(self, inputs, **kwargs):
            return fixed_embeddings(inputs)

        def complete(self, prompt, **kwargs):
            if mode == "failure":
                raise GatewayUnavailable("Provider unavailable")
            if mode == "stale":
                post(
                    client,
                    base + "/artifacts",
                    {
                        "kind": "test",
                        "external_id": "USD-acceptance",
                        "title": "Changed test",
                        "expected_revision": 1,
                    },
                )
            return json.dumps(
                {
                    "suggestions": [
                        {
                            "artifact_id": "invented" if mode == "invented" else artifact["id"],
                            "explanation": (
                                "The failed acceptance test concerns the approved USD checkout "
                                "behavior."
                            ),
                            "quote": "USD checkout rejected",
                        }
                    ]
                }
            )

    monkeypatch.setattr(
        "app.domains.evidence.evidence_discovery.get_ai_provider", lambda _: Gateway()
    )
    queued = post(client, base + "/evidence-discovery", body)
    assert queued.status_code == 202, queued.text
    run_discovery(database, queued.json()["id"])
    run_discovery(database, queued.json()["id"])
    saved = client.get(base + "/operations/" + queued.json()["id"]).json()
    trace = client.get(base + "/traceability", params={"baseline_id": baseline["id"]}).json()
    if mode in {"valid", "rejected"}:
        assert saved["status"] == "succeeded", saved
        assert set(saved["result"]["retrieval_rankings"]) == {"lexical", "semantic", "hybrid"}
        link = trace[0]["links"][0]
        assert link["origin"] == "ai" and link["review_status"] == "proposed"
        decision = "accepted" if mode == "valid" else "rejected"
        reviewed = client.post(
            base + "/traceability/links/" + link["id"] + "/review",
            json={
                "expected_revision": link["revision"],
                "expected_artifact_revision": 1,
                "review_status": decision,
            },
        )
        assert reviewed.status_code == 200, reviewed.text
        reloaded = client.get(base + "/traceability", params={"baseline_id": baseline["id"]}).json()
        assert reloaded[0]["links"][0]["review_status"] == decision
        assert reloaded[0]["links"][0]["reviewed_by"] is not None
    else:
        assert saved["status"] == "failed"
        assert not trace[0]["links"]
    login("outsider")
    assert post(client, base + "/evidence-discovery", body).status_code == 404
    assert client.get(base + "/operations/" + queued.json()["id"]).status_code == 404
