import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.models import LoginSession, User
from app.security import verify_password
from sqlalchemy import select

ACCOUNT = {
    "email": "new@example.com",
    "display_name": "New Member",
    "password": "a-long-test-password",
}


def test_login_rejections_log_reason_without_credentials(client, caplog):
    caplog.set_level(logging.WARNING, logger="deliverygap.auth")
    unknown_email = "unlisted@example.com"
    unknown_password = "not-a-real-password"
    response = client.post(
        "/api/v1/auth/login",
        json={"email": unknown_email, "password": unknown_password},
    )
    assert response.status_code == 401
    assert "auth_login_rejected" in caplog.text
    assert "reason=account_not_found" in caplog.text
    assert unknown_email not in caplog.text
    assert unknown_password not in caplog.text

    invalid_password = "incorrect-deliverygap-password"
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": invalid_password},
    )
    assert response.status_code == 401
    assert "reason=invalid_password" in caplog.text
    assert invalid_password not in caplog.text

    assert client.post("/api/v1/auth/signup", json=ACCOUNT).status_code == 202
    response = client.post(
        "/api/v1/auth/login",
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]},
    )
    assert response.status_code == 401
    assert "reason=account_inactive" in caplog.text
    assert ACCOUNT["email"] not in caplog.text
    assert ACCOUNT["password"] not in caplog.text


def test_successful_signins_do_not_lock_out_the_account(client, login):
    for _ in range(11):
        login("admin")


def test_signup_requires_admin_approval_and_cannot_elevate(client, login, database):
    assert client.post("/api/v1/auth/signup", json={**ACCOUNT, "is_admin": True}).status_code == 422
    response = client.post("/api/v1/auth/signup", json=ACCOUNT)
    assert response.status_code == 202
    assert "set-cookie" not in response.headers
    with database() as db:
        user = db.scalar(select(User).where(User.email == ACCOUNT["email"]))
        assert not user.is_active and not user.is_admin
        assert verify_password(user.password_hash, ACCOUNT["password"])
        user_id = user.id
    credentials = {key: ACCOUNT[key] for key in ("email", "password")}
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 401
    login("member")
    assert (
        client.patch(f"/api/v1/admin/users/{user_id}", json={"is_active": True}).status_code == 403
    )
    login("admin")
    assert (
        client.patch(f"/api/v1/admin/users/{user_id}", json={"is_active": True}).status_code == 200
    )
    response = client.post("/api/v1/auth/login", json=credentials)
    assert response.status_code == 200
    assert not response.json()["user"]["is_admin"]
    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.get("/api/v1/projects").json()["items"] == []


def test_signup_duplicate_does_not_change_existing_credentials(client, database):
    body = {**ACCOUNT, "email": "admin@example.com"}
    assert client.post("/api/v1/auth/signup", json=body).status_code == 202
    with database() as db:
        user = db.get(User, "admin")
        assert user.is_active and user.is_admin
        assert verify_password(user.password_hash, "test-password-long")
    for _ in range(4):
        assert client.post("/api/v1/auth/signup", json=body).status_code == 202
    assert client.post("/api/v1/auth/signup", json=body).status_code == 429


def test_signup_validation_and_origin(client):
    assert (
        client.post("/api/v1/auth/signup", json={**ACCOUNT, "password": "short"}).status_code == 422
    )
    assert (
        client.post("/api/v1/auth/signup", json={**ACCOUNT, "display_name": "   "}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/signup", json=ACCOUNT, headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )


def test_admin_password_reset_revokes_sessions_and_preserves_roles(client, login, database):
    login("member")
    with database() as db:
        member_session = db.scalar(select(LoginSession).where(LoginSession.user_id == "member")).id
    url = "/api/v1/admin/users/member/password"
    body = {"password": "new-password-for-member"}
    assert client.post(url, json=body).status_code == 403
    login("admin")
    assert client.post(url, json={"password": "short"}).status_code == 422
    assert client.post(url, json=body, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.post("/api/v1/admin/users/missing/password", json=body).status_code == 404
    assert client.post(url, json=body).status_code == 204
    with database() as db:
        assert db.get(LoginSession, member_session).revoked_at is not None
        assert not db.get(User, "member").is_admin
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "member@example.com", "password": "test-password-long"},
        ).status_code
        == 401
    )
    assert (
        client.post("/api/v1/auth/login", json={"email": "member@example.com", **body}).status_code
        == 200
    )


def test_legacy_identity_uses_password_and_neon_endpoint_is_removed(client, login, database):
    with database() as db:
        db.get(User, "admin").neon_subject = "legacy-subject"
        db.commit()
    assert login("admin").json()["auth_provider"] == "local"
    assert client.get("/api/v1/auth/me").json()["auth_provider"] == "local"
    assert (
        client.post("/api/v1/auth/neon", headers={"Authorization": "Bearer obsolete"}).status_code
        == 404
    )


def test_forgot_password_is_generic_and_reset_token_is_one_time(
    client, login, database, monkeypatch
):
    from app import account_service, routes
    from app.models import PasswordResetToken

    delivered: list[tuple[str, str]] = []
    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: SimpleNamespace(
            password_reset_email_configured=True,
            session_hours=24,
            cookie_secure=False,
        ),
    )
    monkeypatch.setattr(
        account_service,
        "send_password_reset_email",
        lambda email, token: delivered.append((email, token)),
    )
    login("admin")
    request_path = "/api/v1/auth/password-reset/request"
    existing = client.post(request_path, json={"email": "admin@example.com"})
    unknown = client.post(request_path, json={"email": "unknown@example.com"})
    assert existing.status_code == unknown.status_code == 202
    assert existing.json() == unknown.json()
    assert len(delivered) == 1
    email, token = delivered[0]
    assert email == "admin@example.com"

    with database() as db:
        session = db.scalar(select(LoginSession).where(LoginSession.user_id == "admin"))
        stored_token = db.get(PasswordResetToken, account_service.token_hash(token))
        assert stored_token is not None
        assert token not in stored_token.token_hash
        session_id = session.id

    new_password = "private-reset-password"
    reset_path = "/api/v1/auth/password-reset/confirm"
    response = client.post(
        reset_path,
        json={"token": token, "password": new_password},
    )
    assert response.status_code == 204
    replay = client.post(reset_path, json={"token": token, "password": new_password})
    assert replay.status_code == 400
    assert client.get("/api/v1/auth/me").status_code == 401
    with database() as db:
        assert db.get(LoginSession, session_id).revoked_at is not None
        assert db.get(PasswordResetToken, account_service.token_hash(token)).consumed_at is not None
        assert db.get(User, "admin").is_admin
        assert verify_password(db.get(User, "admin").password_hash, new_password)


def test_password_reset_rejects_expired_or_invalid_token(client, database, monkeypatch):
    from app import routes
    from app.models import PasswordResetToken
    from app.security import token_hash

    expired_token = "expired-reset-token-123456789012345"
    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: SimpleNamespace(password_reset_email_configured=True),
    )
    with database() as db:
        db.add(
            PasswordResetToken(
                token_hash=token_hash(expired_token),
                user_id="admin",
                created_at=datetime.now(UTC) - timedelta(hours=1),
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
            )
        )
        db.commit()
    path = "/api/v1/auth/password-reset/confirm"
    invalid = client.post(path, json={"token": "x" * 40, "password": "a-new-password-long"})
    expired = client.post(
        path,
        json={"token": expired_token, "password": "a-new-password-long"},
    )
    assert invalid.status_code == expired.status_code == 400


def test_password_reset_request_requires_email_configuration(client, monkeypatch):
    from app import routes

    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: SimpleNamespace(password_reset_email_configured=False),
    )
    response = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "admin@example.com"},
    )
    assert response.status_code == 503
    assert "not configured" in response.json()["error"]["message"]
