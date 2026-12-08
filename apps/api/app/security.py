import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import AuditEvent, LoginSession, Member, Project, User

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))
COOKIE = "deliverygap_session"
DB = Annotated[Session, Depends(get_db)]


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_password(encoded: str, password: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


@dataclass
class Principal:
    user: User
    session: LoginSession


def authenticate(request: Request, db: DB) -> Principal:
    token = request.cookies.get(COOKIE, "")
    authenticated = db.execute(
        select(LoginSession, User)
        .join(User, User.id == LoginSession.user_id)
        .where(LoginSession.token_hash == token_hash(token))
    ).one_or_none()
    if not authenticated:
        raise HTTPException(401, "Authentication required")
    session, user = authenticated
    if session.revoked_at or aware(session.expires_at) <= datetime.now(UTC):
        raise HTTPException(401, "Authentication required")
    if not user.is_active:
        raise HTTPException(401, "Authentication required")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(csrf, session.csrf_token):
            raise HTTPException(403, "Invalid CSRF token")
    return Principal(user, session)


Auth = Annotated[Principal, Depends(authenticate)]


def require_admin(principal: Principal) -> None:
    if not principal.user.is_admin:
        raise HTTPException(403, "Workspace administrator required")


def has_portfolio_assistant_access(user: User) -> bool:
    """Workspace-admin access is not portfolio-assistant authorization."""
    from app.config import get_settings

    allowlist = {
        email.strip().casefold()
        for email in get_settings().portfolio_admin_emails.split(",")
        if email.strip()
    }
    return user.is_active and user.is_admin and user.email.casefold() in allowlist


def require_portfolio_assistant_access(principal: Principal) -> None:
    if not has_portfolio_assistant_access(principal.user):
        raise HTTPException(403, "Portfolio assistant access is not enabled for this account")


def audit(
    db: Session,
    user: User,
    event: str,
    target: str,
    project_id: str | None = None,
    **details: object,
) -> None:
    db.add(
        AuditEvent(
            actor_id=user.id,
            project_id=project_id,
            event_type=event,
            target_id=target,
            details=details,
        )
    )
    from app.domains.notifications.notification_service import notify_from_audit

    notify_from_audit(db, user.id, event, target, project_id, details)


def project_access(
    db: Session, principal: Principal, project_id: str, write: bool = False
) -> tuple[Project, str]:
    row = db.execute(
        select(Project, Member)
        .outerjoin(
            Member,
            and_(Member.project_id == Project.id, Member.user_id == principal.user.id),
        )
        .where(Project.id == project_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Project not found")
    project, member = row
    if project.deleted_at is not None or (not member and not principal.user.is_admin):
        raise HTTPException(404, "Project not found")
    if not member:
        audit(db, principal.user, "admin.project_access", project_id, project_id)
        db.commit()
    role = member.role if member else "admin"
    if write and role not in {"lead", "admin"} and not principal.user.is_admin:
        raise HTTPException(403, "Project lead required")
    return project, role
