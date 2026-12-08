import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, cast

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, Request, Response
from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from app.commands import lock_write
from app.config import get_settings
from app.domains.projects.project_creation import create_project as create_project_command
from app.models import LoginSession, LoginThrottle, Member, Project, User
from app.schemas import (
    ExternalAIConsentUpdate,
    LoginInput,
    MemberInput,
    MemberOut,
    MemberUpdate,
    PasswordReset,
    PasswordResetConfirm,
    PasswordResetRequest,
    ProjectCreate,
    ProjectDelete,
    ProjectOut,
    ProjectOwnerUpdate,
    ProjectPage,
    ProjectUpdate,
    Role,
    SessionOut,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.security import (
    COOKIE,
    DB,
    DUMMY_HASH,
    Auth,
    audit,
    aware,
    has_portfolio_assistant_access,
    hasher,
    project_access,
    require_admin,
    token_hash,
    verify_password,
)
from app.services import lock_project, project_output, protect_last_lead, read_project

router = APIRouter(prefix="/api/v1")
logger = logging.getLogger("deliverygap.auth")


def session_output(db: Session, user: User, csrf_token: str) -> SessionOut:
    roles: list[Role] = []
    for role in db.scalars(
        select(Member.role).where(Member.user_id == user.id).distinct().order_by(Member.role)
    ):
        if role == "lead" or role == "member" or role == "reviewer":
            roles.append(cast(Role, role))
        else:
            raise RuntimeError("Unexpected project membership role in database")
    return SessionOut(
        user=UserOut.model_validate(user),
        csrf_token=csrf_token,
        portfolio_assistant_access=has_portfolio_assistant_access(user),
        project_roles=roles,
    )


@router.post("/auth/login", response_model=SessionOut)
def login(body: LoginInput, request: Request, response: Response, db: DB) -> SessionOut:
    # Per-account shared DB throttle. Unknown users follow the same password hash path.
    email = str(body.email).strip().lower()
    key = token_hash(email)
    current = datetime.now(UTC)
    # PostgreSQL ON CONFLICT makes first-attempt throttle creation safe under concurrency.
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert

        db.execute(
            insert(LoginThrottle)
            .values(key=key, attempts=0, window_start=current)
            .on_conflict_do_nothing(index_elements=["key"])
        )
    elif db.get(LoginThrottle, key) is None:
        db.add(LoginThrottle(key=key, attempts=0, window_start=current))
        db.flush()
    throttle = db.scalar(select(LoginThrottle).where(LoginThrottle.key == key).with_for_update())
    assert throttle is not None
    if current - aware(throttle.window_start) > timedelta(minutes=15):
        throttle.attempts = 0
        throttle.window_start = current
    if throttle.attempts >= 10:
        logger.warning(
            "auth_login_rate_limited request_id=%s",
            getattr(request.state, "request_id", "unknown"),
        )
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
    throttle.attempts += 1
    db.commit()
    user = db.scalar(select(User).where(User.email == email))
    valid = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if not user or not valid or not user.is_active:
        reason = (
            "account_not_found"
            if user is None
            else "invalid_password"
            if not valid
            else "account_inactive"
        )
        logger.warning(
            "auth_login_rejected request_id=%s reason=%s",
            getattr(request.state, "request_id", "unknown"),
            reason,
        )
        raise HTTPException(401, "Incorrect email or password")
    db.execute(
        update(LoginThrottle)
        .where(LoginThrottle.key == key)
        .values(attempts=0, window_start=current)
    )
    old = request.cookies.get(COOKIE)
    if old:
        db.execute(
            update(LoginSession)
            .where(LoginSession.token_hash == token_hash(old))
            .values(revoked_at=current)
        )
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    settings = get_settings()
    db.add(
        LoginSession(
            user_id=user.id,
            token_hash=token_hash(token),
            csrf_token=csrf,
            expires_at=current + timedelta(hours=settings.session_hours),
        )
    )
    audit(db, user, "auth.login", user.id)
    db.commit()
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=settings.session_hours * 3600,
    )
    return session_output(db, user, csrf)


@router.get("/auth/me", response_model=SessionOut)
def me(auth: Auth, db: DB) -> SessionOut:
    return session_output(db, auth.user, auth.session.csrf_token)


@router.post("/auth/signup", status_code=202)
def signup(body: UserCreate, request: Request, db: DB) -> dict[str, str]:
    from app.account_service import request_account

    request_account(db, body, request.client.host if request.client else "unknown")
    return {
        "message": (
            "Account request received. A super admin must enable your account "
            "before you can sign in."
        )
    }


@router.post("/auth/password-reset/request", status_code=202)
def request_password_reset(
    body: PasswordResetRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: DB,
) -> dict[str, str]:
    from app.account_service import deliver_password_reset_email, request_password_reset

    settings = get_settings()
    if not settings.password_reset_email_configured:
        raise HTTPException(
            503, "Password recovery is not configured. Contact the workspace administrator."
        )
    result = request_password_reset(
        db,
        str(body.email).strip().casefold(),
        request.client.host if request.client else "unknown",
    )
    if result is not None:
        background_tasks.add_task(deliver_password_reset_email, *result)
    return {
        "message": "If an active account matches that email, a password reset link will be sent."
    }


@router.post("/auth/password-reset/confirm", status_code=204)
def confirm_password_reset(body: PasswordResetConfirm, db: DB) -> None:
    from app.account_service import complete_password_reset

    complete_password_reset(db, body.token, body.password)


@router.post("/auth/logout", status_code=204)
def logout(auth: Auth, db: DB, response: Response) -> None:
    auth.session.revoked_at = datetime.now(UTC)
    audit(db, auth.user, "auth.logout", auth.user.id)
    db.commit()
    response.delete_cookie(
        COOKIE, path="/", secure=get_settings().cookie_secure, httponly=True, samesite="lax"
    )


@router.get("/admin/users", response_model=list[UserOut])
def users(auth: Auth, db: DB, page: Annotated[int, Query(ge=1)] = 1) -> list[User]:
    require_admin(auth)
    return list(db.scalars(select(User).order_by(User.email).offset((page - 1) * 25).limit(25)))


@router.post("/admin/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, auth: Auth, db: DB) -> User:
    require_admin(auth)
    if not body.display_name.strip():
        raise HTTPException(422, "Display name is required")
    user = User(
        email=str(body.email).strip().lower(),
        display_name=body.display_name.strip(),
        password_hash=hasher.hash(body.password),
    )
    db.add(user)
    db.flush()
    audit(db, auth.user, "user.created", user.id)
    db.commit()
    return user


@router.patch("/admin/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, auth: Auth, db: DB) -> User:
    require_admin(auth)
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.is_admin:
        raise HTTPException(409, "Workspace administrator accounts cannot be disabled here")
    if not body.is_active:
        memberships = list(
            db.scalars(select(Member).where(Member.user_id == user_id).order_by(Member.project_id))
        )
        for member in memberships:
            lock_project(db, member.project_id)
            protect_last_lead(db, member)
        db.execute(
            update(LoginSession)
            .where(LoginSession.user_id == user_id)
            .values(revoked_at=datetime.now(UTC))
        )
    user.is_active = body.is_active
    audit(db, auth.user, "user.status_changed", user.id, is_active=body.is_active)
    db.commit()
    return user


@router.post("/admin/users/{user_id}/password", status_code=204)
def reset_user_password(user_id: str, body: PasswordReset, auth: Auth, db: DB) -> None:
    from app.account_service import reset_password

    require_admin(auth)
    reset_password(db, auth.user, user_id, body.password)


@router.get("/projects", response_model=ProjectPage)
def projects(
    auth: Auth,
    db: DB,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    q: Annotated[str, Query(max_length=120)] = "",
    status: Annotated[str, Query(pattern="^(active|completed|archived|all)$")] = "all",
) -> ProjectPage:
    query = select(Project)
    query = query.where(Project.deleted_at.is_(None))
    if not auth.user.is_admin:
        query = query.join(Member).where(Member.user_id == auth.user.id)
    if q.strip():
        query = query.where(Project.name.icontains(q.strip(), autoescape=True))
    if status != "all":
        query = query.where(Project.status == status)
    project_page = (
        query.with_only_columns(
            Project.id.label("id"),
            Project.created_at.label("created_at"),
            func.count().over().label("total"),
        )
        .order_by(Project.created_at.desc(), Project.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .subquery()
    )
    member_counts = (
        select(Member.project_id, func.count().label("member_count"))
        .join(project_page, project_page.c.id == Member.project_id)
        .group_by(Member.project_id)
        .subquery()
    )
    items_query = (
        select(
            Project,
            Member.role,
            func.coalesce(member_counts.c.member_count, 0),
            project_page.c.total,
        )
        .join(project_page, project_page.c.id == Project.id)
        .outerjoin(
            Member,
            and_(Member.project_id == Project.id, Member.user_id == auth.user.id),
        )
        .outerjoin(member_counts, member_counts.c.project_id == Project.id)
        .order_by(project_page.c.created_at.desc(), project_page.c.id)
    )
    rows = list(db.execute(items_query))
    if rows:
        total = rows[0][3]
    elif page == 1:
        total = 0
    else:
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = []
    for project, role, member_count, _ in rows:
        items.append(project_output(db, project, role or "admin", int(member_count)))
    if auth.user.is_admin:
        audit(db, auth.user, "admin.projects_list", auth.user.id)
        db.commit()
    return ProjectPage(items=items, total=total, page=page, page_size=page_size)


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(
    body: ProjectCreate,
    auth: Auth,
    db: DB,
    idempotency_key: Annotated[
        str,
        Header(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9._:-]+$",
            description="Reuse for retries of project creation; changed fields return 409.",
        ),
    ],
) -> ProjectOut:
    return create_project_command(db, auth, body, idempotency_key)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, auth: Auth, db: DB) -> ProjectOut:
    return read_project(db, auth, project_id)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(
    project_id: str,
    body: ProjectDelete,
    auth: Auth,
    db: DB,
) -> None:
    project, _ = project_access(db, auth, project_id)
    if not auth.user.is_admin and project.owner_id != auth.user.id:
        raise HTTPException(403, "Workspace administrator or project owner required")
    project = lock_project(db, project_id)
    if project.deleted_at is not None:
        raise HTTPException(404, "Project not found")
    if project.revision != body.revision:
        raise HTTPException(409, "Project changed. Refresh before deleting.")
    if body.confirmation_name != project.name:
        raise HTTPException(422, "Confirmation name does not match this project")
    project.deleted_at = datetime.now(UTC)
    project.status = "archived"
    project.external_ai_consent = False
    project.revision += 1
    audit(
        db,
        auth.user,
        "project.deleted",
        project_id,
        project_id,
        confirmation_name=project.name,
    )
    db.commit()


@router.post("/projects/{project_id}/restore", response_model=ProjectOut)
def restore_project(project_id: str, auth: Auth, db: DB) -> ProjectOut:
    project = db.get(Project, project_id)
    if not project or project.deleted_at is None:
        raise HTTPException(404, "Project not found")
    if not auth.user.is_admin and project.owner_id != auth.user.id:
        raise HTTPException(403, "Workspace administrator or project owner required")
    member = db.get(Member, (project_id, auth.user.id))
    role = member.role if member else "admin"
    if not auth.user.is_admin and member is None:
        raise HTTPException(404, "Project not found")
    project = lock_project(db, project_id)
    project.deleted_at = None
    project.status = "active"
    project.revision += 1
    audit(db, auth.user, "project.restored", project_id, project_id)
    db.commit()
    if auth.user.is_admin:
        _, role = project_access(db, auth, project_id)
    return project_output(db, project, role)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def edit_project(project_id: str, body: ProjectUpdate, auth: Auth, db: DB) -> ProjectOut:
    _, role = project_access(db, auth, project_id, write=True)
    previous_status = db.scalar(select(Project.status).where(Project.id == project_id))
    result = db.execute(
        update(Project)
        .where(Project.id == project_id, Project.revision == body.revision)
        .values(
            name=body.name,
            description=body.description,
            status=body.status if body.status is not None else Project.status,
            revision=Project.revision + 1,
        )
    )
    if result.rowcount != 1:  # type: ignore[attr-defined]
        raise HTTPException(409, "Project changed. Refresh before saving again.")
    audit(db, auth.user, "project.updated", project_id, project_id)
    if body.status is not None and previous_status != body.status:
        audit(
            db,
            auth.user,
            "project.lifecycle_changed",
            project_id,
            project_id,
            previous_status=previous_status,
            status=body.status,
        )
    db.commit()
    db.expire_all()
    return project_output(db, db.get_one(Project, project_id), role)


@router.patch("/projects/{project_id}/ai-consent", response_model=ProjectOut)
def update_external_ai_consent(
    project_id: str, body: ExternalAIConsentUpdate, auth: Auth, db: DB
) -> ProjectOut:
    project, role = project_access(db, auth, project_id, write=True)
    project = lock_project(db, project_id)
    if body.enabled and project.status != "active":
        raise HTTPException(409, "External AI processing can only be enabled for an active project")
    if project.external_ai_consent != body.enabled:
        project.external_ai_consent = body.enabled
        audit(
            db,
            auth.user,
            "project.external_ai_consent.changed",
            project.id,
            project.id,
            enabled=body.enabled,
        )
        db.commit()
    return project_output(db, project, role)


@router.patch("/projects/{project_id}/owner", response_model=ProjectOut)
def change_project_owner(
    project_id: str, body: ProjectOwnerUpdate, auth: Auth, db: DB
) -> ProjectOut:
    require_admin(auth)
    lock_write(db, auth, project_id, lead=True)
    project, role = project_access(db, auth, project_id, write=True)
    project = lock_project(db, project_id)
    if project.revision != body.revision:
        raise HTTPException(409, "Project changed. Refresh before saving.")
    member = db.get(Member, (project_id, body.owner_id))
    user = db.get(User, body.owner_id)
    if not member or member.role != "lead" or not user or not user.is_active:
        raise HTTPException(422, "Owner must be an active project lead")
    project.owner_id = body.owner_id
    project.revision += 1
    audit(db, auth.user, "project.owner_changed", project_id, project_id, owner_id=body.owner_id)
    db.commit()
    return project_output(db, project, role)


@router.get("/projects/{project_id}/members", response_model=list[MemberOut])
def members(project_id: str, auth: Auth, db: DB) -> list[MemberOut]:
    project_access(db, auth, project_id)
    rows = db.execute(
        select(Member, User)
        .join(User)
        .where(Member.project_id == project_id)
        .order_by(User.display_name)
    )
    return [
        MemberOut(
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=member.role,
            is_active=user.is_active,
        )
        for member, user in rows
    ]


@router.post("/projects/{project_id}/members", status_code=201, response_model=MemberOut)
def add_member(project_id: str, body: MemberInput, auth: Auth, db: DB) -> MemberOut:
    lock_write(db, auth, project_id, lead=True)
    lock_project(db, project_id)
    user = db.scalar(
        select(User).where(User.email == str(body.email).lower(), User.is_active.is_(True))
    )
    if not user:
        raise HTTPException(404, "No active workspace user with this email")
    if db.get(Member, (project_id, user.id)):
        raise HTTPException(409, "User already belongs to this project")
    db.add(Member(project_id=project_id, user_id=user.id, role=body.role))
    audit(db, auth.user, "member.added", user.id, project_id, role=body.role)
    db.commit()
    return MemberOut(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=body.role,
        is_active=user.is_active,
    )


@router.patch("/projects/{project_id}/members/{user_id}", status_code=204)
def change_member(project_id: str, user_id: str, body: MemberUpdate, auth: Auth, db: DB) -> None:
    lock_write(db, auth, project_id, lead=True)
    lock_project(db, project_id)
    member = db.get(Member, (project_id, user_id))
    if not member:
        raise HTTPException(404, "Member not found")
    if body.role != "lead":
        protect_last_lead(db, member)
    member.role = body.role
    audit(db, auth.user, "member.role_changed", user_id, project_id, role=body.role)
    db.commit()


@router.delete("/projects/{project_id}/members/{user_id}", status_code=204)
def remove_member(project_id: str, user_id: str, auth: Auth, db: DB) -> None:
    lock_write(db, auth, project_id, lead=True)
    lock_project(db, project_id)
    member = db.get(Member, (project_id, user_id))
    if not member:
        raise HTTPException(404, "Member not found")
    protect_last_lead(db, member)
    db.delete(member)
    audit(db, auth.user, "member.removed", user_id, project_id)
    db.commit()
