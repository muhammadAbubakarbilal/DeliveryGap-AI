"""Conservative eligibility for new AI use of retained external snapshots."""

from collections.abc import Callable

from fastapi import HTTPException
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session, sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from app.domains.integrations.integration_models import (
    IntegrationConnection,
    IntegrationRecord,
    IntegrationSourceSnapshot,
)
from app.evidence_models import DeliveryArtifact
from app.models import Member, User


def verify_remote_access(
    factory: sessionmaker[Session],
    project_id: str,
    actor_guard: Callable[[], bool] = lambda: True,
) -> None:
    """Recheck remote permissions before a worker uses retained snapshots in new AI context."""
    from app.domains.integrations.integration_oauth import access_token
    from app.domains.integrations.integration_providers import (
        DriveClient,
        IntegrationFailure,
        JiraClient,
    )

    with factory() as db:
        require_retrieval(db, project_id)
        records = list(
            db.scalars(select(IntegrationRecord).where(IntegrationRecord.project_id == project_id))
        )
        snapshots = [
            (row.id, row.connection_id, row.external_id)
            for row in records
            if row.selected and (row.document_id or row.artifact_id) and current_record(db, row)
        ]

    def guard() -> bool:
        with factory() as db:
            return actor_guard() and retrieval_available(db, project_id)

    for record_id, connection_id, external_id in snapshots:
        try:
            if not guard():
                raise IntegrationFailure("Project or integration access changed")
            with factory() as db:
                connection = db.get_one(IntegrationConnection, connection_id)
                provider, site, remote_project = (
                    connection.provider,
                    connection.remote_site_id,
                    connection.remote_project_id,
                )
                token = access_token(db, connection_id)
            if provider == "drive":
                DriveClient(token, guard).metadata(external_id)
            elif site:
                issue_id = external_id.split(":", 1)[-1]
                issue = JiraClient(token, guard).issue(site, issue_id)
                if (
                    str(issue.get("id")) != issue_id
                    or str(issue.get("fields", {}).get("project", {}).get("id")) != remote_project
                ):
                    raise IntegrationFailure("Jira issue is no longer in the mapped project")
            else:
                raise IntegrationFailure("Jira mapping is unavailable")
        except IntegrationFailure:
            with factory() as db:
                record = db.get_one(IntegrationRecord, record_id)
                record.status = "unavailable"
                db.commit()
            raise
    if not actor_guard():
        raise IntegrationFailure("Project access changed")


def retrieval_available(db: Session, project_id: str | None) -> bool:
    if project_id is None:
        return False
    records = list(
        db.scalars(select(IntegrationRecord).where(IntegrationRecord.project_id == project_id))
    )
    for record in records:
        if not record.selected:
            continue
        if not current_record(db, record):
            continue
        if not record.document_id and not record.artifact_id:
            continue
        connection = db.get(IntegrationConnection, record.connection_id)
        if (
            connection is None
            or connection.status != "connected"
            or record.status != "synced"
            or not record.selected
        ):
            return False
        actor = db.get(User, connection.actor_id)
        member = db.get(Member, (project_id, connection.actor_id))
        if (
            not actor
            or not actor.is_active
            or not (actor.is_admin or (member and member.role in {"lead", "member"}))
        ):
            return False
    return True


def current_record(db: Session, record: IntegrationRecord) -> bool:
    connection = db.get(IntegrationConnection, record.connection_id)
    if connection is None or connection.provider != "jira":
        return True
    return bool(
        connection.status == "connected"
        and record.status == "synced"
        and record.binding_generation == connection.binding_generation
    )


def source_version_available_clause(
    version_id: ColumnElement[str] | InstrumentedAttribute[str] | str,
) -> ColumnElement[bool]:
    unselected_source = exists(
        select(IntegrationSourceSnapshot.version_id)
        .join(IntegrationRecord, IntegrationRecord.id == IntegrationSourceSnapshot.record_id)
        .where(
            IntegrationSourceSnapshot.version_id == version_id,
            IntegrationRecord.selected.is_(False),
        )
    )
    return ~unselected_source


def source_version_available(db: Session, version_id: str) -> bool:
    return bool(db.scalar(select(source_version_available_clause(version_id))))


def current_artifact_clause() -> ColumnElement[bool]:
    stale_binding = exists(
        select(IntegrationRecord.id)
        .join(
            IntegrationConnection,
            IntegrationConnection.id == IntegrationRecord.connection_id,
        )
        .where(
            IntegrationRecord.artifact_id == DeliveryArtifact.id,
            IntegrationConnection.provider == "jira",
            or_(
                IntegrationConnection.status != "connected",
                IntegrationRecord.status != "synced",
                IntegrationRecord.binding_generation.is_(None),
                IntegrationRecord.binding_generation != IntegrationConnection.binding_generation,
            ),
        )
    )
    return ~stale_binding


def require_retrieval(db: Session, project_id: str) -> None:
    if not retrieval_available(db, project_id):
        raise HTTPException(
            409,
            "External snapshots are unavailable for new AI use. Reconnect and synchronize "
            "the project's sources first; retained copies are audit records only.",
        )
