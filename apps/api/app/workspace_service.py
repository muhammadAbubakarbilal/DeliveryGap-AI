"""Workspace read models always derive their scope from current membership."""

from fastapi import HTTPException
from sqlalchemy import and_, func, select, true
from sqlalchemy.orm import Session

from app.analysis_models import Finding
from app.evidence_models import ArtifactLink, DeliveryArtifact
from app.integration_models import IntegrationConnection, IntegrationRecord
from app.models import AuditEvent, Member, Project, User
from app.operation_models import Operation
from app.planning_models import Client, Milestone, ProjectPlan
from app.recovery_models import RecoveryPlan
from app.requirement_models import Requirement, RequirementVersion
from app.security import Principal
from app.source_models import Document, DocumentVersion
from app.workspace_schemas import (
    ActivityItem,
    AttentionItem,
    FailedOperation,
    IntegrationReadiness,
    ProjectReadiness,
    UpcomingMilestone,
    WorkspaceOverview,
)


def overview(db: Session, auth: Principal, project_id: str | None = None) -> WorkspaceOverview:
    scope = select(Project.id)
    scope = scope.where(Project.deleted_at.is_(None))
    if not auth.user.is_admin:
        scope = scope.join(Member).where(Member.user_id == auth.user.id)
    if project_id:
        scope = scope.where(Project.id == project_id)
        if db.scalar(scope) is None:
            raise HTTPException(404, "Project not found")
    project_count = (
        db.scalar(select(func.count()).select_from(Project).where(Project.id.in_(scope))) or 0
    )
    active = (
        db.scalar(
            select(func.count())
            .select_from(Project)
            .where(Project.id.in_(scope), Project.status == "active")
        )
        or 0
    )
    requirements = (
        select(RequirementVersion)
        .join(
            Requirement,
            and_(
                Requirement.id == RequirementVersion.requirement_id,
                Requirement.project_id == RequirementVersion.project_id,
                Requirement.current_version == RequirementVersion.version_number,
            ),
        )
        .where(
            RequirementVersion.project_id.in_(scope),
            RequirementVersion.status == "draft",
            Requirement.status == "active",
        )
    )
    findings = select(Finding).where(
        Finding.project_id.in_(scope), Finding.review_status == "pending"
    )
    links = select(ArtifactLink).where(
        ArtifactLink.project_id.in_(scope), ArtifactLink.review_status == "proposed"
    )
    counts = [
        db.scalar(select(func.count()).select_from(q.subquery())) or 0
        for q in (requirements, findings, links)
    ]
    risks = (
        db.scalar(
            select(func.count())
            .select_from(Finding)
            .where(
                Finding.project_id.in_(scope),
                Finding.review_status == "pending",
                Finding.classification.in_(["CONFLICT", "POTENTIAL_SCOPE_ADDITION"]),
            )
        )
        or 0
    )
    attention = []
    for plan, project in db.execute(
        select(RecoveryPlan, Project)
        .join(Project, Project.id == RecoveryPlan.project_id)
        .where(
            RecoveryPlan.project_id.in_(scope),
            RecoveryPlan.status == "draft",
            RecoveryPlan.generation_status.not_in(["queued", "running", "failed"]),
        )
        .order_by(RecoveryPlan.created_at.desc(), RecoveryPlan.id)
        .limit(20)
    ):
        attention.append(
            AttentionItem(
                id=plan.id,
                project_id=project.id,
                project_name=project.name,
                kind="Recovery approval",
                title=plan.title,
                status=plan.status,
                href=f"/projects/{project.id}/recovery",
            )
        )
    for req, project in db.execute(
        requirements.add_columns(Project)
        .join(Project, Project.id == RequirementVersion.project_id)
        .order_by(RequirementVersion.created_at.desc())
        .limit(100)
    ):
        attention.append(
            AttentionItem(
                id=req.id,
                project_id=project.id,
                project_name=project.name,
                kind="Requirement review",
                title=req.title,
                status=req.status,
                href=f"/projects/{project.id}/requirements",
            )
        )
    for finding, project in db.execute(
        findings.add_columns(Project)
        .join(Project, Project.id == Finding.project_id)
        .order_by(Finding.id)
        .limit(100)
    ):
        attention.append(
            AttentionItem(
                id=finding.id,
                project_id=project.id,
                project_name=project.name,
                kind="Change decision",
                title=finding.summary,
                status=finding.review_status,
                href=f"/projects/{project.id}/analysis#findings",
            )
        )
    for link, artifact, project in db.execute(
        links.add_columns(DeliveryArtifact, Project)
        .join(DeliveryArtifact, DeliveryArtifact.id == ArtifactLink.artifact_id)
        .join(Project, Project.id == ArtifactLink.project_id)
        .order_by(ArtifactLink.id)
        .limit(100)
    ):
        attention.append(
            AttentionItem(
                id=link.id,
                project_id=project.id,
                project_name=project.name,
                kind="Delivery evidence review",
                title=artifact.title,
                status=link.review_status,
                href=f"/projects/{project.id}/evidence#traceability",
            )
        )
    activity = [
        ActivityItem(
            id=event.id,
            project_id=project.id,
            project_name=project.name,
            actor=user.display_name,
            event=event.event_type,
            created_at=event.created_at,
        )
        for event, project, user in db.execute(
            select(AuditEvent, Project, User)
            .join(Project, Project.id == AuditEvent.project_id)
            .join(User, User.id == AuditEvent.actor_id)
            .where(AuditEvent.project_id.in_(scope), ~AuditEvent.event_type.like("admin.%"))
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id)
            .limit(50)
        )
    ]
    return WorkspaceOverview(
        project_count=project_count,
        active_projects=active,
        clients=db.scalar(
            select(func.count())
            .select_from(Client)
            .where(
                true()
                if auth.user.is_admin and project_id is None
                else Client.id.in_(
                    select(ProjectPlan.client_id).where(ProjectPlan.project_id.in_(scope))
                ),
                Client.archived.is_(False),
            )
        )
        or 0,
        upcoming_milestones=[
            UpcomingMilestone(
                id=row.id,
                project_id=row.project_id,
                title=row.title,
                due_date=row.due_date,
                status=row.status,
            )
            for row in db.scalars(
                select(Milestone)
                .where(
                    Milestone.project_id.in_(scope),
                    Milestone.status != "completed",
                    Milestone.archived.is_(False),
                    Milestone.due_date.is_not(None),
                )
                .order_by(Milestone.due_date, Milestone.id)
                .limit(20)
            )
            if row.due_date
        ],
        pending_requirements=counts[0],
        pending_findings=counts[1],
        pending_evidence=counts[2],
        proposed_risks=risks,
        attention=attention[:100],
        activity=activity,
    )


def project_readiness(db: Session, auth: Principal, project_id: str) -> ProjectReadiness:
    workspace = overview(db, auth, project_id)
    members = list(
        db.execute(
            select(Member.role, User.display_name)
            .join(User, User.id == Member.user_id)
            .where(Member.project_id == project_id)
            .order_by(Member.role, User.display_name)
        )
    )
    lead_name = next((name for role, name in members if role == "lead"), None)

    latest_versions = (
        select(
            DocumentVersion.document_id.label("document_id"),
            DocumentVersion.status.label("status"),
            func.row_number()
            .over(
                partition_by=DocumentVersion.document_id,
                order_by=DocumentVersion.version_number.desc(),
            )
            .label("position"),
        )
        .where(DocumentVersion.project_id == project_id)
        .subquery()
    )
    document_count = (
        db.scalar(
            select(func.count()).select_from(Document).where(Document.project_id == project_id)
        )
        or 0
    )
    document_statuses = {
        status: count
        for status, count in db.execute(
            select(latest_versions.c.status, func.count())
            .where(latest_versions.c.position == 1)
            .group_by(latest_versions.c.status)
        )
    }
    counted_versions = sum(document_statuses.values())

    current_versions = (
        select(RequirementVersion.status.label("status"), func.count().label("count"))
        .join(
            Requirement,
            and_(
                Requirement.id == RequirementVersion.requirement_id,
                Requirement.project_id == RequirementVersion.project_id,
                Requirement.current_version == RequirementVersion.version_number,
            ),
        )
        .where(RequirementVersion.project_id == project_id, Requirement.status == "active")
        .group_by(RequirementVersion.status)
    )
    requirement_statuses = {status: count for status, count in db.execute(current_versions)}
    requirement_count = sum(requirement_statuses.values())

    integrations = []
    for connection in db.scalars(
        select(IntegrationConnection).where(IntegrationConnection.project_id == project_id)
    ):
        record_query = select(
            IntegrationRecord.selected,
            IntegrationRecord.status,
            func.count(),
        ).where(IntegrationRecord.connection_id == connection.id)
        if connection.provider == "jira":
            record_query = record_query.where(
                IntegrationRecord.binding_generation == connection.binding_generation
            )
        record_counts = db.execute(
            record_query.group_by(IntegrationRecord.selected, IntegrationRecord.status)
        )
        selected_sources = 0
        synced_sources = 0
        failed_sources = 0
        for selected, status, count in record_counts:
            if selected:
                selected_sources += count
                if status == "synced":
                    synced_sources += count
                elif status in {"failed", "unavailable", "disconnected"}:
                    failed_sources += count
        assigned = bool(
            connection.remote_project_id if connection.provider == "jira" else selected_sources
        )
        integrations.append(
            IntegrationReadiness(
                provider="jira" if connection.provider == "jira" else "drive",
                status=connection.status,
                assigned=assigned,
                selected_sources=selected_sources,
                synced_sources=synced_sources,
                failed_sources=failed_sources,
                last_sync_at=connection.last_sync_at,
                last_error=connection.last_error,
            )
        )

    active_syncs = (
        db.scalar(
            select(func.count())
            .select_from(Operation)
            .where(
                Operation.project_id == project_id,
                Operation.kind == "integration_sync",
                Operation.status.in_(["queued", "running"]),
            )
        )
        or 0
    )
    failed_operations = [
        FailedOperation(id=row.id, kind=row.kind, created_at=row.created_at)
        for row in db.scalars(
            select(Operation)
            .where(Operation.project_id == project_id, Operation.status == "failed")
            .order_by(Operation.created_at.desc(), Operation.id)
            .limit(10)
        )
    ]

    return ProjectReadiness(
        lead_name=lead_name,
        team_size=len(members),
        document_count=document_count,
        ready_documents=document_statuses.get("ready", 0),
        processing_documents=(
            document_statuses.get("queued", 0)
            + document_statuses.get("processing", 0)
            + document_count
            - counted_versions
        ),
        attention_documents=(
            document_statuses.get("failed", 0) + document_statuses.get("needs_manual_input", 0)
        ),
        requirement_count=requirement_count,
        approved_requirements=requirement_statuses.get("approved", 0),
        draft_requirements=requirement_statuses.get("draft", 0),
        rejected_requirements=requirement_statuses.get("rejected", 0),
        integrations=integrations,
        active_syncs=active_syncs,
        failed_operations=failed_operations,
        workspace=workspace,
    )
