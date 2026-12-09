import logging
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from app.config import get_settings
from app.domains.integrations import integration_oauth
from app.domains.integrations.integration_models import (
    IntegrationConnection,
    IntegrationRecord,
)
from app.domains.integrations.integration_providers import DriveClient, JiraClient
from app.domains.sources.source_models import DocumentVersion
from app.domains.sources.source_storage import FilesystemStorage
from app.evidence_models import DeliveryArtifact
from app.jobs.integration_jobs import run_sync
from app.main import app  # noqa: F401
from app.models import Member, now
from app.operation_models import Operation
from cryptography.fernet import Fernet
from sqlalchemy import select


@pytest.fixture
def configured(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "integration_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "jira_oauth_client_id", "synthetic-jira-client")
    monkeypatch.setattr(settings, "jira_oauth_client_secret", "synthetic-jira-secret")
    monkeypatch.setattr(settings, "google_oauth_client_id", "synthetic-google-client")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "synthetic-google-secret")
    return settings


def project(client, login):
    login("admin")
    response = client.post(
        "/api/v1/projects",
        json={"name": "Integration test"},
        headers={"Idempotency-Key": "integration-project"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def connect(client, project_id, provider, monkeypatch):
    base = f"/api/v1/projects/{project_id}/integrations"
    response = client.post(
        base + f"/{provider}/authorize", json={"share_selected_copies_with_project": True}
    )
    assert response.status_code == 200, response.text
    query = parse_qs(urlsplit(response.json()["url"]).query)
    monkeypatch.setattr(
        integration_oauth,
        "exchange",
        lambda *args, **kwargs: {
            "access_token": "synthetic-access",
            "refresh_token": "synthetic-refresh",
            "expires_at": 9999999999,
        },
    )
    callback = (
        f"/api/v1/integrations/{provider}/callback?state={query['state'][0]}&code=synthetic-code"
    )
    response = client.get(callback, follow_redirects=False)
    assert response.status_code == 303, response.text
    return base, callback, query


def test_oauth_state_is_single_use_and_credentials_are_encrypted(
    client, login, database, configured, monkeypatch
):
    project_id = project(client, login)
    base, callback, query = connect(client, project_id, "drive", monkeypatch)
    assert query["code_challenge_method"] == ["S256"]
    assert client.get(callback).status_code == 400
    public = client.get(base)
    assert "synthetic-access" not in public.text
    assert "encrypted_tokens" not in public.text
    with database() as db:
        connection = db.scalar(select(IntegrationConnection))
        assert connection is not None
        assert "synthetic-access" not in connection.encrypted_tokens
        assert (
            integration_oauth.unseal(connection.encrypted_tokens)["refresh_token"]
            == "synthetic-refresh"
        )


def test_oauth_cannot_be_completed_by_another_session(client, login, configured):
    project_id = project(client, login)
    response = client.post(
        f"/api/v1/projects/{project_id}/integrations/jira/authorize",
        json={"share_selected_copies_with_project": True},
    )
    state = parse_qs(urlsplit(response.json()["url"]).query)["state"][0]
    login("outsider")
    assert (
        client.get(f"/api/v1/integrations/jira/callback?state={state}&code=fake").status_code == 400
    )
    assert client.get(f"/api/v1/projects/{project_id}/integrations").status_code == 404


def test_oauth_exchange_failure_logs_only_safe_context(
    client, login, configured, monkeypatch, caplog
):
    project_id = project(client, login)
    response = client.post(
        f"/api/v1/projects/{project_id}/integrations/drive/authorize",
        json={"share_selected_copies_with_project": True},
    )
    state = parse_qs(urlsplit(response.json()["url"]).query)["state"][0]

    class FailingClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            request = httpx.Request("POST", "https://oauth2.googleapis.com/token")
            raise httpx.ConnectError("synthetic-secret", request=request)

    monkeypatch.setattr(integration_oauth.httpx, "Client", FailingClient)
    with caplog.at_level(logging.WARNING, logger="app.integration_oauth"):
        callback = client.get(
            f"/api/v1/integrations/drive/callback?state={state}&code=synthetic-code"
        )

    request_id = callback.headers["x-request-id"]
    assert callback.status_code == 400
    assert "oauth_token_exchange_failed provider=drive" in caplog.text
    assert f"request_id={request_id}" in caplog.text
    assert "failure_type=ConnectError" in caplog.text
    assert "synthetic-secret" not in caplog.text
    assert "synthetic-code" not in caplog.text


def test_jira_sync_is_idempotent_and_done_is_not_verified_delivery(
    client, login, database, configured, monkeypatch
):
    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "jira", monkeypatch)
    monkeypatch.setattr(
        JiraClient, "sites", lambda self: [{"id": "site-1", "url": "https://test.atlassian.net"}]
    )
    monkeypatch.setattr(
        JiraClient,
        "request",
        lambda *args, **kwargs: {
            "id": "100",
            "key": "TEST",
            "name": "Authorized Jira project",
        },
    )
    assert (
        client.post(
            base + "/jira/mapping", json={"site_id": "site-1", "project_id": "100"}
        ).status_code
        == 200
    )
    monkeypatch.setattr(
        JiraClient,
        "issues",
        lambda *args: {
            "issues": [
                {
                    "id": "200",
                    "key": "TEST-1",
                    "fields": {
                        "summary": "Checkout",
                        "description": "USD checkout",
                        "project": {"id": "100"},
                        "status": {"name": "Done"},
                        "issuetype": {"name": "Task"},
                        "updated": "2026-11-05T00:00:00Z",
                    },
                }
            ]
        },
    )
    monkeypatch.setattr(
        JiraClient, "history", lambda *args: {"total": 0, "comments": [], "values": []}
    )
    for key in ("first-sync", "second-sync"):
        response = client.post(base + "/jira/sync", headers={"Idempotency-Key": key})
        assert response.status_code == 202, response.text
        operation_id = response.json()["id"]
        run_sync(database, operation_id)
        with database() as db:
            assert db.get_one(Operation, operation_id).status == "succeeded"
    with database() as db:
        artifacts = list(db.scalars(select(DeliveryArtifact)))
        assert len(artifacts) == 1
        assert artifacts[0].revision == 1
        assert artifacts[0].status == "recorded"
        assert db.scalar(select(IntegrationRecord)).details["source_status"] == "Done"
    from app.domains.integrations.integration_access import (
        current_artifact_clause,
        retrieval_available,
        verify_remote_access,
    )
    from app.domains.integrations.integration_providers import IntegrationFailure

    monkeypatch.setattr(
        JiraClient, "issue", lambda *args: {"id": "200", "fields": {"project": {"id": "100"}}}
    )
    verify_remote_access(database, project_id)
    monkeypatch.setattr(
        JiraClient, "issue", lambda *args: {"id": "200", "fields": {"project": {"id": "999"}}}
    )
    with pytest.raises(IntegrationFailure, match="mapped project"):
        verify_remote_access(database, project_id)
    with database() as db:
        assert retrieval_available(db, project_id)
        assert db.scalar(select(DeliveryArtifact.id).where(current_artifact_clause())) is None
    assert client.post(base + "/jira/disconnect").status_code == 204
    assert (
        client.post(
            base + "/jira/sync", headers={"Idempotency-Key": "after-disconnect"}
        ).status_code
        == 409
    )


def test_jira_sync_roles_and_auto_sync_manager_boundary(
    client, login, database, configured, monkeypatch
):
    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "jira", monkeypatch)
    monkeypatch.setattr(
        JiraClient, "sites", lambda self: [{"id": "site-1", "url": "https://test.atlassian.net"}]
    )
    monkeypatch.setattr(
        JiraClient, "request", lambda *args, **kwargs: {"id": "100", "key": "TEST", "name": "Test"}
    )
    assert (
        client.post(
            base + "/jira/mapping", json={"site_id": "site-1", "project_id": "100"}
        ).status_code
        == 200
    )
    with database() as db:
        db.add_all(
            [
                Member(project_id=project_id, user_id="member", role="member"),
                Member(project_id=project_id, user_id="lead", role="lead"),
                Member(project_id=project_id, user_id="reviewer", role="reviewer"),
            ]
        )
        db.commit()
    login("lead")
    assert (
        client.post(
            base + "/jira/mapping", json={"site_id": "site-1", "project_id": "100"}
        ).status_code
        == 403
    )
    assert client.get(base + "/jira/browse?site=site-1").status_code == 403
    assert client.post(base + "/jira/disconnect").status_code == 403
    assert (
        client.put(base + "/drive/selection", json={"file_ids": ["drive-file"]}).status_code == 403
    )
    assert (
        client.post(
            base + "/jira/authorize",
            json={"share_selected_copies_with_project": True},
        ).status_code
        == 403
    )
    login("member")
    response = client.post(base + "/jira/sync", headers={"Idempotency-Key": "member-sync"})
    assert response.status_code == 202, response.text
    assert (
        client.post(
            base + "/jira/mapping", json={"site_id": "site-1", "project_id": "100"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            base + "/jira/authorize",
            json={"share_selected_copies_with_project": True},
        ).status_code
        == 403
    )
    assert (
        client.put(
            base + "/jira/auto-sync",
            json={"enabled": True, "interval_minutes": 60},
        ).status_code
        == 403
    )
    assert (
        client.put(base + "/drive/selection", json={"file_ids": ["drive-file"]}).status_code == 403
    )
    login("reviewer")
    assert (
        client.post(base + "/jira/sync", headers={"Idempotency-Key": "reviewer-sync"}).status_code
        == 403
    )
    login("admin")
    assert (
        client.put(
            base + "/jira/auto-sync",
            json={"enabled": True, "interval_minutes": 4},
        ).status_code
        == 422
    )


def test_jira_auto_sync_uses_durable_sessionless_job_and_incremental_cursor(
    client, login, database, configured, monkeypatch
):
    from datetime import datetime, timedelta

    from app.jobs.integration_jobs import enqueue_due_jira_syncs

    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "jira", monkeypatch)
    monkeypatch.setattr(
        JiraClient, "sites", lambda self: [{"id": "site-1", "url": "https://test.atlassian.net"}]
    )
    monkeypatch.setattr(
        JiraClient,
        "request",
        lambda *args, **kwargs: {"id": "100", "key": "TEST", "name": "Test"},
    )
    assert (
        client.post(
            base + "/jira/mapping", json={"site_id": "site-1", "project_id": "100"}
        ).status_code
        == 200
    )
    configured_response = client.put(
        base + "/jira/auto-sync",
        json={"enabled": True, "interval_minutes": 5},
    )
    assert configured_response.status_code == 200, configured_response.text
    real_issues = JiraClient.issues
    with database() as db:
        connection = db.scalar(select(IntegrationConnection))
        connection.next_auto_sync_at = now() - timedelta(seconds=1)
        db.commit()
    monkeypatch.setattr(
        JiraClient,
        "issues",
        lambda *args: {
            "issues": [
                {
                    "id": "200",
                    "key": "TEST-1",
                    "fields": {
                        "summary": "Checkout",
                        "project": {"id": "100"},
                        "updated": "2026-11-05T00:00:00Z",
                    },
                }
            ]
        },
    )
    monkeypatch.setattr(
        JiraClient, "history", lambda *args: {"total": 0, "comments": [], "values": []}
    )
    assert enqueue_due_jira_syncs(database) == 1
    with database() as db:
        operation = db.scalar(select(Operation).where(Operation.kind == "integration_sync"))
        assert operation is not None
        assert operation.payload["trigger"] == "automatic"
        assert "session_id" not in operation.payload
        operation_id = operation.id
    run_sync(database, operation_id)
    with database() as db:
        assert db.get_one(Operation, operation_id).status == "succeeded"
        connection = db.scalar(select(IntegrationConnection))
        assert connection.jira_updated_cursor is not None
        assert connection.jira_full_sync_at is not None
        assert connection.auto_sync_enabled
        from app.security import aware

        assert aware(connection.next_auto_sync_at) > now()
        stored_cursor = connection.jira_updated_cursor
        connection.next_auto_sync_at = now() - timedelta(seconds=1)
        db.commit()
    incremental_queries = []
    monkeypatch.setattr(
        JiraClient,
        "issues",
        lambda self, site, remote_project, page=None, updated_since=None: (
            incremental_queries.append(updated_since) or {"issues": []}
        ),
    )
    assert enqueue_due_jira_syncs(database) == 1
    with database() as db:
        incremental_operation = db.scalar(
            select(Operation).where(
                Operation.kind == "integration_sync", Operation.id != operation_id
            )
        )
        assert incremental_operation is not None
        incremental_id = incremental_operation.id
    run_sync(database, incremental_id)
    with database() as db:
        assert db.get_one(Operation, incremental_id).status == "succeeded"
    expected_cursor = (datetime.fromisoformat(stored_cursor) - timedelta(hours=15)).isoformat()
    assert incremental_queries == [expected_cursor]

    requests = []
    monkeypatch.setattr(
        JiraClient,
        "request",
        lambda self, url, params=None: requests.append(params) or {"issues": []},
    )
    real_issues(JiraClient("synthetic"), "site-1", "100", updated_since="2026-11-05T12:30:00+00:00")
    assert requests[0]["jql"] == (
        'project = 100 AND updated >= "2026-11-05 12:30" ORDER BY updated ASC, id ASC'
    )


def test_jira_reassignment_fences_queued_sync_and_hides_old_artifacts(
    client, login, database, configured, monkeypatch
):
    from app.domains.integrations.integration_access import current_artifact_clause

    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "jira", monkeypatch)
    monkeypatch.setattr(
        JiraClient, "sites", lambda self: [{"id": "site-1", "url": "https://test.atlassian.net"}]
    )
    monkeypatch.setattr(
        JiraClient,
        "request",
        lambda self, url, **kwargs: (
            {"id": "100", "key": "OLD", "name": "Old"}
            if url.endswith("/100")
            else {"id": "101", "key": "NEW", "name": "New"}
        ),
    )
    assert (
        client.post(
            base + "/jira/mapping", json={"site_id": "site-1", "project_id": "100"}
        ).status_code
        == 200
    )
    with database() as db:
        connection = db.scalar(select(IntegrationConnection))
        old_generation = connection.binding_generation
        artifact = DeliveryArtifact(
            project_id=project_id,
            provider="jira",
            kind="task",
            external_id="site-1:200",
            title="Old project issue",
        )
        db.add(artifact)
        db.flush()
        db.add(
            IntegrationRecord(
                connection_id=connection.id,
                project_id=project_id,
                external_id="site-1:200",
                binding_generation=old_generation,
                source_url="https://test.atlassian.net/browse/OLD-1",
                title=artifact.title,
                artifact_id=artifact.id,
                status="synced",
            )
        )
        db.commit()
    queued = client.post(base + "/jira/sync", headers={"Idempotency-Key": "old-binding"})
    assert queued.status_code == 202, queued.text
    operation_id = queued.json()["id"]
    remapped = client.post(base + "/jira/mapping", json={"site_id": "site-1", "project_id": "101"})
    assert remapped.status_code == 200, remapped.text
    assert remapped.json()["remote_project_key"] == "NEW"
    with database() as db:
        connection = db.scalar(select(IntegrationConnection))
        record = db.scalar(select(IntegrationRecord))
        assert connection.binding_generation != old_generation
        assert record.status == "unavailable"
        assert db.scalar(select(DeliveryArtifact.id).where(current_artifact_clause())) is None
    run_sync(database, operation_id)
    with database() as db:
        assert db.get_one(Operation, operation_id).status == "failed"


def test_drive_reuses_ingestion_and_does_not_duplicate_unchanged_originals(
    client, login, database, configured, monkeypatch, tmp_path
):
    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "drive", monkeypatch)
    monkeypatch.setattr(
        DriveClient,
        "metadata",
        lambda self, file: {
            "id": file,
            "name": "Approved-looking scope",
            "mimeType": "application/vnd.google-apps.document",
            "version": "2",
            "modifiedTime": "2026-11-05T00:00:00Z",
        },
    )
    monkeypatch.setattr(
        DriveClient, "content", lambda *args: (b"Checkout accepts USD only.", ".txt", "text/plain")
    )
    monkeypatch.setattr("app.jobs.integration_jobs.get_storage", lambda: FilesystemStorage(tmp_path))
    assert client.put(base + "/drive/selection", json={"file_ids": ["file-1"]}).status_code == 200
    for key in ("drive-first", "drive-second"):
        response = client.post(base + "/drive/sync", headers={"Idempotency-Key": key})
        assert response.status_code == 202, response.text
        run_sync(database, response.json()["id"])
        with database() as db:
            operation = db.get_one(Operation, response.json()["id"])
            assert operation.status == "succeeded", operation.error
    with database() as db:
        assert len(list(db.scalars(select(DocumentVersion)))) == 1
        record = db.scalar(select(IntegrationRecord))
        assert record.document_id and record.source_version == "2"
        version = db.scalar(select(DocumentVersion))
        version_id = version.id
        version.status = "ready"
        from app.domains.sources.source_models import SourceSpan
        from app.models import Project

        db.add(
            SourceSpan(
                id="drive-source-span",
                project_id=project_id,
                version_id=version_id,
                ordinal=1,
                locator="paragraph 1",
                char_end=len("Checkout accepts USD only."),
                text="Checkout accepts USD only.",
            )
        )
        db.get_one(Project, project_id).external_ai_consent = True
        db.add(
            Operation(
                id="queued-drive-extraction",
                project_id=project_id,
                actor_id="member",
                kind="extraction",
                status="queued",
                payload={"source_version_id": version_id},
            )
        )
        db.add_all(
            [
                Member(project_id=project_id, user_id="member", role="member"),
                Member(project_id=project_id, user_id="lead", role="lead"),
            ]
        )
        db.commit()
    assert client.get(f"/api/v1/projects/{project_id}/baselines").json() == []
    from app.assistant_service import records as assistant_records
    from app.domains.integrations.integration_access import (
        retrieval_available,
        source_version_available,
    )
    from app.domains.sources.extraction import permitted

    with database() as db:
        assert source_version_available(db, version_id)
        assert permitted(db, db.get_one(Operation, "queued-drive-extraction"))
        assert any(
            row.get("source_span_id") == "drive-source-span"
            for row in assistant_records(db, project_id, "no-baseline")
        )
    login("lead")
    assert client.put(base + "/drive/selection", json={"file_ids": ["file-1"]}).status_code == 403
    assert (
        client.request("DELETE", base + "/drive/selection", json={"file_id": "file-1"}).status_code
        == 403
    )
    login("member")
    sync = client.post(base + "/drive/sync", headers={"Idempotency-Key": "member-drive-sync"})
    assert sync.status_code == 202, sync.text
    run_sync(database, sync.json()["id"])
    assert client.put(base + "/drive/selection", json={"file_ids": ["file-1"]}).status_code == 403
    assert (
        client.request("DELETE", base + "/drive/selection", json={"file_id": "file-1"}).status_code
        == 403
    )
    assert client.post(base + "/drive/disconnect").status_code == 403
    login("admin")
    removed = client.request("DELETE", base + "/drive/selection", json={"file_id": "file-1"})
    assert removed.status_code == 200, removed.text
    assert removed.json()["selected"] is False
    extraction = client.post(
        f"/api/v1/projects/{project_id}/requirements/extract",
        json={"source_version_id": version_id},
        headers={"Idempotency-Key": "unselected-drive-extraction"},
    )
    assert extraction.status_code == 409, extraction.text
    with database() as db:
        record = db.scalar(select(IntegrationRecord))
        assert record.status == "unselected"
        assert record.document_id
        assert db.get_one(DocumentVersion, version_id) is not None
        assert source_version_available(db, version_id) is False
        assert retrieval_available(db, project_id)
        assert permitted(db, db.get_one(Operation, "queued-drive-extraction")) is False
        assert not any(
            row.get("source_span_id") == "drive-source-span"
            for row in assistant_records(db, project_id, "no-baseline")
        )


def test_drive_assignment_limit_counts_selected_sources_not_retained_history(
    client, login, database, configured, monkeypatch
):
    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "drive", monkeypatch)
    monkeypatch.setattr(
        DriveClient,
        "metadata",
        lambda self, file: {
            "id": file,
            "name": "Replacement",
            "mimeType": "text/plain",
        },
    )
    with database() as db:
        connection = db.scalar(select(IntegrationConnection))
        for number in range(100):
            db.add(
                IntegrationRecord(
                    connection_id=connection.id,
                    project_id=project_id,
                    external_id=f"old-{number}",
                    source_url="https://drive.google.com/",
                    title="Retained history",
                    selected=False,
                    status="unselected",
                )
            )
        db.commit()
    selected = client.put(base + "/drive/selection", json={"file_ids": ["replacement"]})
    assert selected.status_code == 200, selected.text
    with database() as db:
        records = list(db.scalars(select(IntegrationRecord)))
        assert len(records) == 101
        assert sum(record.selected for record in records) == 1
        for record in records:
            record.selected = record.external_id != "replacement"
        db.commit()
    assert (
        client.put(base + "/drive/selection", json={"file_ids": ["replacement"]}).status_code == 422
    )


def test_drive_remove_and_reselect_fences_inflight_download(
    client, login, database, configured, monkeypatch, tmp_path
):
    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "drive", monkeypatch)
    monkeypatch.setattr(
        DriveClient,
        "metadata",
        lambda self, file: {
            "id": file,
            "name": "Scope",
            "mimeType": "text/plain",
            "version": "1",
            "modifiedTime": "2026-11-12T00:00:00Z",
        },
    )
    monkeypatch.setattr("app.jobs.integration_jobs.get_storage", lambda: FilesystemStorage(tmp_path))
    assert client.put(base + "/drive/selection", json={"file_ids": ["file-1"]}).status_code == 200

    def changed_assignment(*args):
        assert (
            client.request(
                "DELETE", base + "/drive/selection", json={"file_id": "file-1"}
            ).status_code
            == 200
        )
        assert (
            client.put(base + "/drive/selection", json={"file_ids": ["file-1"]}).status_code == 200
        )
        return b"Stale download", ".txt", "text/plain"

    monkeypatch.setattr(DriveClient, "content", changed_assignment)
    queued = client.post(base + "/drive/sync", headers={"Idempotency-Key": "stale-drive"}).json()
    run_sync(database, queued["id"])
    with database() as db:
        assert db.get_one(Operation, queued["id"]).status == "failed"
        assert db.scalar(select(DocumentVersion.id)) is None
        assert db.scalar(select(IntegrationRecord)).selected
        assert db.scalar(select(IntegrationConnection)).last_error is None

    monkeypatch.setattr(
        DriveClient, "content", lambda *args: (b"Fresh download", ".txt", "text/plain")
    )
    fresh = client.post(base + "/drive/sync", headers={"Idempotency-Key": "fresh-drive"}).json()
    # Re-selecting an unchanged assignment must not invalidate legitimate queued work.
    assert client.put(base + "/drive/selection", json={"file_ids": ["file-1"]}).status_code == 200
    run_sync(database, fresh["id"])
    with database() as db:
        assert db.get_one(Operation, fresh["id"]).status == "succeeded"
        assert len(list(db.scalars(select(DocumentVersion)))) == 1


def test_disconnect_prevents_queued_worker_network_calls(
    client, login, database, configured, monkeypatch
):
    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "jira", monkeypatch)
    with database() as db:
        row = db.scalar(select(IntegrationConnection))
        row.remote_project_id, row.remote_site_id = "100", "site-1"
        db.commit()
    response = client.post(base + "/jira/sync", headers={"Idempotency-Key": "queued"})
    assert response.status_code == 202
    assert client.post(base + "/jira/disconnect").status_code == 204
    network = Mock(side_effect=AssertionError("No network after disconnect"))
    monkeypatch.setattr(JiraClient, "issues", network)
    run_sync(database, response.json()["id"])
    network.assert_not_called()
    with database() as db:
        assert db.get_one(Operation, response.json()["id"]).status == "failed"


def test_refresh_rotation_is_persisted_and_reused(client, login, database, configured, monkeypatch):
    project_id = project(client, login)
    connect(client, project_id, "jira", monkeypatch)
    with database() as db:
        row = db.scalar(select(IntegrationConnection))
        connection_id = row.id
        row.encrypted_tokens = integration_oauth.seal(
            {
                "access_token": "expired",
                "refresh_token": "old-refresh",
                "expires_at": 0,
            }
        )
        db.commit()
    exchange = Mock(
        return_value={
            "access_token": "replacement",
            "refresh_token": "rotated",
            "expires_at": 9999999999,
        }
    )
    monkeypatch.setattr(integration_oauth, "exchange", exchange)
    for _ in range(2):
        with database() as db:
            assert integration_oauth.access_token(db, connection_id) == "replacement"
    exchange.assert_called_once_with(
        "jira", {"grant_type": "refresh_token", "refresh_token": "old-refresh"}
    )
    with database() as db:
        assert (
            integration_oauth.unseal(
                db.get_one(IntegrationConnection, connection_id).encrypted_tokens
            )["refresh_token"]
            == "rotated"
        )


def test_revoked_refresh_erases_credentials(client, login, database, configured, monkeypatch):
    from app.domains.integrations.integration_providers import IntegrationFailure

    project_id = project(client, login)
    connect(client, project_id, "drive", monkeypatch)
    with database() as db:
        row = db.scalar(select(IntegrationConnection))
        connection_id = row.id
        row.encrypted_tokens = integration_oauth.seal(
            {"access_token": "expired", "refresh_token": "old", "expires_at": 0}
        )
        db.commit()
    monkeypatch.setattr(
        integration_oauth, "exchange", Mock(side_effect=IntegrationFailure("Revoked", revoked=True))
    )
    with database() as db, pytest.raises(IntegrationFailure):
        integration_oauth.access_token(db, connection_id)
    with database() as db:
        row = db.get_one(IntegrationConnection, connection_id)
        assert row.status == "revoked" and row.encrypted_tokens is None


def test_drive_selection_retains_documents_from_earlier_pages(
    client, login, database, configured, monkeypatch
):
    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "drive", monkeypatch)
    monkeypatch.setattr(
        DriveClient,
        "metadata",
        lambda self, file: {"id": file, "name": file, "mimeType": "text/plain"},
    )
    for file in ("first", "second", "first"):
        assert client.put(base + "/drive/selection", json={"file_ids": [file]}).status_code == 200
    with database() as db:
        rows = list(db.scalars(select(IntegrationRecord)))
        assert len(rows) == 2 and all(row.selected for row in rows)


def test_provider_metadata_rejects_identity_mismatch_and_unsafe_ids(monkeypatch):
    from app.domains.integrations.integration_providers import IntegrationFailure

    monkeypatch.setattr(DriveClient, "request", lambda *args: {"id": "different"})
    with pytest.raises(IntegrationFailure, match="identity"):
        DriveClient("synthetic").metadata("selected")
    with pytest.raises(IntegrationFailure, match="identifier"):
        DriveClient("synthetic").metadata("../another")


def test_drive_import_and_provenance_rollback_together(
    client, login, database, configured, monkeypatch, tmp_path
):
    from app.domains.integrations.integration_providers import IntegrationFailure

    project_id = project(client, login)
    base, _, _ = connect(client, project_id, "drive", monkeypatch)
    monkeypatch.setattr(
        DriveClient,
        "metadata",
        lambda self, file: {"id": file, "name": file, "mimeType": "text/plain", "version": "1"},
    )
    monkeypatch.setattr(
        DriveClient, "content", lambda *args: (b"Immutable source.", ".txt", "text/plain")
    )
    monkeypatch.setattr("app.jobs.integration_jobs.get_storage", lambda: FilesystemStorage(tmp_path))
    assert client.put(base + "/drive/selection", json={"file_ids": ["first"]}).status_code == 200
    import app.jobs.integration_jobs as jobs

    real_save = jobs.save_source

    def crash_after_source(*args, **kwargs):
        real_save(*args, **kwargs)
        raise IntegrationFailure("Synthetic interruption before provenance")

    monkeypatch.setattr(jobs, "save_source", crash_after_source)
    response = client.post(base + "/drive/sync", headers={"Idempotency-Key": "interrupted"})
    run_sync(database, response.json()["id"])
    with database() as db:
        assert list(db.scalars(select(DocumentVersion))) == []
        assert db.scalar(select(IntegrationRecord)).document_id is None
    monkeypatch.setattr(jobs, "save_source", real_save)
    response = client.post(base + "/drive/sync", headers={"Idempotency-Key": "retry"})
    run_sync(database, response.json()["id"])
    with database() as db:
        assert len(list(db.scalars(select(DocumentVersion)))) == 1
        assert db.get_one(Operation, response.json()["id"]).status == "succeeded"


def test_expired_oauth_state_never_exchanges_code(client, login, database, configured, monkeypatch):
    from datetime import timedelta

    from app.domains.integrations.integration_models import IntegrationOAuthState
    from app.models import now

    project_id = project(client, login)
    response = client.post(
        f"/api/v1/projects/{project_id}/integrations/jira/authorize",
        json={"share_selected_copies_with_project": True},
    )
    state = parse_qs(urlsplit(response.json()["url"]).query)["state"][0]
    with database() as db:
        db.scalar(select(IntegrationOAuthState)).expires_at = now() - timedelta(seconds=1)
        db.commit()
    exchange = Mock(side_effect=AssertionError("Expired state must not exchange a code"))
    monkeypatch.setattr(integration_oauth, "exchange", exchange)
    assert (
        client.get(f"/api/v1/integrations/jira/callback?state={state}&code=synthetic").status_code
        == 400
    )
    exchange.assert_not_called()


def test_provider_rate_limit_and_invalid_responses_are_bounded(monkeypatch):
    import httpx
    from app.domains.integrations.integration_providers import (
        IntegrationFailure,
        RemoteClient,
    )

    real_client = httpx.Client
    responses = iter(
        [httpx.Response(429, headers={"Retry-After": "0"}), httpx.Response(200, json={"ok": True})]
    )
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: real_client(
            transport=httpx.MockTransport(lambda request: next(responses)), **kwargs
        ),
    )
    assert RemoteClient("synthetic").request("https://www.googleapis.com/drive/v3/files") == {
        "ok": True
    }
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: real_client(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, text="not-json")),
            **kwargs,
        ),
    )
    with pytest.raises(IntegrationFailure, match="safely"):
        RemoteClient("synthetic").request("https://www.googleapis.com/drive/v3/files")


def test_provider_requests_and_downloads_use_bearer_token_without_redirects(monkeypatch):
    from contextlib import contextmanager

    import httpx
    from app.domains.integrations.integration_providers import RemoteClient

    requests = []
    redirect_options = []
    real_client = httpx.Client

    def respond(request):
        requests.append(request)
        if request.url.path.endswith("/download"):
            return httpx.Response(200, content=b"document")
        return httpx.Response(200, json={"ok": True})

    def create_client(**kwargs):
        redirect_options.append(kwargs.get("follow_redirects"))
        return real_client(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(httpx, "Client", create_client)

    @contextmanager
    def stream(method, url, **kwargs):
        timeout = kwargs.pop("timeout")
        follow_redirects = kwargs.pop("follow_redirects")
        redirect_options.append(follow_redirects)
        with real_client(
            transport=httpx.MockTransport(respond),
            timeout=timeout,
            follow_redirects=follow_redirects,
        ) as transport:
            with transport.stream(method, url, **kwargs) as response:
                yield response

    monkeypatch.setattr(httpx, "stream", stream)
    client = RemoteClient("synthetic-access-token")
    assert client.request("https://www.googleapis.com/drive/v3/files") == {"ok": True}
    assert (
        client.download("https://www.googleapis.com/drive/v3/files/download", {}, 100)
        == b"document"
    )
    assert len(requests) == 2
    assert redirect_options == [False, False]
    assert all(
        request.headers["Authorization"] == "Bearer synthetic-access-token" for request in requests
    )


@pytest.mark.parametrize("cancel", [False, True, "waiting"])
def test_review_reuses_children_and_honors_terminal_states(
    client, login, database, configured, monkeypatch, cancel
):
    from types import SimpleNamespace

    from app.domains.integrations.integration_review import run_review
    from test_grounded_analysis import authorized_baseline

    base, saved = authorized_baseline(client, login, database)
    project_id = base.rsplit("/", 1)[-1]
    integrations, _, _ = connect(client, project_id, "jira", monkeypatch)
    with database() as db:
        connection = db.scalar(select(IntegrationConnection))
        connection.remote_site_id = "site"
        connection.remote_site_url = "https://test.atlassian.net"
        connection.remote_project_id = "100"
        connection.remote_project_key = "TEST"
        artifact = DeliveryArtifact(
            project_id=project_id,
            provider="jira",
            kind="task",
            external_id="site:200",
            title="Add EUR and GBP checkout.",
        )
        db.add(artifact)
        db.flush()
        db.add(
            IntegrationRecord(
                connection_id=connection.id,
                project_id=project_id,
                external_id="site:200",
                source_url="https://test.atlassian.net/browse/TEST-1",
                title=artifact.title,
                artifact_id=artifact.id,
                binding_generation=connection.binding_generation,
                status="synced",
            )
        )
        db.commit()
    response = client.post(
        integrations + "/review",
        json={"baseline_id": saved["id"]},
        headers={"Idempotency-Key": "review"},
    )
    assert response.status_code == 202, response.text
    operation_id = response.json()["id"]
    if cancel is True:
        from app import grounded_analysis

        enqueue = grounded_analysis.enqueue

        def cancel_after_child(*args, **kwargs):
            result = enqueue(*args, **kwargs)
            with database() as db:
                db.get_one(Operation, operation_id).status = "cancelled"
                db.commit()
            return result

        monkeypatch.setattr(grounded_analysis, "enqueue", cancel_after_child)
        run_review(database, operation_id)
        with database() as db:
            assert db.get_one(Operation, operation_id).status == "cancelled"
            assert (
                list(db.scalars(select(Operation).where(Operation.kind == "evidence_discovery")))
                == []
            )
        return
    run_review(database, operation_id)
    run_review(database, operation_id)
    with database() as db:
        operation = db.get_one(Operation, operation_id)
        assert operation.status == "queued"
        children = operation.result["child_operation_ids"]
        assert len(children) == 2
        if cancel == "waiting":
            assert client.post(f"{base}/operations/{operation_id}/cancel").status_code == 200
            run_review(database, operation_id)
            db.refresh(operation)
            assert operation.status == "cancelled"
            assert operation.result["child_operation_ids"] == children
            assert all(db.get_one(Operation, child).status == "queued" for child in children)
            return
        assert (
            len(
                list(
                    db.scalars(
                        select(Operation).where(
                            Operation.kind.in_(["analysis", "evidence_discovery"])
                        )
                    )
                )
            )
            == 2
        )
        for child in children:
            db.get_one(Operation, child).status = "failed"
        db.commit()
    monkeypatch.setattr(
        "app.domains.delivery.delivery_intelligence_service.create_run",
        lambda *args, **kwargs: SimpleNamespace(id="synthetic-delivery-run"),
    )
    run_review(database, operation_id)
    with database() as db:
        operation = db.get_one(Operation, operation_id)
        assert operation.status == "failed"
        assert "Some review jobs failed" in operation.error
        assert operation.result["child_operation_ids"] == children


def test_due_jira_sync_enqueue_is_project_scoped(client, login, database):
    from datetime import timedelta

    from app.jobs.integration_jobs import enqueue_due_jira_syncs

    scoped_project = project(client, login)
    login("admin")
    unrelated_response = client.post(
        "/api/v1/projects",
        json={"name": "Unrelated integration project"},
        headers={"Idempotency-Key": "worker-scope-unrelated-project"},
    )
    assert unrelated_response.status_code == 201, unrelated_response.text
    unrelated_project = unrelated_response.json()["id"]
    with database() as db:
        assert scoped_project != unrelated_project
        for project_id in (scoped_project, unrelated_project):
            db.add(
                IntegrationConnection(
                    project_id=project_id,
                    provider="jira",
                    actor_id="admin",
                    status="connected",
                    remote_project_id="synthetic-remote-project",
                    auto_sync_enabled=True,
                    next_auto_sync_at=now() - timedelta(seconds=1),
                )
            )
        db.commit()

    assert enqueue_due_jira_syncs(database, project_id=scoped_project) == 1

    with database() as db:
        operations = list(
            db.scalars(select(Operation).where(Operation.kind == "integration_sync"))
        )
        assert len(operations) == 1
        assert operations[0].project_id == scoped_project
        unrelated_connection = db.scalar(
            select(IntegrationConnection).where(
                IntegrationConnection.project_id == unrelated_project
            )
        )
        assert unrelated_connection is not None
        from app.security import aware

        assert aware(unrelated_connection.next_auto_sync_at) <= now()
