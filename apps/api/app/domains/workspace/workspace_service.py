"""Workspace read models always derive their scope from current membership."""

from typing import Literal

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select, true
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.analysis_models import Finding
from app.domains.integrations.integration_models import IntegrationConnection, IntegrationRecord
from app.domains.recovery.recovery_models import RecoveryPlan
from app.requirement_models import Requirement, RequirementVersion
from app.domains.sources.source_models import Document, DocumentVersion
from app.domains.workspace.workspace_schemas import (
    ActivityItem,
    AdminDashboard,
    AssignedTask,
    AttentionItem,
    FailedOperation,
    IntegrationReadiness,
    ProjectReadiness,
    RecoverableProject,
    UpcomingMilestone,
    WorkspaceOverview,
    WorkspaceProject,
)
from app.evidence_models import ArtifactLink, DeliveryArtifact
from app.models import AuditEvent, Member, Project, User
from app.operation_models import Operation
from app.planning_models import Client, Milestone, ProjectPlan, TaskPlan
from app.security import Principal, require_admin


def _attention_items(
    db: Session, review_scope: Select[tuple[str]]
) -> list[AttentionItem]:
    attention = []
    for plan, project in db.execute(
        select(RecoveryPlan, Project)
        .join(Project, Project.id == RecoveryPlan.project_id)
        .where(
            RecoveryPlan.project_id.in_(review_scope),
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
            RequirementVersion.project_id.in_(review_scope),
            RequirementVersion.status == "draft",
            Requirement.status == "active",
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
        select(Finding, Project)
        .join(Project, Project.id == Finding.project_id)
        .where(Finding.project_id.in_(review_scope), Finding.review_status == "pending")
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
        select(ArtifactLink, DeliveryArtifact, Project)
        .join(DeliveryArtifact, DeliveryArtifact.id == ArtifactLink.artifact_id)
        .join(Project, Project.id == ArtifactLink.project_id)
        .where(ArtifactLink.project_id.in_(review_scope), ArtifactLink.review_status == "proposed")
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
    return attention[:100]


def _activity_items(
    db: Session, scope: Select[tuple[str]], limit: int = 50
) -> list[ActivityItem]:
    return [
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
            .limit(limit)
        )
    ]


def overview(
    db: Session,
    auth: Principal,
    project_id: str | None = None,
    view: Literal["dashboard", "approvals", "activity", "readiness"] = "dashboard",
) -> WorkspaceOverview:
    scope = select(Project.id)
    scope = scope.where(Project.deleted_at.is_(None))
    if not auth.user.is_admin:
        scope = scope.join(Member).where(Member.user_id == auth.user.id)
    if project_id and view != "readiness":
        scope = scope.where(Project.id == project_id)
        if db.scalar(scope) is None:
            raise HTTPException(404, "Project not found")
    elif project_id:
        scope = scope.where(Project.id == project_id)
    review_scope = (
        scope
        if auth.user.is_admin
        else scope.where(
            Project.id.in_(
                select(Member.project_id).where(
                    Member.user_id == auth.user.id,
                    Member.role == "lead",
                )
            )
        )
    )
    if view == "activity":
        return WorkspaceOverview(
            project_count=0,
            active_projects=0,
            projects=[],
            assigned_tasks=[],
            clients=0,
            upcoming_milestones=[],
            pending_requirements=0,
            pending_findings=0,
            pending_evidence=0,
            proposed_risks=0,
            attention=[],
            activity=_activity_items(db, scope, limit=5),
        )
    if view == "readiness":
        # Only attention (capped at 5) and activity (capped at 5) are used by
        # ProjectProgress. Skip all count subqueries, project lists, task lists,
        # client counts, and milestone queries — they are zeroed in the response
        # and running them wastes 7+ round-trips to the database.
        return WorkspaceOverview(
            project_count=0,
            active_projects=0,
            projects=[],
            assigned_tasks=[],
            clients=0,
            upcoming_milestones=[],
            pending_requirements=0,
            pending_findings=0,
            pending_evidence=0,
            proposed_risks=0,
            attention=_attention_items(db, review_scope)[:5],
            activity=_activity_items(db, scope, limit=5),
        )
    if view == "approvals":
        return WorkspaceOverview(
            project_count=0,
            active_projects=0,
            projects=[],
            assigned_tasks=[],
            clients=0,
            upcoming_milestones=[],
            pending_requirements=0,
            pending_findings=0,
            pending_evidence=0,
            proposed_risks=0,
            attention=_attention_items(db, review_scope),
            activity=[],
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
    project_count_query = (
        select(func.count()).select_from(Project).where(Project.id.in_(scope))
    )
    active_query = (
        select(func.count())
        .select_from(Project)
        .where(Project.id.in_(scope), Project.status == "active")
    )
    counts_query = select(
        project_count_query.scalar_subquery(),
        active_query.scalar_subquery(),
        select(func.count()).select_from(requirements.subquery()).scalar_subquery(),
        select(func.count()).select_from(findings.subquery()).scalar_subquery(),
        select(func.count()).select_from(links.subquery()).scalar_subquery(),
        select(func.count())
        .select_from(Finding)
        .where(
            Finding.project_id.in_(scope),
            Finding.review_status == "pending",
            Finding.classification.in_(["CONFLICT", "POTENTIAL_SCOPE_ADDITION"]),
        )
        .scalar_subquery(),
    )
    (
        project_count,
        active,
        pending_requirements,
        pending_findings,
        pending_evidence,
        risks,
    ) = db.execute(counts_query).one()
    projects = [
        WorkspaceProject(
            id=project.id,
            name=project.name,
            status=project.status,
            role=role or "admin",
        )
        for project, role in db.execute(
            select(Project, Member.role)
            .outerjoin(
                Member,
                and_(Member.project_id == Project.id, Member.user_id == auth.user.id),
            )
            .where(Project.id.in_(scope))
            .order_by(Project.created_at.desc(), Project.id)
            .limit(10)
        )
    ] if view == "dashboard" else []
    assigned_tasks = [
        AssignedTask(
            task_id=task.artifact_id,
            project_id=project.id,
            project_name=project.name,
            title=artifact.title,
            status=artifact.status,
            priority=task.priority,
            due_date=task.due_date,
            href=f"/projects/{project.id}/tasks",
        )
        for task, artifact, project in db.execute(
            select(TaskPlan, DeliveryArtifact, Project)
            .join(
                DeliveryArtifact,
                and_(
                    DeliveryArtifact.id == TaskPlan.artifact_id,
                    DeliveryArtifact.project_id == TaskPlan.project_id,
                ),
            )
            .join(Project, Project.id == TaskPlan.project_id)
            .where(
                TaskPlan.project_id.in_(scope),
                TaskPlan.assigned_to == auth.user.id,
                TaskPlan.archived.is_(False),
                Project.status == "active",
                DeliveryArtifact.status.not_in(["completed", "done", "closed", "cancelled"]),
            )
            .order_by(
                TaskPlan.due_date.is_(None),
                TaskPlan.due_date,
                DeliveryArtifact.updated_at.desc(),
                TaskPlan.artifact_id,
            )
            .limit(20)
        )
    ] if view == "dashboard" else []
    attention = _attention_items(db, review_scope)
    activity = _activity_items(db, scope, limit=50)
    return WorkspaceOverview(
        project_count=project_count,
        active_projects=active,
        projects=projects,
        assigned_tasks=assigned_tasks,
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
        or 0 if view == "dashboard" else 0,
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
        ] if view == "dashboard" else [],
        pending_requirements=pending_requirements,
        pending_findings=pending_findings,
        pending_evidence=pending_evidence,
        proposed_risks=risks,
        attention=attention,
        activity=activity,
    )


def admin_dashboard(
    db: Session, auth: Principal, page: int = 1, page_size: int = 20
) -> AdminDashboard:
    require_admin(auth)
    visible_projects = Project.deleted_at.is_(None)
    recoverable_projects = [
        RecoverableProject(
            id=project.id,
            name=project.name,
            owner_name=owner.display_name,
            deleted_at=project.deleted_at,
        )
        for project, owner in db.execute(
            select(Project, User)
            .join(User, User.id == Project.owner_id)
            .where(Project.deleted_at.is_not(None))
            .order_by(Project.deleted_at.desc(), Project.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        if project.deleted_at is not None
    ]
    return AdminDashboard(
        total_projects=(
            db.scalar(select(func.count()).select_from(Project).where(visible_projects)) or 0
        ),
        active_projects=(
            db.scalar(
                select(func.count())
                .select_from(Project)
                .where(visible_projects, Project.status == "active")
            )
            or 0
        ),
        completed_projects=(
            db.scalar(
                select(func.count())
                .select_from(Project)
                .where(visible_projects, Project.status == "completed")
            )
            or 0
        ),
        archived_projects=(
            db.scalar(
                select(func.count())
                .select_from(Project)
                .where(visible_projects, Project.status == "archived")
            )
            or 0
        ),
        deleted_projects=(
            db.scalar(
                select(func.count()).select_from(Project).where(Project.deleted_at.is_not(None))
            )
            or 0
        ),
        total_users=db.scalar(select(func.count()).select_from(User)) or 0,
        active_users=(
            db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0
        ),
        project_memberships=db.scalar(select(func.count()).select_from(Member)) or 0,
        failed_project_operations=(
            db.scalar(
                select(func.count())
                .select_from(Operation)
                .join(Project, Project.id == Operation.project_id)
                .where(Operation.status == "failed", visible_projects)
            )
            or 0
        ),
        integrations_with_errors=(
            db.scalar(
                select(func.count())
                .select_from(IntegrationConnection)
                .join(Project, Project.id == IntegrationConnection.project_id)
                .where(IntegrationConnection.last_error.is_not(None), visible_projects)
            )
            or 0
        ),
        recoverable_projects=recoverable_projects,
        recoverable_projects_page=page,
        recoverable_projects_page_size=page_size,
    )


def project_readiness(db: Session, auth: Principal, project_id: str) -> ProjectReadiness:
    member_rows = list(
        db.execute(
            select(Member.user_id, Member.role, User.display_name)
            .select_from(Project)
            .outerjoin(Member, Member.project_id == Project.id)
            .outerjoin(User, User.id == Member.user_id)
            .where(Project.id == project_id, Project.deleted_at.is_(None))
            .order_by(Member.role, User.display_name)
        )
    )
    if not member_rows or (
        not auth.user.is_admin
        and not any(user_id == auth.user.id for user_id, _, _ in member_rows)
    ):
        raise HTTPException(404, "Project not found")
    members = [
        (role, name)
        for user_id, role, name in member_rows
        if user_id is not None and role is not None and name is not None
    ]
    lead_name = next((name for role, name in members if role == "lead"), None)
    workspace = overview(db, auth, project_id, "readiness")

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

    connections = list(
        db.scalars(
            select(IntegrationConnection).where(IntegrationConnection.project_id == project_id)
        )
    )
    record_counts_by_connection: dict[str, list[tuple[bool, str, int]]] = {}
    if connections:
        for connection_id, selected, status, count in db.execute(
            select(
                IntegrationRecord.connection_id,
                IntegrationRecord.selected,
                IntegrationRecord.status,
                func.count(),
            )
            .join(
                IntegrationConnection,
                IntegrationConnection.id == IntegrationRecord.connection_id,
            )
            .where(
                IntegrationConnection.project_id == project_id,
                or_(
                    IntegrationConnection.provider != "jira",
                    IntegrationRecord.binding_generation
                    == IntegrationConnection.binding_generation,
                ),
            )
            .group_by(
                IntegrationRecord.connection_id,
                IntegrationRecord.selected,
                IntegrationRecord.status,
            )
        ):
            record_counts_by_connection.setdefault(connection_id, []).append(
                (selected, status, count)
            )

    integrations = []
    for connection in connections:
        selected_sources = 0
        synced_sources = 0
        failed_sources = 0
        for selected, status, count in record_counts_by_connection.get(connection.id, []):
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

    connected_providers = {row.provider for row in integrations}
    for provider in ("jira", "drive"):
        if provider not in connected_providers:
            integrations.append(
                IntegrationReadiness(
                    provider=provider,
                    status="not_connected",
                    assigned=False,
                    selected_sources=0,
                    synced_sources=0,
                    failed_sources=0,
                    last_sync_at=None,
                    last_error=None,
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
