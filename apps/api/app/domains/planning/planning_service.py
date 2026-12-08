from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.commands import lock_write, remember, replay, request_hash
from app.domains.integrations.integration_access import current_artifact_clause
from app.evidence_models import ArtifactRevision, DeliveryArtifact
from app.domains.evidence.evidence_schemas import ArtifactOut
from app.models import Member, User, new_id, now
from app.planning_models import (
    Client,
    ClientLifecycleCommand,
    Milestone,
    ProjectPlan,
    TaskPlan,
)
from app.domains.planning.planning_schemas import (
    ArchiveUpdate,
    ClientInput,
    ClientOut,
    ClientUpdate,
    MilestoneInput,
    MilestoneOut,
    ProjectPlanInput,
    ProjectPlanOut,
    TaskInput,
    TaskNameOut,
    TaskOut,
)
from app.security import Principal, audit, project_access, require_admin


def clients(db: Session, auth: Principal, page: int = 1, status: str = "active") -> list[ClientOut]:
    if status not in {"active", "archived", "all"}:
        raise HTTPException(422, "Client status must be active, archived, or all")
    if status != "active":
        require_admin(auth)
    query = select(Client)
    if status != "all":
        query = query.where(Client.archived.is_(status == "archived"))
    if not auth.user.is_admin:
        query = query.where(
            Client.id.in_(
                select(ProjectPlan.client_id)
                .join(Member, Member.project_id == ProjectPlan.project_id)
                .where(Member.user_id == auth.user.id)
            )
        )
    return [
        ClientOut.model_validate(row)
        for row in db.scalars(
            query.order_by(Client.name, Client.id).offset((page - 1) * 50).limit(50)
        )
    ]


def save_client(
    db: Session, auth: Principal, body: ClientInput, key: str, client_id: str | None = None
) -> ClientOut:
    require_admin(auth)
    if client_id:
        row = db.scalar(select(Client).where(Client.id == client_id).with_for_update())
        if row is None:
            raise HTTPException(404, "Client not found")
        if not isinstance(body, ClientUpdate) or row.revision != body.revision:
            raise HTTPException(409, "Client changed. Refresh before saving.")
        row.name, row.contact_email, row.notes = body.name, str(body.contact_email), body.notes
        row.revision += 1
    else:
        # Serialize retries by actor, including the first request.
        db.scalar(select(User).where(User.id == auth.user.id).with_for_update())
        previous = db.scalar(
            select(Client).where(Client.created_by == auth.user.id, Client.request_key == key)
        )
        if previous:
            if previous.request_hash != request_hash(body):
                raise HTTPException(409, "Idempotency key used with different fields")
            return ClientOut.model_validate(previous)
        row = Client(
            **body.model_dump(),
            created_by=auth.user.id,
            request_key=key,
            request_hash=request_hash(body),
        )
        db.add(row)
    db.flush()
    audit(db, auth.user, "client.updated" if client_id else "client.created", row.id)
    db.commit()
    return ClientOut.model_validate(row)


def archive_client(
    db: Session, auth: Principal, client_id: str, body: ArchiveUpdate, key: str
) -> ClientOut:
    require_admin(auth)
    db.scalar(select(User).where(User.id == auth.user.id).with_for_update())
    previous = db.get(ClientLifecycleCommand, (auth.user.id, client_id, key))
    if previous:
        if previous.request_hash != request_hash(body):
            raise HTTPException(409, "Idempotency key used with different fields")
        return ClientOut.model_validate(previous.response)
    row = db.scalar(select(Client).where(Client.id == client_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Client not found")
    if row.revision != body.revision:
        raise HTTPException(409, "Client changed. Refresh before updating its status.")
    if row.archived != body.archived:
        row.archived = body.archived
        row.revision += 1
        audit(
            db,
            auth.user,
            "client.archived" if body.archived else "client.restored",
            row.id,
        )
    result = ClientOut.model_validate(row)
    db.add(
        ClientLifecycleCommand(
            actor_id=auth.user.id,
            request_key=key,
            client_id=row.id,
            request_hash=request_hash(body),
            response=result.model_dump(mode="json"),
        )
    )
    db.commit()
    return result


def project_plan(db: Session, auth: Principal, project_id: str) -> ProjectPlanOut:
    project_access(db, auth, project_id)
    row = db.get(ProjectPlan, project_id)
    return ProjectPlanOut.model_validate(row) if row else ProjectPlanOut(project_id=project_id)


def save_plan(
    db: Session, auth: Principal, project_id: str, body: ProjectPlanInput
) -> ProjectPlanOut:
    lock_write(db, auth, project_id, lead=True)
    row = db.get(ProjectPlan, project_id)
    if (row.revision if row else 0) != body.revision:
        raise HTTPException(409, "Project plan changed. Refresh before saving.")
    if body.client_id != (row.client_id if row else None):
        # Client association crosses project boundaries; only workspace admins assign it.
        require_admin(auth)
        if body.client_id is not None:
            client = db.get(Client, body.client_id)
            if client is None:
                raise HTTPException(422, "Client not found")
            if client.archived:
                raise HTTPException(409, "Restore this client before assigning it to a project")
    if row is None:
        row = ProjectPlan(project_id=project_id)
        db.add(row)
    row.client_id, row.start_date, row.target_date = (
        body.client_id,
        body.start_date,
        body.target_date,
    )
    row.budget_amount = body.budget_amount
    row.internal_hourly_cost = body.internal_hourly_cost
    row.billing_hourly_rate = body.billing_hourly_rate
    row.approved_change_fees = body.approved_change_fees
    row.revision = body.revision + 1
    audit(db, auth.user, "project.plan_updated", project_id, project_id)
    db.commit()
    return ProjectPlanOut.model_validate(row)


def milestones(
    db: Session, auth: Principal, project_id: str, view: str = "all"
) -> list[MilestoneOut]:
    if view not in {"active", "completed", "archived", "all"}:
        raise HTTPException(422, "Milestone view must be active, completed, archived, or all")
    project_access(db, auth, project_id)
    query = select(Milestone).where(Milestone.project_id == project_id)
    if view == "active":
        query = query.where(Milestone.archived.is_(False), Milestone.status != "completed")
    elif view == "completed":
        query = query.where(Milestone.archived.is_(False), Milestone.status == "completed")
    elif view == "archived":
        query = query.where(Milestone.archived.is_(True))
    results = [
        MilestoneOut.model_validate(row)
        for row in db.scalars(query.order_by(Milestone.due_date, Milestone.id).limit(200))
    ]
    counts = {
        identifier: (total, done)
        for identifier, total, done in db.execute(
            select(
                TaskPlan.milestone_id,
                func.count(),
                func.sum(case((DeliveryArtifact.status == "done", 1), else_=0)),
            )
            .join(DeliveryArtifact, DeliveryArtifact.id == TaskPlan.artifact_id)
            .where(
                TaskPlan.project_id == project_id,
                TaskPlan.archived.is_(False),
                DeliveryArtifact.project_id == project_id,
            )
            .group_by(TaskPlan.milestone_id)
        )
    }
    for result in results:
        result.total_tasks, result.done_tasks = counts.get(result.id, (0, 0))
    return results


def save_milestone(
    db: Session,
    auth: Principal,
    project_id: str,
    body: MilestoneInput,
    key: str,
    milestone_id: str | None = None,
) -> MilestoneOut:
    lock_write(db, auth, project_id, lead=True)
    command = "milestone.save:" + (milestone_id or "new")
    previous = replay(db, auth, project_id, command, key, body)
    if previous:
        return MilestoneOut.model_validate(previous)
    row = (
        db.scalar(
            select(Milestone)
            .where(Milestone.id == milestone_id, Milestone.project_id == project_id)
            .with_for_update()
        )
        if milestone_id
        else None
    )
    if milestone_id and row is None:
        raise HTTPException(404, "Milestone not found")
    if row and row.archived:
        raise HTTPException(409, "Restore this milestone before editing it")
    if (row.revision if row else 0) != body.revision:
        raise HTTPException(409, "Milestone changed. Refresh before saving.")
    if row is None:
        row = Milestone(project_id=project_id)
        db.add(row)
    row.title, row.due_date, row.status, row.revision = (
        body.title,
        body.due_date,
        body.status,
        body.revision + 1,
    )
    db.flush()
    result = MilestoneOut.model_validate(row)
    remember(db, auth, project_id, command, key, body, result)
    audit(db, auth.user, "milestone.saved", row.id, project_id)
    db.commit()
    return result


def archive_milestone(
    db: Session,
    auth: Principal,
    project_id: str,
    milestone_id: str,
    body: ArchiveUpdate,
    key: str,
) -> MilestoneOut:
    lock_write(db, auth, project_id, lead=True)
    command = "milestone.archive:" + milestone_id
    previous = replay(db, auth, project_id, command, key, body)
    if previous:
        return MilestoneOut.model_validate(previous)
    row = db.scalar(
        select(Milestone)
        .where(Milestone.id == milestone_id, Milestone.project_id == project_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Milestone not found")
    if row.revision != body.revision:
        raise HTTPException(409, "Milestone changed. Refresh before updating its status.")
    changed = row.archived != body.archived
    row.archived = body.archived
    if changed:
        row.revision += 1
    db.flush()
    result = MilestoneOut.model_validate(row)
    remember(db, auth, project_id, command, key, body, result)
    if changed:
        audit(
            db,
            auth.user,
            "milestone.archived" if body.archived else "milestone.restored",
            row.id,
            project_id,
        )
    db.commit()
    return result


def task_output(artifact: DeliveryArtifact, plan: TaskPlan | None) -> TaskOut:
    return TaskOut(
        id=artifact.id,
        project_id=artifact.project_id,
        title=artifact.title,
        description=artifact.description,
        status=artifact.status,
        revision=artifact.revision,
        priority=plan.priority if plan else "medium",
        assigned_to=plan.assigned_to if plan else None,
        milestone_id=plan.milestone_id if plan else None,
        depends_on_id=plan.depends_on_id if plan else None,
        due_date=plan.due_date if plan else None,
        acceptance_criteria=plan.acceptance_criteria if plan else "",
        estimated_days=plan.estimated_days if plan else 1,
        archived=plan.archived if plan else False,
    )


def tasks(
    db: Session, auth: Principal, project_id: str, page: int = 1, view: str = "all"
) -> list[TaskOut]:
    if view not in {"active", "completed", "archived", "all"}:
        raise HTTPException(422, "Task view must be active, completed, archived, or all")
    project_access(db, auth, project_id)
    query = (
        select(DeliveryArtifact, TaskPlan)
        .outerjoin(TaskPlan, TaskPlan.artifact_id == DeliveryArtifact.id)
        .where(DeliveryArtifact.project_id == project_id, DeliveryArtifact.kind == "task")
    )
    if view == "active":
        query = query.where(
            DeliveryArtifact.status != "done",
            (TaskPlan.archived.is_(False) | (TaskPlan.artifact_id.is_(None))),
        )
    elif view == "completed":
        query = query.where(
            DeliveryArtifact.status == "done",
            (TaskPlan.archived.is_(False) | (TaskPlan.artifact_id.is_(None))),
        )
    elif view == "archived":
        query = query.where(TaskPlan.archived.is_(True))
    return [
        task_output(artifact, plan)
        for artifact, plan in db.execute(
            query.order_by(DeliveryArtifact.updated_at.desc(), DeliveryArtifact.id)
            .offset((page - 1) * 50)
            .limit(50)
        )
    ]


def task_names(
    db: Session, auth: Principal, project_id: str
) -> list[TaskNameOut]:
    """Return id, title, archived, and depends_on_id for every task in the project.

    Used by the dependency picker in the task-edit form. Much smaller payload
    than the full task list because description, acceptance_criteria, and all
    numeric fields are omitted.
    """
    project_access(db, auth, project_id)
    rows = db.execute(
        select(DeliveryArtifact.id, DeliveryArtifact.title, TaskPlan.archived, TaskPlan.depends_on_id)
        .outerjoin(TaskPlan, TaskPlan.artifact_id == DeliveryArtifact.id)
        .where(DeliveryArtifact.project_id == project_id, DeliveryArtifact.kind == "task")
        .order_by(DeliveryArtifact.updated_at.desc(), DeliveryArtifact.id)
        .limit(500)
    )
    return [
        TaskNameOut(
            id=row.id,
            title=row.title,
            archived=row.archived if row.archived is not None else False,
            depends_on_id=row.depends_on_id,
        )
        for row in rows
    ]


def save_task(
    db: Session,
    auth: Principal,
    project_id: str,
    body: TaskInput,
    key: str,
    task_id: str | None = None,
) -> TaskOut:
    lock_write(db, auth, project_id)
    command = "task.save:" + (task_id or "new")
    previous = replay(db, auth, project_id, command, key, body)
    if previous:
        return TaskOut.model_validate(previous)
    artifact = (
        db.scalar(
            select(DeliveryArtifact).where(
                DeliveryArtifact.id == task_id,
                DeliveryArtifact.project_id == project_id,
                DeliveryArtifact.kind == "task",
                current_artifact_clause(),
            )
        )
        if task_id
        else None
    )
    if task_id and artifact is None:
        raise HTTPException(404, "Task not found")
    if (artifact.revision if artifact else 0) != body.revision:
        raise HTTPException(409, "Task changed. Refresh before saving.")
    existing_plan = db.get(TaskPlan, artifact.id) if artifact else None
    old_assignee = existing_plan.assigned_to if existing_plan else None
    if existing_plan and existing_plan.archived:
        raise HTTPException(409, "Restore this task before editing it")
    if body.assigned_to and not db.scalar(
        select(Member)
        .join(User, User.id == Member.user_id)
        .where(
            Member.project_id == project_id,
            Member.user_id == body.assigned_to,
            Member.role.in_(["lead", "member"]),
            User.is_active.is_(True),
        )
    ):
        raise HTTPException(422, "Assign an active project contributor")
    if body.milestone_id:
        milestone = db.scalar(
            select(Milestone).where(
                Milestone.id == body.milestone_id, Milestone.project_id == project_id
            )
        )
        if milestone is None:
            raise HTTPException(422, "Milestone must belong to this project")
        if milestone.archived and body.milestone_id != (
            existing_plan.milestone_id if existing_plan else None
        ):
            raise HTTPException(409, "Restore this milestone before assigning it to a task")
    if body.depends_on_id:
        dependency = db.scalar(
            select(DeliveryArtifact).where(
                DeliveryArtifact.id == body.depends_on_id,
                DeliveryArtifact.project_id == project_id,
                DeliveryArtifact.kind == "task",
                current_artifact_clause(),
            )
        )
        if dependency is None:
            raise HTTPException(422, "Dependency must be a task in this project")
        dependency_plan = db.get(TaskPlan, dependency.id)
        if (
            dependency_plan
            and dependency_plan.archived
            and body.depends_on_id != (existing_plan.depends_on_id if existing_plan else None)
        ):
            raise HTTPException(409, "Restore this task before making it a dependency")
        visited = {task_id} if task_id else set()
        cursor: str | None = dependency.id
        while cursor:
            if cursor in visited:
                raise HTTPException(422, "Task dependency would create a cycle")
            visited.add(cursor)
            dependency_plan = db.get(TaskPlan, cursor)
            cursor = dependency_plan.depends_on_id if dependency_plan else None
    if artifact is None:
        identifier = new_id()
        artifact = DeliveryArtifact(
            id=identifier,
            project_id=project_id,
            provider="manual",
            kind="task",
            external_id=identifier,
        )
        db.add(artifact)
    artifact.title, artifact.description, artifact.status = (
        body.title,
        body.description,
        body.status,
    )
    artifact.revision, artifact.updated_at = body.revision + 1, now()
    db.flush()
    plan = db.get(TaskPlan, artifact.id)
    if plan is None:
        plan = TaskPlan(artifact_id=artifact.id, project_id=project_id)
        db.add(plan)
    for field in (
        "assigned_to",
        "milestone_id",
        "depends_on_id",
        "priority",
        "due_date",
        "acceptance_criteria",
        "estimated_days",
    ):
        setattr(plan, field, getattr(body, field))
    db.flush()
    result = task_output(artifact, plan)
    snapshot = ArtifactOut.model_validate(artifact).model_dump(mode="json")
    snapshot["planning"] = result.model_dump(mode="json")
    db.add(
        ArtifactRevision(
            artifact_id=artifact.id,
            revision=artifact.revision,
            project_id=project_id,
            actor_id=auth.user.id,
            snapshot=snapshot,
        )
    )
    remember(db, auth, project_id, command, key, body, result)
    audit(
        db,
        auth.user,
        "task.saved",
        artifact.id,
        project_id,
        revision=artifact.revision,
        assignment_changed=old_assignee != plan.assigned_to,
        assigned_to=plan.assigned_to,
        task_title=artifact.title,
    )
    db.commit()
    return result


def archive_task(
    db: Session,
    auth: Principal,
    project_id: str,
    task_id: str,
    body: ArchiveUpdate,
    key: str,
) -> TaskOut:
    lock_write(db, auth, project_id)
    command = "task.archive:" + task_id
    previous = replay(db, auth, project_id, command, key, body)
    if previous:
        return TaskOut.model_validate(previous)
    artifact = db.scalar(
        select(DeliveryArtifact)
        .where(
            DeliveryArtifact.id == task_id,
            DeliveryArtifact.project_id == project_id,
            DeliveryArtifact.kind == "task",
            current_artifact_clause(),
        )
        .with_for_update()
    )
    if artifact is None:
        raise HTTPException(404, "Task not found")
    if artifact.revision != body.revision:
        raise HTTPException(409, "Task changed. Refresh before updating its status.")
    plan = db.get(TaskPlan, artifact.id)
    if plan is None:
        if not body.archived:
            result = task_output(artifact, None)
            remember(db, auth, project_id, command, key, body, result)
            db.commit()
            return result
        plan = TaskPlan(artifact_id=artifact.id, project_id=project_id)
        db.add(plan)
    if plan.archived != body.archived:
        plan.archived = body.archived
        artifact.revision += 1
        artifact.updated_at = now()
        db.flush()
        snapshot = ArtifactOut.model_validate(artifact).model_dump(mode="json")
        result = task_output(artifact, plan)
        snapshot["planning"] = result.model_dump(mode="json")
        db.add(
            ArtifactRevision(
                artifact_id=artifact.id,
                revision=artifact.revision,
                project_id=project_id,
                actor_id=auth.user.id,
                snapshot=snapshot,
            )
        )
        audit(
            db,
            auth.user,
            "task.archived" if body.archived else "task.restored",
            artifact.id,
            project_id,
            revision=artifact.revision,
        )
    else:
        result = task_output(artifact, plan)
    remember(db, auth, project_id, command, key, body, result)
    db.commit()
    return result
