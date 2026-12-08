"""Authorized, read-only portfolio management dashboard queries."""

from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import Select, and_, case, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.analysis_models import Finding
from app.domains.integrations.integration_access import current_artifact_clause
from app.domains.recovery.recovery_models import RecoveryPlan
from app.requirement_models import (
    Baseline,
    BaselineItem,
    RequirementVersion,
)
from app.domains.risk.risk_models import ProjectRisk
from app.domains.workspace.management_workspace_schemas import (
    ManagementActionItem,
    ManagementActivityItem,
    ManagementDashboardOut,
    ManagementFilterOption,
    ManagementFilterOptions,
    ManagementProjectRow,
    PortfolioMetrics,
    TaskAssignmentRow,
    TeamMemberSummary,
)
from app.evidence_models import ArtifactLink, DeliveryArtifact
from app.models import AuditEvent, Member, Project, User
from app.operation_models import Operation
from app.planning_models import Client, Milestone, ProjectPlan, TaskPlan
from app.security import Principal, has_portfolio_assistant_access

MAX_PORTFOLIO_PROJECTS = 5000
MAX_DASHBOARD_PAGE_SIZE = 100
MAX_ACTIONS = 200
MAX_ASSIGNMENTS = 200
MAX_ACTIVITY = 100
ACTIVE_TASK_STATUSES = ("completed", "done", "closed", "cancelled")
BLOCKED_TASK_STATUSES = ("blocked", "blocked_by_dependency", "blocked_by_external")


def _scope(
    db: Session,
    *,
    status: str,
    project_id: str | None,
    lead_id: str | None,
    member_id: str | None,
    risk_severity: str | None,
    client_id: str | None,
    approval_state: str,
    date_from: date | None,
    date_to: date | None,
) -> Select[tuple[str]]:
    query = select(Project.id)
    query = query.where(Project.deleted_at.is_(None))
    if status != "all":
        query = query.where(Project.status == status)
    if project_id:
        query = query.where(Project.id == project_id)
    if lead_id:
        query = query.where(Project.owner_id == lead_id)
    if member_id:
        query = query.where(
            or_(
                Project.owner_id == member_id,
                Project.id.in_(select(Member.project_id).where(Member.user_id == member_id)),
            )
        )
    if client_id:
        query = query.where(
            Project.id.in_(select(ProjectPlan.project_id).where(ProjectPlan.client_id == client_id))
        )
    if risk_severity:
        query = query.where(
            exists(
                select(ProjectRisk.id).where(
                    ProjectRisk.project_id == Project.id,
                    ProjectRisk.status == "open",
                    ProjectRisk.severity == risk_severity,
                )
            )
        )
    if approval_state == "pending":
        query = query.where(
            or_(
                exists(
                    select(RequirementVersion.id).where(
                        RequirementVersion.project_id == Project.id,
                        RequirementVersion.status == "draft",
                    )
                ),
                exists(
                    select(Finding.id).where(
                        Finding.project_id == Project.id,
                        Finding.review_status == "pending",
                    )
                ),
                exists(
                    select(ArtifactLink.id).where(
                        ArtifactLink.project_id == Project.id,
                        ArtifactLink.review_status == "proposed",
                    )
                ),
                exists(
                    select(RecoveryPlan.id).where(
                        RecoveryPlan.project_id == Project.id,
                        RecoveryPlan.status == "draft",
                    )
                ),
            )
        )
    elif approval_state == "clear":
        query = query.where(
            and_(
                ~exists(
                    select(RequirementVersion.id).where(
                        RequirementVersion.project_id == Project.id,
                        RequirementVersion.status == "draft",
                    )
                ),
                ~exists(
                    select(Finding.id).where(
                        Finding.project_id == Project.id,
                        Finding.review_status == "pending",
                    )
                ),
                ~exists(
                    select(ArtifactLink.id).where(
                        ArtifactLink.project_id == Project.id,
                        ArtifactLink.review_status == "proposed",
                    )
                ),
                ~exists(
                    select(RecoveryPlan.id).where(
                        RecoveryPlan.project_id == Project.id,
                        RecoveryPlan.status == "draft",
                    )
                ),
            )
        )
    if date_from:
        query = query.where(Project.created_at >= datetime.combine(date_from, datetime.min.time()))
    if date_to:
        query = query.where(
            Project.created_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time())
        )
    return query


def _filter_options(db: Session) -> ManagementFilterOptions:
    project_rows = list(
        db.execute(
            select(Project.id, Project.name)
            .order_by(Project.name, Project.id)
            .limit(MAX_PORTFOLIO_PROJECTS + 1)
        ).tuples()
    )
    if len(project_rows) > MAX_PORTFOLIO_PROJECTS:
        raise HTTPException(
            409,
            "Portfolio filter options exceed the bounded 5,000-project limit",
        )
    project_ids = [project_id for project_id, _ in project_rows]
    if not project_ids:
        return ManagementFilterOptions(projects=[], leads=[], members=[], clients=[])

    lead_rows = db.execute(
        select(User.id, User.display_name)
        .join(Project, Project.owner_id == User.id)
        .where(Project.id.in_(project_ids))
        .distinct()
        .order_by(User.display_name, User.id)
    ).tuples()
    member_ids = (
        select(Member.user_id)
        .where(Member.project_id.in_(project_ids))
        .union(select(Project.owner_id).where(Project.id.in_(project_ids)))
    )
    member_rows = db.execute(
        select(User.id, User.display_name)
        .where(User.id.in_(member_ids))
        .order_by(User.display_name, User.id)
    ).tuples()
    client_rows = db.execute(
        select(Client.id, Client.name)
        .join(ProjectPlan, ProjectPlan.client_id == Client.id)
        .where(ProjectPlan.project_id.in_(project_ids))
        .distinct()
        .order_by(Client.name, Client.id)
    ).tuples()
    return ManagementFilterOptions(
        projects=[
            ManagementFilterOption(id=project_id, name=name) for project_id, name in project_rows
        ],
        leads=[ManagementFilterOption(id=user_id, name=name) for user_id, name in lead_rows],
        members=[ManagementFilterOption(id=user_id, name=name) for user_id, name in member_rows],
        clients=[
            ManagementFilterOption(id=client_id, name=name) for client_id, name in client_rows
        ],
    )


def dashboard(
    db: Session,
    auth: Principal,
    *,
    status: str = "all",
    project_id: str | None = None,
    lead_id: str | None = None,
    member_id: str | None = None,
    risk_severity: str | None = None,
    client_id: str | None = None,
    approval_state: str = "all",
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 25,
) -> ManagementDashboardOut:
    if not has_portfolio_assistant_access(auth.user):
        raise HTTPException(403, "Portfolio management access is not enabled for this account")
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Start date must not be after end date")

    project_scope = _scope(
        db,
        status=status,
        project_id=project_id,
        lead_id=lead_id,
        member_id=member_id,
        risk_severity=risk_severity,
        client_id=client_id,
        approval_state=approval_state,
        date_from=date_from,
        date_to=date_to,
    )
    total_projects = db.scalar(select(func.count()).select_from(project_scope.subquery())) or 0
    if total_projects > MAX_PORTFOLIO_PROJECTS:
        raise HTTPException(
            409,
            "Filtered portfolio exceeds the dashboard's bounded 5,000-project limit",
        )
    filter_options = _filter_options(db)
    project_ids = list(db.scalars(project_scope.order_by(Project.id)))
    if not project_ids:
        return ManagementDashboardOut(
            metrics=PortfolioMetrics(
                total_projects=0,
                active_projects=0,
                projects_requiring_attention=0,
                overdue_milestones=0,
                overdue_tasks=0,
                unresolved_risks=0,
                pending_change_reviews=0,
                pending_requirement_approvals=0,
                recovery_proposals_awaiting_decision=0,
                evidence_links_awaiting_review=0,
                requirements_without_accepted_evidence=0,
                unassigned_important_tasks=0,
            ),
            filter_options=filter_options,
            projects=[],
            actions=[],
            team=[],
            assignments=[],
            activity=[],
            total_projects=0,
            page=page,
            page_size=page_size,
            project_count=0,
        )

    today = date.today()
    project_ids_sql = tuple(project_ids)
    active_task = func.lower(DeliveryArtifact.status).not_in(ACTIVE_TASK_STATUSES)

    task_stats = {
        row.project_id: {
            "overdue": row.overdue or 0,
            "unassigned_important": row.unassigned_important or 0,
        }
        for row in db.execute(
            select(
                TaskPlan.project_id.label("project_id"),
                func.sum(
                    case(
                        (
                            and_(TaskPlan.due_date < today, active_task),
                            1,
                        ),
                        else_=0,
                    )
                ).label("overdue"),
                func.sum(
                    case(
                        (
                            and_(
                                TaskPlan.assigned_to.is_(None),
                                TaskPlan.priority.in_(("high", "urgent")),
                                active_task,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ).label("unassigned_important"),
            )
            .join(
                DeliveryArtifact,
                and_(
                    DeliveryArtifact.id == TaskPlan.artifact_id,
                    DeliveryArtifact.project_id == TaskPlan.project_id,
                ),
            )
            .where(
                TaskPlan.project_id.in_(project_ids_sql),
                TaskPlan.archived.is_(False),
                DeliveryArtifact.kind == "task",
            )
            .group_by(TaskPlan.project_id)
        )
    }

    milestone_stats: dict[str, int] = {
        project_id: int(count)
        for project_id, count in db.execute(
            select(Milestone.project_id, func.count())
            .where(
                Milestone.project_id.in_(project_ids_sql),
                Milestone.archived.is_(False),
                Milestone.status != "completed",
                Milestone.due_date < today,
            )
            .group_by(Milestone.project_id)
        ).tuples()
    }
    risk_stats: dict[str, int] = {
        project_id: int(count)
        for project_id, count in db.execute(
            select(ProjectRisk.project_id, func.count())
            .where(
                ProjectRisk.project_id.in_(project_ids_sql),
                ProjectRisk.status == "open",
            )
            .group_by(ProjectRisk.project_id)
        ).tuples()
    }
    change_stats: dict[str, int] = {
        project_id: int(count)
        for project_id, count in db.execute(
            select(Finding.project_id, func.count())
            .where(
                Finding.project_id.in_(project_ids_sql),
                Finding.review_status == "pending",
            )
            .group_by(Finding.project_id)
        ).tuples()
    }
    requirement_stats: dict[str, int] = {
        project_id: int(count)
        for project_id, count in db.execute(
            select(RequirementVersion.project_id, func.count())
            .where(
                RequirementVersion.project_id.in_(project_ids_sql),
                RequirementVersion.status == "draft",
            )
            .group_by(RequirementVersion.project_id)
        ).tuples()
    }
    evidence_stats: dict[str, int] = {
        project_id: int(count)
        for project_id, count in db.execute(
            select(ArtifactLink.project_id, func.count())
            .where(
                ArtifactLink.project_id.in_(project_ids_sql),
                ArtifactLink.review_status == "proposed",
            )
            .group_by(ArtifactLink.project_id)
        ).tuples()
    }
    recovery_stats: dict[str, int] = {
        project_id: int(count)
        for project_id, count in db.execute(
            select(RecoveryPlan.project_id, func.count())
            .where(
                RecoveryPlan.project_id.in_(project_ids_sql),
                RecoveryPlan.status == "draft",
            )
            .group_by(RecoveryPlan.project_id)
        ).tuples()
    }

    latest_baselines = (
        select(
            Baseline.project_id.label("project_id"),
            func.max(Baseline.number).label("number"),
        )
        .where(Baseline.project_id.in_(project_ids_sql))
        .group_by(Baseline.project_id)
        .subquery()
    )
    accepted_evidence = exists(
        select(ArtifactLink.id)
        .join(
            DeliveryArtifact,
            and_(
                DeliveryArtifact.project_id == ArtifactLink.project_id,
                DeliveryArtifact.id == ArtifactLink.artifact_id,
            ),
        )
        .where(
            ArtifactLink.project_id == BaselineItem.project_id,
            ArtifactLink.requirement_version_id == BaselineItem.requirement_version_id,
            ArtifactLink.review_status == "accepted",
            ArtifactLink.artifact_revision == DeliveryArtifact.revision,
            current_artifact_clause(),
        )
    )
    evidence_gap_stats: dict[str, int] = {
        project_id: int(count)
        for project_id, count in db.execute(
            select(BaselineItem.project_id, func.count())
            .join(
                Baseline,
                and_(
                    Baseline.id == BaselineItem.baseline_id,
                    Baseline.project_id == BaselineItem.project_id,
                ),
            )
            .join(
                latest_baselines,
                and_(
                    latest_baselines.c.project_id == Baseline.project_id,
                    latest_baselines.c.number == Baseline.number,
                ),
            )
            .where(~accepted_evidence)
            .group_by(BaselineItem.project_id)
        ).tuples()
    }

    last_activity_stats: dict[str | None, datetime] = {
        project_id: created_at
        for project_id, created_at in db.execute(
            select(AuditEvent.project_id, func.max(AuditEvent.created_at))
            .where(
                AuditEvent.project_id.in_(project_ids_sql),
                ~AuditEvent.event_type.like("admin.%"),
                ~AuditEvent.event_type.like("auth.%"),
            )
            .group_by(AuditEvent.project_id)
        ).tuples()
    }

    project_rows = list(
        db.execute(
            select(Project, User.display_name, Client.name, Client.id)
            .join(User, User.id == Project.owner_id)
            .outerjoin(ProjectPlan, ProjectPlan.project_id == Project.id)
            .outerjoin(Client, Client.id == ProjectPlan.client_id)
            .where(Project.id.in_(project_ids_sql))
            .order_by(Project.name, Project.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    next_milestones: dict[str, Milestone] = {}
    milestone_rows = db.scalars(
        select(Milestone)
        .where(
            Milestone.project_id.in_(project_ids_sql),
            Milestone.archived.is_(False),
            Milestone.status != "completed",
            Milestone.due_date.is_not(None),
        )
        .order_by(Milestone.due_date, Milestone.id)
    )
    for milestone in milestone_rows:
        next_milestones.setdefault(milestone.project_id, milestone)

    projects: list[ManagementProjectRow] = []
    attention_project_count = 0
    for project, lead_name, client_name, client_id in project_rows:
        task_stats_for_project = task_stats.get(project.id, {})
        overdue_tasks = int(task_stats_for_project.get("overdue", 0))
        open_risks = int(risk_stats.get(project.id, 0))
        pending_decisions = int(change_stats.get(project.id, 0))
        evidence_gaps = int(evidence_gap_stats.get(project.id, 0))
        next_milestone = next_milestones.get(project.id)
        projects.append(
            ManagementProjectRow(
                id=project.id,
                name=project.name,
                client_name=client_name,
                client_id=client_id,
                lead_id=project.owner_id,
                lead_name=lead_name,
                status=project.status,
                next_milestone_title=next_milestone.title if next_milestone else None,
                next_milestone_due=next_milestone.due_date if next_milestone else None,
                overdue_tasks=overdue_tasks,
                open_risks=open_risks,
                pending_decisions=pending_decisions,
                evidence_gaps=evidence_gaps,
                last_activity=last_activity_stats.get(project.id),
                href=f"/projects/{project.id}",
            )
        )

    totals = {
        "overdue_milestones": sum(int(value) for value in milestone_stats.values()),
        "overdue_tasks": sum(int(value["overdue"]) for value in task_stats.values()),
        "unassigned_important_tasks": sum(
            int(value["unassigned_important"]) for value in task_stats.values()
        ),
        "unresolved_risks": sum(int(value) for value in risk_stats.values()),
        "pending_change_reviews": sum(int(value) for value in change_stats.values()),
        "pending_requirement_approvals": sum(int(value) for value in requirement_stats.values()),
        "recovery_proposals_awaiting_decision": sum(
            int(value) for value in recovery_stats.values()
        ),
        "evidence_links_awaiting_review": sum(int(value) for value in evidence_stats.values()),
        "requirements_without_accepted_evidence": sum(
            int(value) for value in evidence_gap_stats.values()
        ),
    }
    active_projects = (
        db.scalar(
            select(func.count()).where(
                Project.id.in_(project_ids_sql),
                Project.status == "active",
            )
        )
        or 0
    )
    attention_project_count = sum(
        1
        for scoped_project_id in project_ids
        if any(
            (
                task_stats.get(scoped_project_id, {}).get("overdue", 0),
                milestone_stats.get(scoped_project_id, 0),
                risk_stats.get(scoped_project_id, 0),
                change_stats.get(scoped_project_id, 0),
                requirement_stats.get(scoped_project_id, 0),
                evidence_stats.get(scoped_project_id, 0),
                recovery_stats.get(scoped_project_id, 0),
                evidence_gap_stats.get(scoped_project_id, 0),
            )
        )
    )
    project_names: dict[str, str] = {
        project_id: name
        for project_id, name in db.execute(
            select(Project.id, Project.name).where(Project.id.in_(project_ids_sql))
        ).tuples()
    }
    action_items = _action_items(db, project_ids, project_names)
    assignments, team = _team_and_assignments(
        db,
        project_ids,
        project_names,
        member_id=member_id,
    )
    activity = _activity_items(
        db,
        project_ids,
        project_names,
        date_from=date_from,
        date_to=date_to,
    )

    return ManagementDashboardOut(
        metrics=PortfolioMetrics(
            total_projects=total_projects,
            active_projects=int(active_projects),
            projects_requiring_attention=attention_project_count,
            **totals,
        ),
        filter_options=filter_options,
        projects=projects,
        actions=action_items,
        team=team,
        assignments=assignments,
        activity=activity,
        total_projects=total_projects,
        page=page,
        page_size=page_size,
        project_count=len(projects),
    )


def _action_items(
    db: Session, project_ids: list[str], project_names: dict[str, str]
) -> list[ManagementActionItem]:
    today = date.today()
    actions: list[ManagementActionItem] = []
    requirement_rows = db.execute(
        select(RequirementVersion, Project)
        .join(Project, Project.id == RequirementVersion.project_id)
        .where(
            RequirementVersion.project_id.in_(project_ids),
            RequirementVersion.status == "draft",
        )
        .order_by(RequirementVersion.created_at.desc(), RequirementVersion.id)
        .limit(40)
    )
    actions.extend(
        ManagementActionItem(
            id=row.id,
            project_id=project.id,
            project_name=project.name,
            kind="Requirement approval",
            title=row.title,
            status=row.status,
            href=f"/projects/{project.id}/requirements",
            created_at=row.created_at,
        )
        for row, project in requirement_rows
    )
    for finding, project in db.execute(
        select(Finding, Project)
        .join(Project, Project.id == Finding.project_id)
        .where(Finding.project_id.in_(project_ids), Finding.review_status == "pending")
        .order_by(Finding.id)
        .limit(40)
    ):
        kind = (
            "Unresolved requirement conflict"
            if finding.classification == "CONFLICT"
            else "Client change decision"
        )
        actions.append(
            ManagementActionItem(
                id=finding.id,
                project_id=project.id,
                project_name=project.name,
                kind=kind,
                title=finding.summary,
                status=finding.review_status,
                href=f"/projects/{project.id}/analysis#findings",
            )
        )
    for link, artifact, project in db.execute(
        select(ArtifactLink, DeliveryArtifact, Project)
        .join(DeliveryArtifact, DeliveryArtifact.id == ArtifactLink.artifact_id)
        .join(Project, Project.id == ArtifactLink.project_id)
        .where(
            ArtifactLink.project_id.in_(project_ids),
            ArtifactLink.review_status == "proposed",
        )
        .order_by(ArtifactLink.id)
        .limit(40)
    ):
        actions.append(
            ManagementActionItem(
                id=link.id,
                project_id=project.id,
                project_name=project.name,
                kind="Evidence review",
                title=artifact.title,
                status=link.review_status,
                href=f"/projects/{project.id}/evidence#traceability",
            )
        )
    for plan, project in db.execute(
        select(RecoveryPlan, Project)
        .join(Project, Project.id == RecoveryPlan.project_id)
        .where(
            RecoveryPlan.project_id.in_(project_ids),
            RecoveryPlan.status == "draft",
        )
        .order_by(RecoveryPlan.created_at.desc(), RecoveryPlan.id)
        .limit(40)
    ):
        actions.append(
            ManagementActionItem(
                id=plan.id,
                project_id=project.id,
                project_name=project.name,
                kind="Recovery proposal decision",
                title=plan.title,
                status=plan.status,
                href=f"/projects/{project.id}/recovery",
                created_at=plan.created_at,
            )
        )
    for task, project in db.execute(
        select(DeliveryArtifact, Project)
        .join(Project, Project.id == DeliveryArtifact.project_id)
        .join(TaskPlan, TaskPlan.artifact_id == DeliveryArtifact.id)
        .where(
            TaskPlan.project_id.in_(project_ids),
            TaskPlan.archived.is_(False),
            TaskPlan.assigned_to.is_(None),
            TaskPlan.priority.in_(("high", "urgent")),
            func.lower(DeliveryArtifact.status).not_in(ACTIVE_TASK_STATUSES),
        )
        .order_by(TaskPlan.due_date.asc().nulls_last(), DeliveryArtifact.id)
        .limit(20)
    ):
        actions.append(
            ManagementActionItem(
                id=task.id,
                project_id=project.id,
                project_name=project.name,
                kind="Unassigned important task",
                title=task.title,
                status=task.status,
                href=f"/projects/{project.id}/tasks",
                created_at=task.updated_at,
            )
        )
    for milestone, project in db.execute(
        select(Milestone, Project)
        .join(Project, Project.id == Milestone.project_id)
        .where(
            Milestone.project_id.in_(project_ids),
            Milestone.archived.is_(False),
            Milestone.status != "completed",
            Milestone.due_date < today,
        )
        .order_by(Milestone.due_date, Milestone.id)
        .limit(20)
    ):
        actions.append(
            ManagementActionItem(
                id=milestone.id,
                project_id=project.id,
                project_name=project.name,
                kind="Overdue milestone",
                title=milestone.title,
                status=milestone.status,
                href=f"/projects/{project.id}/tasks",
            )
        )
    for task, project in db.execute(
        select(DeliveryArtifact, Project)
        .join(Project, Project.id == DeliveryArtifact.project_id)
        .join(
            TaskPlan,
            and_(
                TaskPlan.artifact_id == DeliveryArtifact.id,
                TaskPlan.project_id == DeliveryArtifact.project_id,
            ),
        )
        .where(
            TaskPlan.project_id.in_(project_ids),
            TaskPlan.archived.is_(False),
            TaskPlan.due_date < today,
            DeliveryArtifact.kind == "task",
            func.lower(DeliveryArtifact.status).not_in(ACTIVE_TASK_STATUSES),
        )
        .order_by(TaskPlan.due_date, DeliveryArtifact.id)
        .limit(30)
    ):
        actions.append(
            ManagementActionItem(
                id=task.id,
                project_id=project.id,
                project_name=project.name,
                kind="Overdue task",
                title=task.title,
                status=task.status,
                href=f"/projects/{project.id}/tasks",
                created_at=task.updated_at,
            )
        )

    latest_baselines = (
        select(
            Baseline.project_id.label("project_id"),
            func.max(Baseline.number).label("number"),
        )
        .where(Baseline.project_id.in_(project_ids))
        .group_by(Baseline.project_id)
        .subquery()
    )
    missing_evidence = (
        select(BaselineItem, RequirementVersion, Project)
        .join(
            Baseline,
            and_(
                Baseline.id == BaselineItem.baseline_id,
                Baseline.project_id == BaselineItem.project_id,
            ),
        )
        .join(
            latest_baselines,
            and_(
                latest_baselines.c.project_id == Baseline.project_id,
                latest_baselines.c.number == Baseline.number,
            ),
        )
        .join(Project, Project.id == BaselineItem.project_id)
        .join(
            RequirementVersion,
            and_(
                RequirementVersion.id == BaselineItem.requirement_version_id,
                RequirementVersion.project_id == BaselineItem.project_id,
            ),
        )
        .where(
            ~exists(
                select(ArtifactLink.id)
                .join(
                    DeliveryArtifact,
                    and_(
                        DeliveryArtifact.project_id == ArtifactLink.project_id,
                        DeliveryArtifact.id == ArtifactLink.artifact_id,
                    ),
                )
                .where(
                    ArtifactLink.project_id == BaselineItem.project_id,
                    ArtifactLink.requirement_version_id == BaselineItem.requirement_version_id,
                    ArtifactLink.review_status == "accepted",
                    ArtifactLink.artifact_revision == DeliveryArtifact.revision,
                    current_artifact_clause(),
                )
            )
        )
        .limit(30)
    )
    for baseline_item, requirement_version, project in db.execute(missing_evidence):
        actions.append(
            ManagementActionItem(
                id=baseline_item.requirement_version_id,
                project_id=project.id,
                project_name=project.name,
                kind="Requirement lacks accepted evidence",
                title=requirement_version.title,
                status="missing accepted evidence",
                href=f"/projects/{project.id}/evidence",
            )
        )
    for operation in db.scalars(
        select(Operation)
        .where(
            Operation.status == "failed",
            Operation.created_at >= datetime.now(UTC) - timedelta(days=7),
            or_(
                Operation.project_id.in_(project_ids),
                Operation.kind == "management_assistant",
            ),
        )
        .order_by(Operation.created_at.desc(), Operation.id)
        .limit(20)
    ):
        operation_projects = operation.payload.get("project_ids", [])
        linked_project_id = operation.project_id
        if linked_project_id not in project_names and isinstance(operation_projects, list):
            linked_project_id = next(
                (
                    value
                    for value in operation_projects
                    if isinstance(value, str) and value in project_names
                ),
                None,
            )
        if linked_project_id not in project_names:
            continue
        actions.append(
            ManagementActionItem(
                id=operation.id,
                project_id=linked_project_id,
                project_name=project_names[linked_project_id],
                kind="AI operation failure",
                title=f"{operation.kind.replace('_', ' ')} failed",
                status=operation.status,
                href=(
                    "/assistant"
                    if operation.kind == "management_assistant"
                    else f"/projects/{linked_project_id}/ai-inspector"
                ),
                created_at=operation.created_at,
            )
        )
    actions.sort(
        key=lambda item: (
            item.created_at is None,
            item.created_at or datetime.min,
            item.kind,
            item.id,
        ),
        reverse=True,
    )
    return actions[:MAX_ACTIONS]


def _team_and_assignments(
    db: Session,
    project_ids: list[str],
    project_names: dict[str, str],
    *,
    member_id: str | None,
) -> tuple[list[TaskAssignmentRow], list[TeamMemberSummary]]:
    today = date.today()
    owner = aliased(User)
    task_query = (
        select(DeliveryArtifact, TaskPlan, Project.name, owner.display_name)
        .join(TaskPlan, TaskPlan.artifact_id == DeliveryArtifact.id)
        .join(Project, Project.id == TaskPlan.project_id)
        .outerjoin(owner, owner.id == TaskPlan.assigned_to)
        .where(
            TaskPlan.project_id.in_(project_ids),
            TaskPlan.archived.is_(False),
            DeliveryArtifact.kind == "task",
            func.lower(DeliveryArtifact.status).not_in(ACTIVE_TASK_STATUSES),
        )
    )
    if member_id:
        task_query = task_query.where(TaskPlan.assigned_to == member_id)
    task_rows = list(
        db.execute(
            task_query.order_by(
                TaskPlan.due_date.asc().nulls_last(),
                DeliveryArtifact.updated_at.desc(),
                DeliveryArtifact.id,
            ).limit(MAX_ASSIGNMENTS)
        )
    )
    assignments = []
    for artifact, plan, project_name, owner_name in task_rows:
        blocked = artifact.status.casefold() in BLOCKED_TASK_STATUSES
        assignments.append(
            TaskAssignmentRow(
                task_id=artifact.id,
                project_id=plan.project_id,
                project_name=project_name,
                title=artifact.title,
                owner_id=plan.assigned_to,
                owner_name=owner_name,
                status=artifact.status,
                priority=plan.priority,
                due_date=plan.due_date,
                overdue=bool(plan.due_date and plan.due_date < today),
                blocked=blocked,
                updated_at=artifact.updated_at,
                href=f"/projects/{plan.project_id}/tasks",
            )
        )
    member_projects: dict[str, int] = {
        user_id: int(project_count)
        for user_id, project_count in db.execute(
            select(Member.user_id, func.count(func.distinct(Member.project_id)))
            .where(Member.project_id.in_(project_ids))
            .group_by(Member.user_id)
        ).tuples()
    }
    active_task = func.lower(DeliveryArtifact.status).not_in(ACTIVE_TASK_STATUSES)
    task_counts = db.execute(
        select(
            TaskPlan.assigned_to,
            owner.display_name,
            func.sum(case((active_task, 1), else_=0)).label("active_tasks"),
            func.sum(
                case(
                    (
                        and_(TaskPlan.due_date < today, active_task),
                        1,
                    ),
                    else_=0,
                )
            ).label("overdue_tasks"),
            func.sum(
                case(
                    (
                        and_(
                            active_task,
                            func.lower(DeliveryArtifact.status).in_(BLOCKED_TASK_STATUSES),
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("blocked_tasks"),
        )
        .join(TaskPlan, TaskPlan.artifact_id == DeliveryArtifact.id)
        .join(owner, owner.id == TaskPlan.assigned_to)
        .where(
            TaskPlan.project_id.in_(project_ids),
            TaskPlan.archived.is_(False),
            DeliveryArtifact.kind == "task",
            TaskPlan.assigned_to.is_not(None),
        )
        .group_by(TaskPlan.assigned_to, owner.display_name)
        .order_by(owner.display_name)
        .limit(200)
    )
    team = [
        TeamMemberSummary(
            user_id=row[0],
            display_name=row[1],
            project_count=int(member_projects.get(row[0], 0)),
            assigned_active_tasks=int(row[2] or 0),
            overdue_tasks=int(row[3] or 0),
            blocked_tasks=int(row[4] or 0),
        )
        for row in task_counts
    ]
    return assignments, team


def _activity_items(
    db: Session,
    project_ids: list[str],
    project_names: dict[str, str],
    *,
    date_from: date | None,
    date_to: date | None,
) -> list[ManagementActivityItem]:
    query = (
        select(AuditEvent, User.display_name)
        .join(User, User.id == AuditEvent.actor_id)
        .where(
            AuditEvent.project_id.in_(project_ids),
            ~AuditEvent.event_type.like("auth.%"),
            ~AuditEvent.event_type.like("management_assistant.%"),
        )
    )
    if date_from:
        query = query.where(
            AuditEvent.created_at >= datetime.combine(date_from, datetime.min.time())
        )
    if date_to:
        query = query.where(
            AuditEvent.created_at
            < datetime.combine(date_to + timedelta(days=1), datetime.min.time())
        )
    return [
        ManagementActivityItem(
            id=event.id,
            project_id=event.project_id,
            project_name=project_names[event.project_id],
            actor_name=actor,
            event_type=event.event_type,
            created_at=event.created_at,
            href=f"/projects/{event.project_id}/activity",
        )
        for event, actor in db.execute(
            query.order_by(AuditEvent.created_at.desc(), AuditEvent.id).limit(MAX_ACTIVITY)
        )
        if event.project_id in project_names
    ]
