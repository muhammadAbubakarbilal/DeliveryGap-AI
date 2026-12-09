"""Confidential-client OAuth grants, encrypted tokens and single-use session-bound state."""

import base64
import hashlib
import json
import logging
import secrets
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.commands import lock_write
from app.config import get_settings
from app.domains.integrations.integration_models import IntegrationConnection, IntegrationOAuthState
from app.domains.integrations.integration_providers import IntegrationFailure
from app.models import new_id, now
from app.security import Principal, audit, aware, require_admin

SCOPES = {
    "jira": "read:jira-work offline_access",
    "drive": "https://www.googleapis.com/auth/drive.readonly",
}
TOKEN_URLS = {
    "jira": "https://auth.atlassian.com/oauth/token",
    "drive": "https://oauth2.googleapis.com/token",
}
LOGGER = logging.getLogger("app.integration_oauth")


def cipher() -> Fernet:
    try:
        return Fernet(get_settings().integration_encryption_key.encode())
    except (ValueError, TypeError):
        raise HTTPException(503, "Integration encryption is not configured") from None


def credentials(provider: str) -> tuple[str, str]:
    settings = get_settings()
    if provider == "jira":
        pair = settings.jira_oauth_client_id, settings.jira_oauth_client_secret
    elif provider == "drive":
        pair = settings.google_oauth_client_id, settings.google_oauth_client_secret
    else:
        raise HTTPException(404, "Integration not found")
    if not all(pair):
        raise HTTPException(503, "The operator must configure this integration's OAuth application")
    return pair


def callback_uri(provider: str) -> str:
    return get_settings().app_origin + f"/api/v1/integrations/{provider}/callback"


def seal(value: dict[str, Any]) -> str:
    return cipher().encrypt(json.dumps(value).encode()).decode()


def unseal(value: str | None) -> dict[str, Any]:
    try:
        if not value:
            raise InvalidToken
        result = json.loads(cipher().decrypt(value.encode()))
        if not isinstance(result, dict):
            raise InvalidToken
        return result
    except (InvalidToken, ValueError):
        raise IntegrationFailure(
            "Stored authorization is unavailable; reconnect", revoked=True
        ) from None


def start(db: Session, auth: Principal, project_id: str, provider: str) -> str:
    lock_write(db, auth, project_id, lead=True)
    require_admin(auth)
    client_id, _ = credentials(provider)
    cipher()
    row = db.scalar(
        select(IntegrationConnection)
        .where(
            IntegrationConnection.project_id == project_id,
            IntegrationConnection.provider == provider,
        )
        .with_for_update()
    )
    if row is None:
        row = IntegrationConnection(project_id=project_id, provider=provider, actor_id=auth.user.id)
        db.add(row)
        db.flush()
    if row.status == "connected":
        raise HTTPException(409, "Disconnect the existing account before connecting another")
    row.generation, row.actor_id = new_id(), auth.user.id
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    db.add(
        IntegrationOAuthState(
            state_hash=hashlib.sha256(state.encode()).hexdigest(),
            connection_id=row.id,
            session_id=auth.session.id,
            generation=row.generation,
            encrypted_verifier=seal({"verifier": verifier}),
            expires_at=now() + timedelta(minutes=10),
        )
    )
    params = {
        "client_id": client_id,
        "redirect_uri": callback_uri(provider),
        "response_type": "code",
        "scope": SCOPES[provider],
        "state": state,
    }
    if provider == "jira":
        params.update(audience="api.atlassian.com", prompt="consent")
        url = "https://auth.atlassian.com/authorize"
    else:
        params.update(
            access_type="offline",
            prompt="consent",
            code_challenge_method="S256",
            code_challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode(),
        )
        url = "https://accounts.google.com/o/oauth2/v2/auth"
    audit(db, auth.user, "integration.authorization_started", row.id, project_id, provider=provider)
    db.commit()
    return url + "?" + urlencode(params)


def exchange(
    provider: str, body: dict[str, str], request_id: str | None = None
) -> dict[str, Any]:
    client_id, secret = credentials(provider)
    body = {**body, "client_id": client_id, "client_secret": secret}
    try:
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            response = (
                client.post(TOKEN_URLS[provider], json=body)
                if provider == "jira"
                else client.post(TOKEN_URLS[provider], data=body)
            )
        if response.status_code != 200:
            raise IntegrationFailure(
                "OAuth authorization failed; reconnect",
                revoked=response.status_code in (400, 401, 403),
            )
        result = response.json()
        if not isinstance(result, dict) or not isinstance(result.get("access_token"), str):
            raise IntegrationFailure("OAuth provider returned invalid credentials")
        if "scope" in result and not set(SCOPES[provider].split()) - {"offline_access"} <= set(
            str(result["scope"]).split()
        ):
            raise IntegrationFailure("Required read permissions were not granted", revoked=True)
        result["expires_at"] = (
            now() + timedelta(seconds=max(0, min(int(result.get("expires_in", 3600)), 86400)))
        ).timestamp()
        return result
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        LOGGER.warning(
            "oauth_token_exchange_failed provider=%s request_id=%s failure_type=%s",
            provider,
            request_id or "unknown",
            type(exc).__name__,
        )
        raise IntegrationFailure(
            "OAuth provider is unavailable or returned invalid credentials"
        ) from None


def finish(
    db: Session,
    auth: Principal,
    provider: str,
    state: str,
    code: str | None,
    request_id: str | None = None,
) -> str:
    digest = hashlib.sha256(state.encode()).hexdigest()
    pending = db.get(IntegrationOAuthState, digest)
    if (
        pending is None
        or pending.session_id != auth.session.id
        or pending.consumed_at
        or aware(pending.expires_at) <= now()
    ):
        raise HTTPException(400, "Authorization expired or does not belong to this session")
    row = db.get_one(IntegrationConnection, pending.connection_id)
    if (
        row.provider != provider
        or row.actor_id != auth.user.id
        or row.generation != pending.generation
    ):
        raise HTTPException(400, "Authorization no longer matches this connection")
    lock_write(db, auth, row.project_id, lead=True)
    require_admin(auth)
    consumed = db.scalar(
        update(IntegrationOAuthState)
        .where(
            IntegrationOAuthState.state_hash == digest, IntegrationOAuthState.consumed_at.is_(None)
        )
        .values(consumed_at=now())
        .returning(IntegrationOAuthState.state_hash)
    )
    if consumed is None:
        raise HTTPException(400, "Authorization was already used")
    generation, project_id = row.generation, row.project_id
    verifier = str(unseal(pending.encrypted_verifier)["verifier"])
    db.commit()
    if not code:
        raise HTTPException(400, "External authorization was declined")
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": callback_uri(provider),
    }
    if provider == "drive":
        body["code_verifier"] = verifier
    tokens = exchange(provider, body, request_id=request_id)
    if not tokens.get("refresh_token"):
        raise IntegrationFailure(
            "Offline access was not granted; revoke the previous grant and reconnect"
        )
    lock_write(db, auth, project_id, lead=True)
    require_admin(auth)
    connected = db.scalar(
        select(IntegrationConnection)
        .where(IntegrationConnection.id == row.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if connected is None or connected.generation != generation:
        raise HTTPException(409, "Connection changed during authorization")
    connected.encrypted_tokens, connected.status, connected.last_error = (
        seal(tokens),
        "connected",
        None,
    )
    audit(db, auth.user, "integration.connected", connected.id, project_id, provider=provider)
    db.commit()
    return project_id


def access_token(db: Session, connection_id: str) -> str:
    # Serialize rotating refresh-token exchanges so concurrent jobs cannot lose the replacement.
    row = db.scalar(
        select(IntegrationConnection)
        .where(IntegrationConnection.id == connection_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None or row.status != "connected":
        raise IntegrationFailure("Integration is disconnected", revoked=True)
    tokens = unseal(row.encrypted_tokens)
    if float(tokens.get("expires_at", 0)) <= now().timestamp() + 60:
        try:
            fresh = exchange(
                row.provider,
                {"grant_type": "refresh_token", "refresh_token": str(tokens["refresh_token"])},
            )
        except IntegrationFailure as exc:
            if exc.revoked:
                row.status, row.encrypted_tokens = "revoked", None
                row.generation = new_id()
                db.commit()
            raise
        tokens = {**tokens, **fresh}
        row.encrypted_tokens = seal(tokens)
    token = str(tokens["access_token"])
    db.commit()
    return token
