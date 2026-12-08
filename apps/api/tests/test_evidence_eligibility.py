import pytest
from app.domains.integrations.integration_models import IntegrationConnection, IntegrationRecord
from app.domains.reporting.report_service import freeze
from app.workflow_explanations import _context
from test_operations import baseline, post


@pytest.mark.parametrize("consumer", ["overview", "impact", "explanation", "report", "dashboard"])
def test_revoked_binding_is_not_current_evidence(client, login, database, monkeypatch, consumer):
    base, saved = baseline(client, login, database)
    project_id = base.rsplit("/", 1)[-1]
    finding = post(
        client,
        base + "/analysis",
        {"baseline_id": saved["id"], "input_text": "Add EUR and GBP checkout."},
    ).json()["findings"][0]
    artifact = post(
        client,
        base + "/artifacts",
        {"kind": "task", "external_id": "old-issue", "title": "Former source", "status": "done"},
    ).json()
    assert (
        post(
            client,
            base + "/traceability/links",
            {
                "artifact_id": artifact["id"],
                "requirement_version_id": finding["requirement_version_id"],
                "accept": True,
                "expected_artifact_revision": 1,
            },
        ).status_code
        == 201
    )
    with database() as db:
        original = freeze(db, project_id, saved["id"])
        connection = IntegrationConnection(
            project_id=project_id,
            provider="jira",
            actor_id="admin",
            status="connected",
            binding_generation="new",
        )
        db.add(connection)
        db.flush()
        db.add(
            IntegrationRecord(
                connection_id=connection.id,
                project_id=project_id,
                external_id="old-issue",
                source_url="https://example.com/old",
                title="Former source",
                artifact_id=artifact["id"],
                status="unavailable",
                binding_generation="old",
            )
        )
        db.commit()
    assert original["requirements"][0]["links"]
    if consumer == "overview":
        result = client.get(base + "/overview", params={"baseline_id": saved["id"]}).json()
        assert result["accepted_current_evidence"] == 0
    elif consumer == "impact":
        assert client.get(base + f"/findings/{finding['id']}/impact").json()["tasks"] == []
    elif consumer == "explanation":
        with database() as db:
            context, _ = _context(db, project_id, "impact", finding["id"])
            assert context["linked_current_tasks"] == []
    elif consumer == "report":
        with database() as db:
            snapshot = freeze(db, project_id, saved["id"])
            assert snapshot["requirements"][0]["links"] == []
            assert snapshot["tasks"] == []
        assert original["requirements"][0]["links"][0]["review_status"] == "accepted"
    else:
        from app.config import get_settings

        monkeypatch.setattr(get_settings(), "portfolio_admin_emails", "admin@example.com")
        login("admin")
        response = client.get("/api/v1/management/dashboard")
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["projects"][0]["evidence_gaps"] == 1
        assert any(
            item["kind"] == "Requirement lacks accepted evidence" for item in result["actions"]
        )
