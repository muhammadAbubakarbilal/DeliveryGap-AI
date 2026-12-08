"""Explicit project mappings; credentials never enter operation payloads or API output."""

from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.commands import lock_write, remember, replay
from app.domains.integrations.integration_models import IntegrationConnection, IntegrationRecord
from app.domains.integrations.integration_oauth import access_token, unseal
from app.domains.integrations.integration_providers import (
    DriveClient,
    IntegrationFailure,
    JiraClient,
    identifier,
)
from app.domains.integrations.integration_schemas import (
    DriveSelection,
    DriveSelectionRemoval,
    JiraAutoSyncInput,
    JiraMapping,
    SyncInput,
)
from app.models import Member, User, new_id, now
from app.operation_models import Operation
from app.operation_schemas import OperationOut
from app.security import Principal, audit, project_access, require_admin


def lock_admin_write(db: Session, auth: Principal, project_id: str) -> None:
    lock_write(db, auth, project_id, lead=True)
    require_admin(auth)


def connection(
    db: Session, auth: Principal, project_id: str, provider: str, *, owner: bool = False
) -> IntegrationConnection:
    if owner:
        lock_admin_write(db, auth, project_id)
    else:
        project_access(db, auth, project_id)
    row = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.project_id == project_id,
            IntegrationConnection.provider == provider,
        )
    )
    if row is None:
        raise HTTPException(404, "Integration has not been connected")
    if owner and provider != "jira" and row.actor_id != auth.user.id:
        raise HTTPException(
            403,
            "Only the authorizing user can browse or change this Drive account; "
            "disconnect to replace it",
        )
    return row


def browse(
    db: Session,
    auth: Principal,
    project_id: str,
    provider: str,
    site: str | None,
    page: str | None,
    folder: str | None,
) -> dict[str, Any]:
    row = connection(db, auth, project_id, provider, owner=True)
    token = access_token(db, row.id)
    if provider == "drive":
        return DriveClient(token).files(page, folder)
    client = JiraClient(token)
    sites = client.sites()
    if site is None:
        return {"sites": sites}
    if not any(item.get("id") == site for item in sites):
        raise HTTPException(403, "Jira site is not authorized")
    try:
        offset = int(page or "0")
    except ValueError:
        raise HTTPException(422, "Invalid project page") from None
    if not 0 <= offset <= 100000:
        raise HTTPException(422, "Invalid project page")
    return client.projects(site, offset)


def map_jira(
    db: Session, auth: Principal, project_id: str, body: JiraMapping
) -> IntegrationConnection:
    row = connection(db, auth, project_id, "jira", owner=True)
    generation = row.generation
    binding_generation = row.binding_generation
    client = JiraClient(access_token(db, row.id))
    site = next((item for item in client.sites() if item.get("id") == body.site_id), None)
    if site is None:
        raise HTTPException(403, "Jira site is not authorized")
    url = str(site.get("url", ""))
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".atlassian.net")
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise IntegrationFailure("Jira returned an unsupported site URL")
    remote = client.request(client.root(body.site_id) + "/project/" + identifier(body.project_id))
    if (
        str(remote.get("id")) != body.project_id
        or not isinstance(remote.get("key"), str)
        or not remote["key"]
    ):
        raise IntegrationFailure("Jira project identity did not match")
    lock_admin_write(db, auth, project_id)
    db.refresh(row)
    if (
        row.generation != generation
        or row.binding_generation != binding_generation
        or row.status != "connected"
    ):
        raise HTTPException(409, "Integration changed; retry mapping")
    changed = row.remote_project_id != body.project_id or row.remote_site_id != body.site_id
    if changed:
        row.binding_generation = new_id()
        row.jira_updated_cursor = row.jira_full_sync_at = None
        row.last_sync_at = None
        for record in db.scalars(
            select(IntegrationRecord).where(IntegrationRecord.connection_id == row.id)
        ):
            record.status = "unavailable"
    row.next_auto_sync_at = (
        now() + timedelta(minutes=row.sync_interval_minutes) if row.auto_sync_enabled else None
    )
    row.remote_site_id, row.remote_site_url = body.site_id, f"https://{parsed.hostname}"
    row.remote_project_id, row.remote_project_key, row.remote_project_name = (
        body.project_id,
        remote["key"][:100],
        str(remote.get("name", "Jira project"))[:200],
    )
    row.last_error = None
    audit(
        db,
        auth.user,
        "integration.project_mapped" if not changed else "integration.project_reassigned",
        row.id,
        project_id,
        remote_project_id=body.project_id,
        remote_project_key=remote["key"][:100],
        binding_generation=row.binding_generation,
    )
    db.commit()
    return row


def configure_jira_auto_sync(
    db: Session, auth: Principal, project_id: str, body: JiraAutoSyncInput
) -> IntegrationConnection:
    row = connection(db, auth, project_id, "jira", owner=True)
    if row.status != "connected" or not row.remote_project_id:
        raise HTTPException(409, "Connect Jira and map a project before configuring automatic sync")
    row.auto_sync_enabled = body.enabled
    row.sync_interval_minutes = body.interval_minutes
    row.next_auto_sync_at = (
        now() + timedelta(minutes=body.interval_minutes) if body.enabled else None
    )
    audit(
        db,
        auth.user,
        "integration.auto_sync_configured",
        row.id,
        project_id,
        enabled=body.enabled,
        interval_minutes=body.interval_minutes,
    )
    db.commit()
    return row


def select_drive(
    db: Session, auth: Principal, project_id: str, body: DriveSelection
) -> list[IntegrationRecord]:
    row = connection(db, auth, project_id, "drive", owner=True)
    generation = row.generation
    client = DriveClient(access_token(db, row.id))
    metadata = [client.metadata(file) for file in dict.fromkeys(body.file_ids)]
    supported = {
        "application/vnd.google-apps.document",
        "application/pdf",
        "text/plain",
        "text/markdown",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    if any(item.get("mimeType") not in supported for item in metadata):
        raise HTTPException(422, "Choose individual Google Docs, PDF, DOCX, TXT or Markdown files")
    lock_admin_write(db, auth, project_id)
    db.refresh(row)
    if row.generation != generation or row.status != "connected":
        raise HTTPException(409, "Integration changed; retry selection")
    records = list(
        db.scalars(select(IntegrationRecord).where(IntegrationRecord.connection_id == row.id))
    )
    if (
        len(
            {record.external_id for record in records if record.selected}
            | {str(item["id"]) for item in metadata}
        )
        > 100
    ):
        raise HTTPException(422, "At most 100 documents may be mapped to this project")
    # Selection is additive: browsing another page must not silently remove earlier sources.
    changed = False
    for item in metadata:
        file = str(item["id"])
        record = next((candidate for candidate in records if candidate.external_id == file), None)
        if record is None:
            changed = True
            record = IntegrationRecord(
                connection_id=row.id,
                project_id=project_id,
                external_id=file,
                source_url=f"https://drive.google.com/file/d/{identifier(file)}/view",
                title=str(item["name"])[:300],
                details={"mime_type": item["mimeType"]},
            )
            db.add(record)
            records.append(record)
        if not record.selected:
            changed = True
            record.status = "selected"
        record.selected = True
    if changed:
        row.binding_generation = new_id()
    audit(db, auth.user, "integration.documents_selected", row.id, project_id, count=len(metadata))
    db.commit()
    return records


def unselect_drive(
    db: Session, auth: Principal, project_id: str, body: DriveSelectionRemoval
) -> IntegrationRecord:
    row = connection(db, auth, project_id, "drive", owner=True)
    file_id = identifier(body.file_id)
    lock_admin_write(db, auth, project_id)
    db.refresh(row)
    if row.status != "connected":
        raise HTTPException(409, "Reconnect Google Drive before changing source assignments")
    record = db.scalar(
        select(IntegrationRecord)
        .where(
            IntegrationRecord.connection_id == row.id,
            IntegrationRecord.external_id == file_id,
        )
        .with_for_update()
    )
    if record is None:
        raise HTTPException(404, "Drive source assignment not found")
    if record.selected:
        row.binding_generation = new_id()
        record.selected = False
        record.status = "unselected"
        audit(db, auth.user, "integration.document_unselected", record.id, project_id)
        db.commit()
    return record


def enqueue_sync(
    db: Session, auth: Principal, project_id: str, provider: str, key: str
) -> OperationOut:
    row = connection(db, auth, project_id, provider)
    _, role = project_access(db, auth, project_id)
    if role not in {"lead", "member", "admin"}:
        raise HTTPException(
            403, "Project contributor access required to synchronize assigned sources"
        )
    lock_write(db, auth, project_id, allowed_roles={"lead", "member"})
    if row.status != "connected":
        raise HTTPException(409, "Connect the external account first")
    if provider == "jira" and not row.remote_project_id:
        raise HTTPException(409, "Map a Jira project before synchronizing")
    if provider == "drive":
        owner = db.get(User, row.actor_id)
        owner_member = db.get(Member, (project_id, row.actor_id))
        if (
            owner is None
            or not owner.is_active
            or not (owner.is_admin or (owner_member and owner_member.role in {"lead", "member"}))
        ):
            raise HTTPException(409, "The authorizing user no longer has project access")
    if provider == "drive" and not db.scalar(
        select(IntegrationRecord.id)
        .where(IntegrationRecord.connection_id == row.id, IntegrationRecord.selected.is_(True))
        .limit(1)
    ):
        raise HTTPException(409, "Select project documents before synchronizing")
    previous = replay(db, auth, project_id, f"integration.sync.{provider}", key, SyncInput())
    if previous:
        return OperationOut.model_validate(previous)
    active = db.scalar(
        select(Operation.id)
        .where(
            Operation.project_id == project_id,
            Operation.kind == "integration_sync",
            Operation.status.in_(["queued", "running"]),
        )
        .limit(1)
    )
    if active:
        raise HTTPException(409, "A synchronization is already running for this project")
    operation = Operation(
        project_id=project_id,
        actor_id=auth.user.id,
        kind="integration_sync",
        status="queued",
        payload={
            "connection_id": row.id,
            "generation": row.generation,
            "binding_generation": row.binding_generation,
            "trigger": "manual",
            "session_id": auth.session.id,
        },
    )
    db.add(operation)
    db.flush()
    result = OperationOut.model_validate(operation)
    remember(db, auth, project_id, f"integration.sync.{provider}", key, SyncInput(), result)
    audit(db, auth.user, "integration.sync_queued", operation.id, project_id)
    db.commit()
    return result


def disconnect(db: Session, auth: Principal, project_id: str, provider: str) -> None:
    lock_admin_write(db, auth, project_id)
    row = connection(db, auth, project_id, provider)
    old = row.encrypted_tokens
    for record in db.scalars(
        select(IntegrationRecord).where(IntegrationRecord.connection_id == row.id)
    ):
        record.status = "disconnected"
    row.status, row.encrypted_tokens, row.generation = "disconnected", None, new_id()
    row.binding_generation = new_id()
    row.auto_sync_enabled, row.next_auto_sync_at = False, None
    row.jira_updated_cursor = row.jira_full_sync_at = None
    row.last_error = None
    row.remote_site_id = row.remote_site_url = row.remote_project_id = row.remote_project_key = (
        row.remote_project_name
    ) = None
    audit(db, auth.user, "integration.disconnected", row.id, project_id)
    db.commit()
    # Local revocation is committed before the optional provider-side request.
    if provider == "drive" and old:
        try:
            tokens = unseal(old)
            response = httpx.post(
                "https://oauth2.googleapis.com/revoke",
                data={"token": tokens.get("refresh_token", tokens["access_token"])},
                timeout=10,
                follow_redirects=False,
            )
            if response.status_code not in (200, 400):
                raise IntegrationFailure("Provider revocation unavailable")
        except (httpx.HTTPError, IntegrationFailure):
            row.last_error = (
                "Local access revoked. Also remove the grant from your Google account permissions."
            )
            db.commit()
    elif provider == "jira":
        row.last_error = (
            "Local access revoked. Remove DeliveryGap AI from Atlassian account connected apps "
            "to revoke the provider grant."
        )
        db.commit()
