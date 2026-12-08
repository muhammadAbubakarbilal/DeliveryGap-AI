import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.db.session import get_db
from app.domains.sources.source_storage import get_storage
from app.jobs.source_jobs import run_parse
from app.main import app
from app.models import AuditEvent, LoginSession, Project, now
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.exc import OperationalError


class DeletionMemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, content: bytes) -> None:
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        return self.objects[key]


def create_project(client, name="ShopFlow"):
    response = client.post(
        "/api/v1/projects",
        json={"name": name, "description": "Checkout"},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_session_cookie_logout_and_revocation(client, login, database):
    assert client.get("/api/v1/auth/me").status_code == 401
    response = login()
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    token = client.cookies.get("deliverygap_session")
    with database() as db:
        row = db.scalar(select(LoginSession))
        assert row.token_hash != token
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set("deliverygap_session", token)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_csrf_origin_and_validation_do_not_echo_secrets(client, login):
    login()
    assert (
        client.post(
            "/api/v1/projects", json={"name": "x"}, headers={"origin": "https://evil.example"}
        ).status_code
        == 403
    )
    client.headers.pop("x-csrf-token")
    assert client.post("/api/v1/projects", json={"name": "x"}).status_code == 403
    response = client.post("/api/v1/auth/login", json={"email": "bad", "password": "secret!"})
    assert response.status_code == 422
    assert "secret!" not in response.text
    assert response.json()["error"]["request_id"] == response.headers["x-request-id"]
    assert response.headers["cache-control"] == "no-store"


def test_project_isolation_roles_and_membership_removal(client, login):
    login()
    project = create_project(client)
    path = f"/api/v1/projects/{project['id']}"
    for name in ["member", "reviewer"]:
        assert (
            client.post(
                path + "/members", json={"email": f"{name}@example.com", "role": name}
            ).status_code
            == 201
        )
    for role in ["member", "reviewer"]:
        login(role)
        project_page = client.get("/api/v1/projects").json()
        assert project_page["total"] == 1
        assert project_page["items"][0]["role"] == role
        assert project_page["items"][0]["member_count"] == 3
        assert client.get(path).status_code == 200
        assert client.patch(path, json={"name": "hack", "revision": 1}).status_code == 403
        assert (
            client.post(
                "/api/v1/projects", json={"name": "hack"}, headers={"Idempotency-Key": str(uuid4())}
            ).status_code
            == 403
        )
        assert client.delete(path + "/members/admin").status_code == 403
    login("outsider")
    assert client.get(path).status_code == 404
    assert client.get(path + "/members").status_code == 404
    assert client.get("/api/v1/projects").json()["total"] == 0
    login()
    assert client.delete(path + "/members/member").status_code == 204
    login("member")
    assert client.get(path).status_code == 404


def test_last_lead_and_stale_project_update(client, login):
    login()
    project = create_project(client)
    path = f"/api/v1/projects/{project['id']}"
    assert client.delete(path + "/members/admin").status_code == 409
    assert client.patch(path + "/members/admin", json={"role": "member"}).status_code == 409
    update = {"name": "Revised", "description": "Updated", "revision": 1}
    assert client.patch(path, json=update).status_code == 200
    assert client.patch(path, json=update).status_code == 409
    assert client.get(path).json()["name"] == "Revised"


def test_project_lifecycle_views_and_read_only_completion(client, login):
    login()
    project = create_project(client)
    path = f"/api/v1/projects/{project['id']}"
    completed = client.patch(
        path,
        json={
            "name": project["name"],
            "description": project["description"],
            "status": "completed",
            "revision": project["revision"],
        },
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    renamed = client.patch(
        path,
        json={
            "name": "Renamed after delivery",
            "description": project["description"],
            "revision": completed.json()["revision"],
        },
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["status"] == "completed"
    assert client.get("/api/v1/projects?status=active").json()["total"] == 0
    assert client.get("/api/v1/projects?status=completed").json()["total"] == 1
    assert (
        client.post(
            f"{path}/tasks",
            json={"title": "Not allowed after delivery"},
            headers={"Idempotency-Key": "completed-project-write"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{path}/scenarios",
            json={"scenario_type": "add_capacity", "days": 1},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{path}/github",
            json={
                "owner": "synthetic",
                "repository": "lifecycle",
                "access_token": "not-a-real-token",
            },
        ).status_code
        == 403
    )

    restored = client.patch(
        path,
        json={
            "name": project["name"],
            "description": project["description"],
            "status": "active",
            "revision": renamed.json()["revision"],
        },
    )
    assert restored.status_code == 200, restored.text
    archived = client.patch(
        path,
        json={
            "name": project["name"],
            "description": project["description"],
            "status": "archived",
            "revision": restored.json()["revision"],
        },
    )
    assert archived.status_code == 200, archived.text
    assert client.get("/api/v1/projects?status=archived").json()["total"] == 1
    assert client.get(path).json()["status"] == "archived"
    assert (
        client.post(
            path + "/members",
            json={"email": "member@example.com", "role": "member"},
        ).status_code
        == 403
    )
    assert client.patch(path + "/members/admin", json={"role": "member"}).status_code == 403
    assert client.delete(path + "/members/admin").status_code == 403


def test_soft_project_deletion_is_confirmed_authorized_and_isolated(client, login, database):
    login()
    storage = DeletionMemoryStorage()
    app.dependency_overrides[get_storage] = lambda: storage
    project_a = create_project(client, "Disposable A")
    project_b = create_project(client, "Disposable B")
    path_a = f"/api/v1/projects/{project_a['id']}"
    path_b = f"/api/v1/projects/{project_b['id']}"
    source_a = client.post(
        path_a + "/documents/manual",
        json={"title": "A source", "kind": "scope", "text": "Project A requires alpha only."},
        headers={"Idempotency-Key": "delete-test-source-a"},
    )
    source_b = client.post(
        path_b + "/documents/manual",
        json={"title": "B source", "kind": "scope", "text": "Project B requires beta only."},
        headers={"Idempotency-Key": "delete-test-source-b"},
    )
    assert source_a.status_code == 201
    assert source_b.status_code == 201
    sources_a = client.get(path_a + "/documents").json()["items"]
    sources_b = client.get(path_b + "/documents").json()["items"]
    assert [row["title"] for row in sources_a] == ["A source"]
    assert [row["title"] for row in sources_b] == ["B source"]
    for source in (source_a.json(), source_b.json()):
        run_parse(database, storage, source["job_id"])
    span_a = client.get(path_a + f"/versions/{source_a.json()['version_id']}/spans").json()[
        "items"
    ][0]
    span_b = client.get(path_b + f"/versions/{source_b.json()['version_id']}/spans").json()[
        "items"
    ][0]
    draft_a = client.post(
        path_a + "/requirements",
        json={
            "title": "A requirement",
            "content": span_a["text"],
            "source_version_id": source_a.json()["version_id"],
            "source_span_id": span_a["id"],
            "source_quote": span_a["text"],
        },
        headers={"Idempotency-Key": "delete-test-requirement-a"},
    )
    draft_b = client.post(
        path_b + "/requirements",
        json={
            "title": "B requirement",
            "content": span_b["text"],
            "source_version_id": source_b.json()["version_id"],
            "source_span_id": span_b["id"],
            "source_quote": span_b["text"],
        },
        headers={"Idempotency-Key": "delete-test-requirement-b"},
    )
    assert draft_a.status_code == 201
    assert draft_b.status_code == 201
    assert [
        row["versions"][0]["title"] for row in client.get(path_a + "/requirements").json()["items"]
    ] == ["A requirement"]
    assert [
        row["versions"][0]["title"] for row in client.get(path_b + "/requirements").json()["items"]
    ] == ["B requirement"]
    assert (
        client.post(
            path_a + "/members",
            json={"email": "member@example.com", "role": "member"},
        ).status_code
        == 201
    )

    login("member")
    assert (
        client.request(
            "DELETE",
            path_a,
            json={"confirmation_name": "Disposable A", "revision": project_a["revision"]},
        ).status_code
        == 403
    )

    login()
    assert (
        client.request(
            "DELETE",
            path_a,
            json={"confirmation_name": "Wrong name", "revision": project_a["revision"]},
        ).status_code
        == 422
    )
    assert (
        client.request(
            "DELETE",
            path_a,
            json={"confirmation_name": "Disposable A", "revision": project_a["revision"] + 1},
        ).status_code
        == 409
    )
    assert client.get(path_a).status_code == 200
    assert client.get(path_b).status_code == 200

    assert (
        client.request(
            "DELETE",
            path_a,
            json={"confirmation_name": "Disposable A", "revision": project_a["revision"]},
        ).status_code
        == 204
    )
    assert client.get(path_a).status_code == 404
    assert client.get(path_b).status_code == 200
    assert [row["title"] for row in client.get(path_b + "/documents").json()["items"]] == [
        "B source"
    ]
    assert [
        row["versions"][0]["title"] for row in client.get(path_b + "/requirements").json()["items"]
    ] == ["B requirement"]
    page = client.get("/api/v1/projects")
    assert page.status_code == 200
    assert all(item["id"] != project_a["id"] for item in page.json()["items"])
    assert any(item["id"] == project_b["id"] for item in page.json()["items"])

    replay = client.request(
        "DELETE",
        path_a,
        json={"confirmation_name": "Disposable A", "revision": project_a["revision"]},
    )
    assert replay.status_code == 404

    restored = client.post(path_a + "/restore")
    assert restored.status_code == 200
    assert restored.json()["id"] == project_a["id"]
    assert restored.json()["status"] == "active"
    assert client.get(path_b).status_code == 200


def test_unassigned_owner_cannot_restore_deleted_project_without_access(client, login, database):
    with database() as db:
        db.add(
            Project(
                id="unassigned-owner-project",
                name="Unassigned owner project",
                owner_id="lead",
                status="archived",
                deleted_at=now(),
            )
        )
        db.commit()

    login("lead")
    denied = client.post("/api/v1/projects/unassigned-owner-project/restore")
    assert denied.status_code == 404
    with database() as db:
        project = db.get(Project, "unassigned-owner-project")
        assert project is not None
        assert project.deleted_at is not None

    login("admin")
    restored = client.post("/api/v1/projects/unassigned-owner-project/restore")
    assert restored.status_code == 200, restored.text
    assert restored.json()["status"] == "active"


def test_external_ai_consent_is_lead_controlled_audited_and_revocable(client, login, database):
    login()
    project = create_project(client)
    path = f"/api/v1/projects/{project['id']}"
    assert project["external_ai_consent"] is False
    assert (
        client.post(
            path + "/members", json={"email": "lead@example.com", "role": "lead"}
        ).status_code
        == 201
    )
    assert (
        client.post(
            path + "/members", json={"email": "member@example.com", "role": "member"}
        ).status_code
        == 201
    )

    login("member")
    assert client.patch(path + "/ai-consent", json={"enabled": True}).status_code == 403
    login("lead")
    enabled = client.patch(path + "/ai-consent", json={"enabled": True})
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["external_ai_consent"] is True
    login()
    disabled = client.patch(path + "/ai-consent", json={"enabled": False})
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["external_ai_consent"] is False
    with database() as db:
        events = list(
            db.scalars(
                select(AuditEvent).where(
                    AuditEvent.project_id == project["id"],
                    AuditEvent.event_type == "project.external_ai_consent.changed",
                )
            )
        )
        assert sorted(event.details["enabled"] for event in events) == [False, True]


def test_admin_user_creation_disabled_sessions_and_duplicates(client, login):
    login()
    body = {
        "email": "NEW@EXAMPLE.COM",
        "display_name": "New user",
        "password": "a-long-new-password",
    }
    response = client.post("/api/v1/admin/users", json=body)
    assert response.status_code == 201
    assert response.json()["email"] == "new@example.com"
    assert "password" not in response.text
    assert client.post("/api/v1/admin/users", json=body).status_code == 409
    login("member")
    token = client.cookies.get("deliverygap_session")
    assert client.get("/api/v1/admin/users").status_code == 403
    login()
    assert client.patch("/api/v1/admin/users/member", json={"is_active": False}).status_code == 200
    client.cookies.clear()
    client.cookies.set("deliverygap_session", token)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_lead_management_and_admin_bypass_is_audited(client, login, database):
    login()
    project = create_project(client)
    path = f"/api/v1/projects/{project['id']}"
    assert (
        client.post(
            path + "/members", json={"email": "lead@example.com", "role": "lead"}
        ).status_code
        == 201
    )
    login("lead")
    assert client.delete(path + "/members/admin").status_code == 204
    assert (
        client.post(
            path + "/members", json={"email": "reviewer@example.com", "role": "reviewer"}
        ).status_code
        == 201
    )
    login()
    assert client.get(path).status_code == 200
    assert client.patch("/api/v1/admin/users/lead", json={"is_active": False}).status_code == 409
    with database() as db:
        assert db.scalar(select(AuditEvent).where(AuditEvent.event_type == "admin.project_access"))


def test_expired_sessions_and_login_throttle(client, login, database):
    login()
    with database() as db:
        session = db.scalar(select(LoginSession))
        session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401
    for _ in range(10):
        assert (
            client.post(
                "/api/v1/auth/login", json={"email": "unknown@example.com", "password": "bad"}
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": "unknown@example.com", "password": "bad"}
        ).status_code
        == 429
    )


def test_search_pagination_and_health(client, login):
    login()
    create_project(client, "ShopFlow")
    create_project(client, "Internal Tool")
    result = client.get("/api/v1/projects?q=shop&page_size=1").json()
    assert result["total"] == 1 and result["items"][0]["name"] == "ShopFlow"
    assert result["items"][0]["role"] == "lead"
    assert result["items"][0]["member_count"] == 1
    empty_page = client.get("/api/v1/projects?q=shop&page=2&page_size=1").json()
    assert empty_page["total"] == 1 and empty_page["items"] == []
    assert client.get("/api/v1/projects?page_size=1000").status_code == 422
    assert client.get("/api/v1/health/live").status_code == 200
    assert client.get("/api/v1/health/ready").status_code == 200


def test_database_unavailable_logs_safe_connection_diagnostics(client, caplog):
    caplog.set_level(logging.ERROR, logger="deliverygap")

    def failed_database():
        raise OperationalError(
            "SELECT 1",
            {},
            RuntimeError("password authentication failed for user confidential-role"),
        )

    previous_override = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = failed_database
    try:
        response = client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides[get_db] = previous_override

    assert response.status_code == 503
    assert "database_operation_failed" in caplog.text
    assert "category=authentication_failed" in caplog.text
    assert "password authentication failed" not in caplog.text
    assert "confidential-role" not in caplog.text


def test_request_logs_include_request_id_path_and_status(client, caplog):
    caplog.set_level(logging.INFO, logger="deliverygap")

    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert f"request_id={response.headers['x-request-id']}" in caplog.text
    assert "method=GET path=/api/v1/health/live status=200" in caplog.text


def test_unhandled_errors_log_stack_without_exception_message(client, caplog):
    caplog.set_level(logging.ERROR, logger="deliverygap")

    def fail() -> None:
        raise RuntimeError("private diagnostic detail")

    route = APIRoute("/test-internal-error", fail, methods=["GET"])
    app.router.routes.append(route)
    try:
        response = client.get("/test-internal-error")
    finally:
        app.router.routes.remove(route)

    assert response.status_code == 500
    assert "request_failed" in caplog.text
    assert "error_type=RuntimeError" in caplog.text
    assert "test_foundation.py" in caplog.text
    assert "private diagnostic detail" not in caplog.text
