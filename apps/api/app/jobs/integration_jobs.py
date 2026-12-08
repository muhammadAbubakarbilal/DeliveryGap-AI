"""Connector synchronization on the existing durable operation queue."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.domains.integrations.integration_models import (
    IntegrationConnection,
    IntegrationRecord,
    IntegrationSourceSnapshot,
)
from app.domains.integrations.integration_oauth import access_token
from app.domains.integrations.integration_providers import (
    DriveClient,
    IntegrationFailure,
    JiraClient,
    identifier,
    jira_text,
)
from app.domains.sources.source_service import save_source
from app.domains.sources.source_storage import get_storage
from app.evidence_models import ArtifactRevision, DeliveryArtifact
from app.domains.evidence.evidence_schemas import ArtifactOut
from app.models import LoginSession, Member, Project, User, new_id, now
from app.operation_models import Operation
from app.security import Principal, audit, aware


def permitted(db: Session, operation: Operation, connection: IntegrationConnection) -> bool:
    user = db.get(User, operation.actor_id)
    project = db.get(Project, operation.project_id)
    member = db.get(Member, (operation.project_id, operation.actor_id))
    owner = db.get(User, connection.actor_id)
    owner_member = db.get(Member, (operation.project_id, connection.actor_id))
    jira = connection.provider == "jira"
    trigger = operation.payload.get("trigger", "manual")
    owner_authorized = bool(
        owner
        and owner.is_active
        and (owner.is_admin or (owner_member and owner_member.role != "reviewer"))
    )
    binding_matches = operation.payload.get("binding_generation") == connection.binding_generation
    if trigger == "automatic":
        actor_authorized = bool(
            jira
            and operation.actor_id == connection.actor_id
            and connection.auto_sync_enabled
            and binding_matches
            and owner_authorized
        )
    elif jira:
        actor_authorized = bool(
            trigger == "manual"
            and binding_matches
            and owner_authorized
            and (user and user.is_admin or (member and member.role in {"lead", "member"}))
        )
    else:
        actor_authorized = bool(
            trigger == "manual"
            and binding_matches
            and owner_authorized
            and (user and user.is_admin or (member and member.role in {"lead", "member"}))
        )
    return bool(
        user
        and user.is_active
        and project
        and project.status == "active"
        and actor_authorized
        and connection.project_id == operation.project_id
        and connection.status == "connected"
        and connection.generation == operation.payload.get("generation")
    )


def locked(
    db: Session, operation_id: str, fence: str
) -> tuple[Operation, IntegrationConnection, Principal]:
    initial = db.get_one(Operation, operation_id)
    db.scalar(select(Project).where(Project.id == initial.project_id).with_for_update())
    operation = db.scalar(
        select(Operation)
        .where(Operation.id == operation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    assert operation is not None
    connection = db.scalar(
        select(IntegrationConnection)
        .where(IntegrationConnection.id == str(operation.payload["connection_id"]))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        connection is None
        or operation.status != "running"
        or operation.fence != fence
        or not operation.lease_until
        or aware(operation.lease_until) <= now()
        or not permitted(db, operation, connection)
    ):
        raise IntegrationFailure("Synchronization access changed; reconnect or retry")
    session: LoginSession | None
    if operation.payload.get("trigger") == "automatic":
        session = LoginSession(
            id=new_id(),
            user_id=operation.actor_id,
            token_hash="automatic",
            csrf_token="automatic",
            expires_at=now() + timedelta(seconds=180),
        )
    else:
        session = db.get(LoginSession, str(operation.payload.get("session_id", "")))
        if session is None or session.revoked_at or aware(session.expires_at) <= now():
            raise IntegrationFailure("The authorizing session expired; start a new synchronization")
    return operation, connection, Principal(db.get_one(User, operation.actor_id), session)


def enqueue_due_jira_syncs(
    factory: sessionmaker[Session],
    limit: int = 25,
    *,
    project_id: str | None = None,
) -> int:
    scheduled = 0
    cutoff = now()
    with factory() as db:
        statement = select(IntegrationConnection.id).where(
            IntegrationConnection.provider == "jira",
            IntegrationConnection.status == "connected",
            IntegrationConnection.auto_sync_enabled.is_(True),
            IntegrationConnection.remote_project_id.is_not(None),
            IntegrationConnection.next_auto_sync_at <= cutoff,
        )
        if project_id is not None:
            statement = statement.where(IntegrationConnection.project_id == project_id)
        due_ids = list(
            db.scalars(statement.order_by(IntegrationConnection.next_auto_sync_at).limit(limit))
        )
        for connection_id in due_ids:
            initial = db.get(IntegrationConnection, connection_id)
            if initial is None:
                continue
            db.scalar(select(Project).where(Project.id == initial.project_id).with_for_update())
            connection = db.scalar(
                select(IntegrationConnection)
                .where(IntegrationConnection.id == connection_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if (
                connection is None
                or not connection.auto_sync_enabled
                or not connection.next_auto_sync_at
                or aware(connection.next_auto_sync_at) > now()
                or connection.status != "connected"
                or not connection.remote_project_id
            ):
                continue
            owner = db.get(User, connection.actor_id)
            member = db.get(Member, (connection.project_id, connection.actor_id))
            project = db.get(Project, connection.project_id)
            if (
                owner is None
                or not owner.is_active
                or project is None
                or project.status != "active"
                or (not owner.is_admin and (member is None or member.role == "reviewer"))
            ):
                connection.auto_sync_enabled = False
                connection.next_auto_sync_at = None
                connection.last_error = (
                    "The authorizing user no longer has project access; connect Jira again "
                    "with an authorized project account."
                )
                continue
            active = db.scalar(
                select(Operation.id)
                .where(
                    Operation.project_id == connection.project_id,
                    Operation.kind == "integration_sync",
                    Operation.status.in_(["queued", "running"]),
                )
                .limit(1)
            )
            connection.next_auto_sync_at = now() + timedelta(
                minutes=connection.sync_interval_minutes
            )
            if active:
                continue
            operation = Operation(
                project_id=connection.project_id,
                actor_id=connection.actor_id,
                kind="integration_sync",
                status="queued",
                payload={
                    "connection_id": connection.id,
                    "generation": connection.generation,
                    "binding_generation": connection.binding_generation,
                    "trigger": "automatic",
                },
            )
            db.add(operation)
            db.flush()
            audit(
                db,
                owner,
                "integration.auto_sync_queued",
                operation.id,
                connection.project_id,
                binding_generation=connection.binding_generation,
            )
            scheduled += 1
        db.commit()
    return scheduled


def run_sync(factory: sessionmaker[Session], operation_id: str) -> None:
    with factory() as db:
        initial = db.get(Operation, operation_id)
        if initial is None or initial.kind != "integration_sync":
            return
        db.scalar(select(Project).where(Project.id == initial.project_id).with_for_update())
        operation = db.scalar(
            select(Operation)
            .where(Operation.id == operation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if operation is None or operation.status != "queued":
            return
        connection = db.get(IntegrationConnection, str(operation.payload["connection_id"]))
        if (
            connection is None
            or operation.attempts >= 3
            or not permitted(db, operation, connection)
        ):
            operation.status, operation.error = (
                "failed",
                "Integration or project access is unavailable",
            )
            db.commit()
            return
        operation.status, operation.fence = "running", new_id()
        operation.attempts += 1
        operation.lease_until = now() + timedelta(seconds=180)
        fence, connection_id, provider = operation.fence, connection.id, connection.provider
        site, project, site_url = (
            connection.remote_site_id,
            connection.remote_project_id,
            connection.remote_site_url,
        )
        binding_generation = connection.binding_generation
        stored_cursor, previous_full_sync = (
            connection.jira_updated_cursor,
            connection.jira_full_sync_at,
        )
        sync_started_at = now()
        db.commit()

    def guard() -> bool:
        with factory() as db:
            try:
                current, _, _ = locked(db, operation_id, fence)
                current.lease_until = now() + timedelta(seconds=180)
                db.commit()
                return True
            except IntegrationFailure:
                return False

    count, unchanged = 0, 0
    try:
        with factory() as db:
            token = access_token(db, connection_id)
        if provider == "drive":
            client = DriveClient(token, guard)
            with factory() as db:
                files = list(
                    db.scalars(
                        select(IntegrationRecord.external_id)
                        .where(
                            IntegrationRecord.connection_id == connection_id,
                            IntegrationRecord.selected.is_(True),
                        )
                        .order_by(IntegrationRecord.id)
                        .limit(100)
                    )
                )
            for file in files:
                metadata = client.metadata(file)
                content, extension, mime = client.content(metadata, 10 * 1024 * 1024)
                # Reject edits during download rather than attaching incorrect provenance.
                after = client.metadata(file)
                if (metadata.get("version"), metadata.get("modifiedTime")) != (
                    after.get("version"),
                    after.get("modifiedTime"),
                ):
                    raise IntegrationFailure(
                        "A Drive document changed during download; retry synchronization"
                    )
                digest = hashlib.sha256(content).hexdigest()
                with factory() as db:
                    current, connection, auth = locked(db, operation_id, fence)
                    record = db.scalar(
                        select(IntegrationRecord)
                        .where(
                            IntegrationRecord.connection_id == connection_id,
                            IntegrationRecord.external_id == file,
                        )
                        .with_for_update()
                    )
                    if record is None or not record.selected:
                        raise IntegrationFailure(
                            "Document selection changed during synchronization"
                        )
                    if record.content_sha256 != digest or not record.document_id:
                        key = hashlib.sha256(
                            f"{connection_id}:{file}:{metadata.get('version')}:{digest}".encode()
                        ).hexdigest()
                        uploaded = save_source(
                            db,
                            auth,
                            connection.project_id,
                            str(metadata["name"])[:200],
                            "scope",
                            "drive-source" + extension,
                            mime,
                            content,
                            key,
                            get_storage(),
                            document_id=record.document_id,
                            commit=False,
                        )
                        # Commit original, provenance and mapping together under the project lock.
                        locked(db, operation_id, fence)
                        record.document_id = uploaded.document_id
                        if db.get(IntegrationSourceSnapshot, uploaded.version_id) is None:
                            db.add(
                                IntegrationSourceSnapshot(
                                    version_id=uploaded.version_id,
                                    record_id=record.id,
                                    source_version=str(metadata.get("version", ""))[:200],
                                    source_updated_at=str(metadata.get("modifiedTime", ""))[:100],
                                    source_url=record.source_url,
                                    sha256=digest,
                                )
                            )
                        count += 1
                    else:
                        unchanged += 1
                    record.title, record.content_sha256 = str(metadata["name"])[:300], digest
                    record.source_version = str(metadata.get("version", ""))[:200]
                    record.source_updated_at = str(metadata.get("modifiedTime", ""))[:100]
                    record.last_sync_at, record.status = now(), "synced"
                    record.details = {
                        "mime_type": mime,
                        "source_mime_type": metadata.get("mimeType"),
                        "snapshot_policy": "audit_only_when_disconnected",
                    }
                    db.commit()
        else:
            if not site or not project or not site_url:
                raise IntegrationFailure("Map a Jira project before synchronizing")
            jira = JiraClient(token, guard)
            full_sync = (
                stored_cursor is None
                or previous_full_sync is None
                or aware(previous_full_sync) <= sync_started_at - timedelta(hours=24)
            )
            updated_since = None
            if not full_sync and stored_cursor:
                try:
                    prior_cursor = datetime.fromisoformat(stored_cursor.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise IntegrationFailure("Stored Jira update cursor is invalid") from exc
                if prior_cursor.tzinfo is None:
                    prior_cursor = prior_cursor.replace(tzinfo=UTC)
                updated_since = (prior_cursor - timedelta(hours=15)).isoformat()
            page: str | None = None
            seen: set[str] = set()
            cursor_updated_at = sync_started_at
            for _ in range(20):
                batch = jira.issues(site, project, page, updated_since)
                issues = batch.get("issues", [])
                if not isinstance(issues, list):
                    raise IntegrationFailure("Jira returned invalid issue metadata")
                for issue in issues:
                    if (
                        not isinstance(issue, dict)
                        or not issue.get("id")
                        or not isinstance(issue.get("fields"), dict)
                    ):
                        raise IntegrationFailure("Jira returned a malformed issue")
                    fields = issue["fields"]
                    if str(fields.get("project", {}).get("id")) != project:
                        raise IntegrationFailure(
                            "Jira returned an issue outside the mapped project"
                        )
                    source_updated = fields.get("updated")
                    if not isinstance(source_updated, str):
                        raise IntegrationFailure("Jira issue update timestamp is missing")
                    try:
                        issue_updated_at = datetime.fromisoformat(
                            source_updated.replace("Z", "+00:00")
                        )
                    except ValueError as exc:
                        raise IntegrationFailure("Jira issue update timestamp is invalid") from exc
                    if issue_updated_at.tzinfo is None:
                        issue_updated_at = issue_updated_at.replace(tzinfo=UTC)
                    cursor_updated_at = max(cursor_updated_at, issue_updated_at.astimezone(UTC))
                    external = site + ":" + str(issue["id"])
                    if external in seen:
                        continue
                    seen.add(external)
                    with factory() as db:
                        previous_updated = db.scalar(
                            select(IntegrationRecord.source_updated_at).where(
                                IntegrationRecord.connection_id == connection_id,
                                IntegrationRecord.external_id == external,
                                IntegrationRecord.binding_generation == binding_generation,
                                IntegrationRecord.status == "synced",
                            )
                        )
                    if previous_updated == source_updated:
                        unchanged += 1
                        continue
                    details: dict[str, Any] = {
                        "issue_id": str(issue["id"]),
                        "issue_key": str(issue.get("key", "")),
                        "source_status": fields.get("status", {}).get("name"),
                        "issue_type": fields.get("issuetype", {}).get("name"),
                        "assignee": (fields.get("assignee") or {}).get("displayName"),
                        "priority": (fields.get("priority") or {}).get("name"),
                        "due_date": fields.get("duedate"),
                        "parent": fields.get("parent"),
                        "links": fields.get("issuelinks", []),
                        "history_limits": "200 comments/changes per issue; check truncation",
                    }
                    for kind in ("comment", "changelog"):
                        entries: list[dict[str, Any]] = []
                        truncated = False
                        for start in range(0, 200, 50):
                            history = jira.history(site, str(issue["id"]), kind, start)
                            values = history.get("comments" if kind == "comment" else "values", [])
                            if not isinstance(values, list):
                                raise IntegrationFailure("Jira returned invalid history")
                            for item in values:
                                if kind == "comment":
                                    entries.append(
                                        {
                                            "id": item.get("id"),
                                            "updated": item.get("updated"),
                                            "text": jira_text(item.get("body"))[:4000],
                                        }
                                    )
                                else:
                                    entries.append(
                                        {
                                            "id": item.get("id"),
                                            "created": item.get("created"),
                                            "items": item.get("items", []),
                                        }
                                    )
                            if start + len(values) >= int(
                                history.get("total", start + len(values))
                            ):
                                break
                            truncated = start == 150
                        details[kind], details[kind + "_truncated"] = entries, truncated
                    title = str(fields.get("summary", issue.get("key", "Jira issue")))[:300]
                    description = (
                        "Jira recorded work; status is not verification of delivery.\n"
                        + jira_text(fields.get("description"))
                        + "\nRecorded metadata: "
                        + json.dumps(details, ensure_ascii=False)
                    )[:60000]
                    digest = hashlib.sha256(
                        json.dumps(
                            [title, description, fields.get("updated")], sort_keys=True
                        ).encode()
                    ).hexdigest()
                    with factory() as db:
                        _, connection, auth = locked(db, operation_id, fence)
                        record = db.scalar(
                            select(IntegrationRecord)
                            .where(
                                IntegrationRecord.connection_id == connection_id,
                                IntegrationRecord.external_id == external,
                            )
                            .with_for_update()
                        )
                        if record is None:
                            record = IntegrationRecord(
                                connection_id=connection_id,
                                project_id=connection.project_id,
                                external_id=external,
                                binding_generation=binding_generation,
                                source_url=site_url + "/browse/" + identifier(str(issue["key"])),
                                title=title,
                            )
                            db.add(record)
                        record.binding_generation = binding_generation
                        if record.content_sha256 != digest or not record.artifact_id:
                            artifact = (
                                db.get(DeliveryArtifact, record.artifact_id)
                                if record.artifact_id
                                else None
                            )
                            if artifact is None:
                                artifact = DeliveryArtifact(
                                    project_id=connection.project_id,
                                    provider="jira",
                                    kind="task",
                                    external_id=external,
                                    title=title,
                                    description=description,
                                    url=record.source_url,
                                    status="recorded",
                                )
                                db.add(artifact)
                            else:
                                artifact.revision += 1
                                artifact.title, artifact.description, artifact.updated_at = (
                                    title,
                                    description,
                                    now(),
                                )
                            db.flush()
                            db.add(
                                ArtifactRevision(
                                    artifact_id=artifact.id,
                                    project_id=connection.project_id,
                                    revision=artifact.revision,
                                    actor_id=auth.user.id,
                                    snapshot=ArtifactOut.model_validate(artifact).model_dump(
                                        mode="json"
                                    ),
                                )
                            )
                            record.artifact_id = artifact.id
                            count += 1
                        else:
                            unchanged += 1
                        record.content_sha256, record.details, record.title = digest, details, title
                        record.source_updated_at = str(fields.get("updated", ""))[:100]
                        record.source_version = record.source_updated_at
                        record.status, record.last_sync_at = "synced", now()
                        db.commit()
                next_page = batch.get("nextPageToken")
                if not next_page:
                    break
                if not isinstance(next_page, str) or next_page == page:
                    raise IntegrationFailure("Jira pagination did not advance")
                page = next_page
            else:
                raise IntegrationFailure(
                    "Jira project exceeds the 1,000-issue sync limit; imported records are partial"
                )
            if full_sync:
                with factory() as db:
                    locked(db, operation_id, fence)
                    for record in db.scalars(
                        select(IntegrationRecord).where(
                            IntegrationRecord.connection_id == connection_id,
                            IntegrationRecord.binding_generation == binding_generation,
                        )
                    ):
                        if record.external_id not in seen:
                            record.status = "unavailable"
                    db.commit()
        with factory() as db:
            current, connection, auth = locked(db, operation_id, fence)
            current.status, current.error = "succeeded", None
            current.result = {
                "provider": provider,
                "updated": count,
                "unchanged": unchanged,
                "warning": "Source snapshots do not approve scope or verify delivery.",
            }
            connection.last_sync_at, connection.last_error = now(), None
            if provider == "jira":
                connection.jira_updated_cursor = cursor_updated_at.isoformat()
                if full_sync:
                    connection.jira_full_sync_at = sync_started_at
                if current.payload.get("trigger") == "automatic" and connection.auto_sync_enabled:
                    connection.next_auto_sync_at = now() + timedelta(
                        minutes=connection.sync_interval_minutes
                    )
            audit(
                db,
                auth.user,
                "integration.synced",
                connection.id,
                connection.project_id,
                updated=count,
                unchanged=unchanged,
            )
            db.commit()
    except (IntegrationFailure, HTTPException, ValueError, KeyError, TypeError) as exc:
        with factory() as db:
            failed_operation = db.get(Operation, operation_id)
            if (
                failed_operation is None
                or failed_operation.fence != fence
                or failed_operation.status != "running"
            ):
                return
            failed_operation.status = "failed"
            failed_operation.error = (
                str(exc)
                if isinstance(exc, IntegrationFailure)
                else "Synchronization could not safely import source data"
            )
            failed_operation.result = {
                "provider": provider,
                "updated": count,
                "unchanged": unchanged,
                "partial": True,
            }
            connection = db.get(IntegrationConnection, connection_id)
            source_state_current = bool(
                connection
                and connection.generation == failed_operation.payload.get("generation")
            )
            if connection and connection.generation == failed_operation.payload.get("generation"):
                binding_is_current = (
                    failed_operation.payload.get("binding_generation")
                    == connection.binding_generation
                )
                if not binding_is_current:
                    db.commit()
                    return
                connection.last_error = failed_operation.error
                if isinstance(exc, IntegrationFailure) and exc.revoked:
                    connection.status, connection.encrypted_tokens, connection.generation = (
                        "revoked",
                        None,
                        new_id(),
                    )
                    connection.auto_sync_enabled, connection.next_auto_sync_at = False, None
                elif (
                    provider == "jira"
                    and failed_operation.payload.get("trigger") == "automatic"
                    and connection.auto_sync_enabled
                ):
                    connection.next_auto_sync_at = now() + timedelta(
                        minutes=connection.sync_interval_minutes
                    )
            user = db.get(User, failed_operation.actor_id)
            if user and source_state_current:
                audit(
                    db,
                    user,
                    "operation.failed",
                    failed_operation.id,
                    failed_operation.project_id,
                    kind="integration_sync",
                )
            db.commit()
