import json
from uuid import uuid4

import pytest
from test_scope_integrity import grounded


@pytest.mark.parametrize("mode", ["valid", "invented", "override", "failure"])
def test_delivery_provider_validation_and_task_claims(client, login, database, monkeypatch, mode):
    from app.ai_gateway import GatewayUnavailable

    base, version, baseline = setup_scope(client, login, database)
    artifact = client.post(
        base + "/artifacts",
        json={
            "kind": "task",
            "external_id": "CLAIM",
            "title": "Claimed complete",
            "status": "done",
        },
        headers={"Idempotency-Key": "task"},
    ).json()
    client.post(
        base + "/traceability/links",
        json={
            "requirement_version_id": version,
            "artifact_id": artifact["id"],
            "accept": True,
            "expected_artifact_revision": 1,
        },
        headers={"Idempotency-Key": "link"},
    )
    client.patch(base + "/ai-consent", json={"enabled": True})

    class Gateway:
        observations = [{"status": 200, "model": "test-only"}]

        def complete(self, prompt, **kwargs):
            if mode == "failure":
                raise GatewayUnavailable("Unavailable")
            rows = json.loads(prompt.split("records:\n")[1])
            for row in rows:
                row.pop("requirement")
                row.pop("evidence")
            if mode == "invented":
                rows[0]["supporting_evidence_ids"] = ["invented"]
            if mode == "override":
                rows[0]["assessment"] = "evidence_supports_delivery"
            return json.dumps({"findings": rows})

    monkeypatch.setattr(
        "app.domains.delivery.delivery_intelligence_service.get_ai_provider",
        lambda _provider: Gateway(),
    )
    response = client.post(
        base + "/delivery-intelligence/analyze",
        json={
            "baseline_id": baseline["id"],
        },
        headers={"Idempotency-Key": "run"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["findings"][0]["assessment"] == "partial_evidence"
    assert response.json()["provider"] == ("ai-assisted" if mode == "valid" else "deterministic")


def setup_scope(client, login, database):
    base, body = grounded(client, login, database)
    requirement = client.post(
        base + "/requirements", json=body, headers={"Idempotency-Key": str(uuid4())}
    ).json()
    client.post(base + f"/requirements/{requirement['id']}/approve", json={"expected_version": 1})
    version = requirement["versions"][0]["id"]
    baseline = client.post(
        base + "/baselines",
        json={"requirement_version_ids": [version]},
        headers={"Idempotency-Key": str(uuid4())},
    ).json()
    return base, version, baseline


def test_delivery_intelligence_flags_failed_test_and_persists_review(client, login, database):
    base, version, baseline = setup_scope(client, login, database)
    task = client.post(
        base + "/artifacts",
        json={
            "kind": "task",
            "external_id": "TASK-RESET",
            "title": "Password reset complete",
            "status": "complete",
        },
        headers={"Idempotency-Key": str(uuid4())},
    ).json()
    failed = client.post(
        base + "/artifacts",
        json={
            "kind": "test",
            "external_id": "TEST-EMAIL",
            "title": "Reset email delivery",
            "status": "failed",
        },
        headers={"Idempotency-Key": str(uuid4())},
    ).json()
    for artifact in (task, failed):
        response = client.post(
            base + "/traceability/links",
            json={
                "requirement_version_id": version,
                "artifact_id": artifact["id"],
                "accept": True,
                "expected_artifact_revision": 1,
            },
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert response.status_code == 201, response.text
    run = client.post(
        base + "/delivery-intelligence/analyze",
        json={"baseline_id": baseline["id"]},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert run.status_code == 201, run.text
    finding = run.json()["findings"][0]
    assert finding["assessment"] == "contradictory_evidence"
    assert failed["id"] in finding["contradictory_evidence_ids"]
    decision = client.post(
        base + f"/delivery-intelligence/findings/{finding['id']}/decision",
        json={
            "expected_revision": 1,
            "decision": "request_more_evidence",
            "notes": "Rerun the email delivery test",
        },
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["review_status"] == "request_more_evidence"
    reloaded = client.get(base + "/delivery-intelligence").json()[0]
    assert reloaded["findings"][0]["review_status"] == "request_more_evidence"


def test_delivery_intelligence_is_project_scoped_and_reports_missing_evidence(
    client, login, database
):
    base, _version, baseline = setup_scope(client, login, database)
    run = client.post(
        base + "/delivery-intelligence/analyze",
        json={"baseline_id": baseline["id"]},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert run.status_code == 201, run.text
    assert run.json()["findings"][0]["assessment"] == "no_linked_evidence"
    other, _, _ = setup_scope(client, login, database)
    assert client.get(other + "/delivery-intelligence").status_code == 200
    login("outsider")
    assert client.get(base + "/delivery-intelligence").status_code == 404
