"""Create durable, role-scoped notifications from selected domain events."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Member, Notification, Project, User


def _queue(
    db: Session,
    recipient_ids: set[str],
    *,
    event_key: str,
    category: str,
    title: str,
    message: str,
    href: str,
    project_id: str | None = None,
    exclude_user_id: str | None = None,
) -> None:
    for recipient_id in recipient_ids:
        if recipient_id == exclude_user_id:
            continue
        values = {
            "user_id": recipient_id,
            "project_id": project_id,
            "event_key": event_key,
            "category": category,
            "title": title,
            "message": message,
            "href": href,
        }
        dialect = db.get_bind().dialect.name
        if dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        elif dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert
        else:
            exists = db.scalar(
                select(Notification.id).where(
                    Notification.user_id == recipient_id,
                    Notification.event_key == event_key,
                )
            )
            if exists is None:
                db.add(Notification(**values))
            continue
        statement = insert(Notification).values(**values).on_conflict_do_nothing(
            index_elements=["user_id", "event_key"]
        )
        db.execute(statement)


def _active_admin_ids(db: Session) -> set[str]:
    return set(
        db.scalars(select(User.id).where(User.is_admin.is_(True), User.is_active.is_(True)))
    )


def _reviewer_ids(db: Session, project_id: str, actor_id: str) -> set[str]:
    project = db.get(Project, project_id)
    if project is None or project.deleted_at is not None:
        return set()
    recipient_ids = _active_admin_ids(db)
    recipient_ids.update(
        db.scalars(
            select(Member.user_id)
            .join(User, User.id == Member.user_id)
            .where(
                Member.project_id == project_id,
                Member.role == "lead",
                User.is_active.is_(True),
            )
        )
    )
    recipient_ids.discard(actor_id)
    return recipient_ids


def notify_from_audit(
    db: Session,
    actor_id: str,
    event: str,
    target_id: str,
    project_id: str | None,
    details: dict[str, object],
) -> None:
    if event == "user.signup_requested":
        _queue(
            db,
            _active_admin_ids(db),
            event_key=f"{event}:{target_id}",
            category="account_request",
            title="Account approval requested",
            message="A new workspace account is waiting for review.",
            href="/admin/users",
        )
        return

    if event == "task.saved":
        assigned_to = details.get("assigned_to")
        if (
            project_id
            and details.get("assignment_changed") is True
            and isinstance(assigned_to, str)
        ):
            recipient = db.get(User, assigned_to)
            if recipient and recipient.is_active:
                task_title = details.get("task_title")
                task_description = (
                    task_title.strip() if isinstance(task_title, str) else "A delivery task"
                )
                _queue(
                    db,
                    {assigned_to},
                    event_key=f"{event}:{target_id}:{details.get('revision', '')}:{assigned_to}",
                    category="assigned_task",
                    title="A task was assigned to you",
                    message=task_description[:500],
                    href=f"/projects/{project_id}/tasks",
                    project_id=project_id,
                    exclude_user_id=actor_id,
                )
        return

    if not project_id:
        return

    operation_kind = details.get("kind")
    if event == "operation.failed" and (
        operation_kind == "integration_sync" or operation_kind == "import"
    ):
        is_import = operation_kind == "import"
        _queue(
            db,
            _reviewer_ids(db, project_id, actor_id),
            event_key=f"{event}:{target_id}",
            category="source_failure",
            title="Source import failed" if is_import else "Source synchronization failed",
            message="Check the project sources for details and retry when ready.",
            href=f"/projects/{project_id}/documents"
            if is_import
            else f"/projects/{project_id}/integrations",
            project_id=project_id,
        )
        return

    if event == "source.parse_failed":
        _queue(
            db,
            _reviewer_ids(db, project_id, actor_id),
            event_key=f"{event}:{target_id}",
            category="source_failure",
            title="Document processing failed",
            message="Check the document status for details and retry when ready.",
            href=f"/projects/{project_id}/documents",
            project_id=project_id,
        )
        return

    review_event = {
        "requirement.created": (
            "Requirement ready for review",
            "Review the proposed requirement before adding it to an approved baseline.",
            "requirements",
        ),
        "requirement.revised": (
            "Requirement revision ready for review",
            "Review the proposed changes before approving this requirement.",
            "requirements",
        ),
        "analysis.created": (
            "Change analysis ready for review",
            "Review the findings and supporting evidence before recording a decision.",
            "analysis",
        ),
        "analysis.manual_created": (
            "Change analysis ready for review",
            "Review the findings and supporting evidence before recording a decision.",
            "analysis",
        ),
        "analysis.completed": (
            "Change analysis ready for review",
            "Review the findings and supporting evidence before recording a decision.",
            "analysis",
        ),
        "artifact.linked": (
            "Evidence link ready for review",
            "Review the proposed evidence link before accepting it.",
            "evidence",
        ),
        "recovery.created": (
            "Recovery proposal ready for review",
            "Review the recovery proposal before approving any action.",
            "recovery",
        ),
    }
    review = review_event.get(event)
    if review is None or (
        event == "artifact.linked" and details.get("review_status") != "proposed"
    ):
        return

    title, message, path = review
    revision = details.get("version", "")
    _queue(
        db,
        _reviewer_ids(db, project_id, actor_id),
        event_key=f"{event}:{target_id}:{revision}",
        category="project_review",
        title=title,
        message=message,
        href=f"/projects/{project_id}/{path}",
        project_id=project_id,
    )
