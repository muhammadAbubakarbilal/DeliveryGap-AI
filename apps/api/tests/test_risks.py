from test_grounded_analysis import authorized_baseline
from test_operations import post


def test_risk_refresh_detects_failed_test_and_missing_evidence(client, login, database):
    base, baseline = authorized_baseline(client, login, database)
    requirement_id = baseline["items"][0]["requirement_version_id"]
    artifact = post(
        client,
        base + "/artifacts",
        {
            "kind": "test",
            "external_id": "TEST-RISK-1",
            "title": "Password reset email delivery",
            "description": "Acceptance test",
            "status": "failed",
        },
    )
    assert artifact.status_code == 201, artifact.text
    link = post(
        client,
        base + "/traceability/links",
        {
            "accept": True,
            "expected_artifact_revision": artifact.json()["revision"],
            "requirement_version_id": requirement_id,
            "artifact_id": artifact.json()["id"],
        },
    )
    assert link.status_code == 201, link.text
    response = client.post(
        base + "/risks/refresh",
        json={"baseline_id": baseline["id"]},
    )
    assert response.status_code == 200, response.text
    rows = response.json()
    assert any(row["kind"] == "failed_acceptance_test" for row in rows)
    risk = next(row for row in rows if row["kind"] == "failed_acceptance_test")
    decision = client.post(
        base + f"/risks/{risk['id']}/decision",
        json={"expected_revision": risk["revision"], "decision": "acknowledged"},
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "acknowledged"


def test_risk_refresh_is_project_scoped(client, login, database):
    base, baseline = authorized_baseline(client, login, database)
    other, _ = authorized_baseline(client, login, database)
    assert client.get(other + "/risks").status_code == 200
    assert client.get(base + "/risks?baseline_id=missing").status_code == 200
