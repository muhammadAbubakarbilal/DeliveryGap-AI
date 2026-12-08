from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.domains.notifications.notification_schemas import NotificationOut, NotificationPage
from app.models import Member, Notification, Project, now
from app.security import DB, Auth

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


def visible_ids(db: Session, auth: Auth):
    statement = (
        select(Notification.id)
        .outerjoin(Project, Project.id == Notification.project_id)
        .outerjoin(
            Member,
            and_(
                Member.project_id == Notification.project_id,
                Member.user_id == auth.user.id,
            ),
        )
        .where(Notification.user_id == auth.user.id)
    )
    project_access = (
        Project.deleted_at.is_(None)
        if auth.user.is_admin
        else and_(Project.deleted_at.is_(None), Member.user_id.is_not(None))
    )
    return statement.where(
        or_(Notification.project_id.is_(None), project_access)
    )


def notification_output(row: Notification, project_name: str | None) -> NotificationOut:
    return NotificationOut(
        id=row.id,
        category=row.category,
        title=row.title,
        message=row.message,
        href=row.href,
        project_name=project_name,
        created_at=row.created_at,
        read_at=row.read_at,
        dismissed_at=row.dismissed_at,
    )


def load_notification(db: Session, auth: Auth, notification_id: str):
    row = db.execute(
        select(Notification, Project.name)
        .outerjoin(Project, Project.id == Notification.project_id)
        .where(
            Notification.id == notification_id,
            Notification.id.in_(visible_ids(db, auth)),
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Notification not found")
    return row


@router.get("", response_model=NotificationPage)
def list_notifications(
    auth: Auth,
    db: DB,
    folder: Annotated[Literal["inbox", "dismissed"], Query()] = "inbox",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> NotificationPage:
    visible = visible_ids(db, auth)
    in_folder = (
        Notification.dismissed_at.is_(None)
        if folder == "inbox"
        else Notification.dismissed_at.is_not(None)
    )
    total = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.id.in_(visible),
            in_folder,
        )
    ) or 0
    unread_count = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.id.in_(visible),
            Notification.dismissed_at.is_(None),
            Notification.read_at.is_(None),
        )
    ) or 0
    rows = db.execute(
        select(Notification, Project.name)
        .outerjoin(Project, Project.id == Notification.project_id)
        .where(Notification.id.in_(visible), in_folder)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return NotificationPage(
        items=[notification_output(row, project_name) for row, project_name in rows],
        total=total,
        unread_count=unread_count,
        page=page,
        page_size=page_size,
    )


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: str, auth: Auth, db: DB) -> NotificationOut:
    row, project_name = load_notification(db, auth, notification_id)
    if row.read_at is None:
        row.read_at = now()
        db.commit()
    return notification_output(row, project_name)


@router.post("/{notification_id}/unread", response_model=NotificationOut)
def mark_unread(notification_id: str, auth: Auth, db: DB) -> NotificationOut:
    row, project_name = load_notification(db, auth, notification_id)
    if row.read_at is not None:
        row.read_at = None
        db.commit()
    return notification_output(row, project_name)


@router.post("/{notification_id}/dismiss", response_model=NotificationOut)
def dismiss(notification_id: str, auth: Auth, db: DB) -> NotificationOut:
    row, project_name = load_notification(db, auth, notification_id)
    if row.dismissed_at is None:
        row.dismissed_at = now()
        row.read_at = row.read_at or row.dismissed_at
        db.commit()
    return notification_output(row, project_name)


@router.post("/{notification_id}/restore", response_model=NotificationOut)
def restore(notification_id: str, auth: Auth, db: DB) -> NotificationOut:
    row, project_name = load_notification(db, auth, notification_id)
    if row.dismissed_at is not None:
        row.dismissed_at = None
        db.commit()
    return notification_output(row, project_name)
