from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import Member, Project, User
from app.schemas import ProjectOut
from app.security import Principal, audit


def project_output(
    db: Session, project: Project, role: str, member_count: int | None = None
) -> ProjectOut:
    if member_count is None:
        member_count = (
            db.scalar(
                select(func.count()).select_from(Member).where(Member.project_id == project.id)
            )
            or 0
        )
    return ProjectOut(
        id=project.id,
        owner_id=project.owner_id,
        name=project.name,
        description=project.description,
        status=project.status,
        revision=project.revision,
        external_ai_consent=project.external_ai_consent,
        created_at=project.created_at,
        role=role,
        member_count=member_count,
    )


def read_project(db: Session, auth: Principal, project_id: str) -> ProjectOut:
    member_counts = (
        select(Member.project_id, func.count().label("member_count"))
        .where(Member.project_id == project_id)
        .group_by(Member.project_id)
        .subquery()
    )
    row = db.execute(
        select(Project, Member.role, func.coalesce(member_counts.c.member_count, 0))
        .outerjoin(
            Member,
            and_(Member.project_id == Project.id, Member.user_id == auth.user.id),
        )
        .outerjoin(member_counts, member_counts.c.project_id == Project.id)
        .where(Project.id == project_id, Project.deleted_at.is_(None))
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Project not found")
    project, role, member_count = row
    if role is None and not auth.user.is_admin:
        raise HTTPException(404, "Project not found")
    if role is None:
        audit(db, auth.user, "admin.project_access", project_id, project_id)
        db.commit()
    return project_output(db, project, role or "admin", int(member_count))


def lock_project(db: Session, project_id: str) -> Project:
    project = db.scalar(select(Project).where(Project.id == project_id).with_for_update())
    if not project:
        raise HTTPException(404, "Project not found")
    return project


def protect_last_lead(db: Session, member: Member) -> None:
    if member.role != "lead":
        return
    active_leads = db.scalar(
        select(func.count())
        .select_from(Member)
        .join(User)
        .where(
            Member.project_id == member.project_id, Member.role == "lead", User.is_active.is_(True)
        )
    )
    user = db.get(User, member.user_id)
    if user and user.is_active and (active_leads or 0) <= 1:
        raise HTTPException(409, "Assign another active lead before removing this lead")
