"""Password account onboarding and administrator credential recovery."""

import logging
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import urlencode

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session
from sqlalchemy.sql import Executable

from app.config import Settings, get_settings
from app.db.session import SessionLocal
from app.models import LoginSession, LoginThrottle, PasswordResetToken, User
from app.schemas import UserCreate
from app.security import audit, aware, hasher, token_hash

logger = logging.getLogger("deliverygap.auth")
PASSWORD_RESET_TTL = timedelta(minutes=30)
PASSWORD_RESET_WINDOW = timedelta(minutes=15)
PASSWORD_RESET_EMAIL_LIMIT = 3
PASSWORD_RESET_IP_LIMIT = 10


def request_account(db: Session, body: UserCreate, client_host: str) -> None:
    if not body.display_name.strip():
        raise HTTPException(422, "Display name is required")
    current = datetime.now(UTC)
    key = token_hash("signup:" + client_host)
    throttle = _ensure_throttle(db, key, current)
    assert throttle is not None
    if current - aware(throttle.window_start) > timedelta(minutes=15):
        throttle.attempts = 0
        throttle.window_start = current
    if throttle.attempts >= 5:
        raise HTTPException(429, "Too many account requests. Try again in 15 minutes.")
    throttle.attempts += 1
    db.commit()
    email = str(body.email).strip().lower()
    password_hash = hasher.hash(body.password)
    # Repeated requests must never overwrite an existing account or its password.
    if db.scalar(select(User.id).where(User.email == email)):
        return
    user = User(
        email=email,
        display_name=body.display_name.strip(),
        password_hash=password_hash,
        is_admin=False,
        is_active=False,
    )
    db.add(user)
    db.flush()
    audit(db, user, "user.signup_requested", user.id)
    db.commit()


def _ensure_throttle(db: Session, key: str, current: datetime) -> LoginThrottle:
    statement: Executable
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        statement = (
            pg_insert(LoginThrottle)
            .values(key=key, attempts=0, window_start=current)
            .on_conflict_do_nothing(index_elements=["key"])
        )
    else:
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert

        statement = (
            sqlite_insert(LoginThrottle)
            .values(key=key, attempts=0, window_start=current)
            .on_conflict_do_nothing(index_elements=["key"])
        )
    db.execute(statement)
    throttle = db.scalar(select(LoginThrottle).where(LoginThrottle.key == key).with_for_update())
    assert throttle is not None
    return throttle


def request_password_reset(db: Session, email: str, client_host: str) -> tuple[str, str] | None:
    current = datetime.now(UTC)
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.expires_at <= current))
    normalized_email = email.strip().casefold()
    limits = (
        (
            token_hash("password-reset-email:" + normalized_email),
            PASSWORD_RESET_EMAIL_LIMIT,
        ),
        (token_hash("password-reset-ip:" + client_host), PASSWORD_RESET_IP_LIMIT),
    )
    throttles = [(_ensure_throttle(db, key, current), limit) for key, limit in sorted(limits)]
    allowed = True
    for throttle, limit in throttles:
        if current - aware(throttle.window_start) > PASSWORD_RESET_WINDOW:
            throttle.attempts = 0
            throttle.window_start = current
        if throttle.attempts >= limit:
            allowed = False
        else:
            throttle.attempts += 1
    if not allowed:
        db.commit()
        return None

    user = db.scalar(select(User).where(User.email == normalized_email, User.is_active.is_(True)))
    if user is None:
        db.commit()
        return None

    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.consumed_at.is_(None),
        )
        .values(consumed_at=current)
    )
    token = secrets.token_urlsafe(32)
    db.add(
        PasswordResetToken(
            token_hash=token_hash(token),
            user_id=user.id,
            created_at=current,
            expires_at=current + PASSWORD_RESET_TTL,
        )
    )
    db.commit()
    return user.email, token


def send_password_reset_email(email: str, token: str) -> None:
    settings = get_settings()
    reset_link = f"{settings.app_origin}/reset-password#{urlencode({'token': token})}"
    message = EmailMessage()
    message["Subject"] = "Reset your DeliveryGap AI password"
    message["From"] = settings.email_from_address
    message["To"] = email
    message.set_content(
        "A password reset was requested for your DeliveryGap AI account.\n\n"
        f"Use this one-time link within 30 minutes:\n{reset_link}\n\n"
        "If you did not request this, you can ignore this email."
    )
    context = ssl.create_default_context()
    if settings.email_smtp_use_ssl:
        with smtplib.SMTP_SSL(
            settings.email_smtp_host,
            settings.email_smtp_port,
            timeout=10,
            context=context,
        ) as client:
            _send_smtp_message(client, settings, message)
    else:
        with smtplib.SMTP(
            settings.email_smtp_host,
            settings.email_smtp_port,
            timeout=10,
        ) as client:
            if settings.email_smtp_starttls:
                client.starttls(context=context)
            _send_smtp_message(client, settings, message)


def _send_smtp_message(
    client: smtplib.SMTP | smtplib.SMTP_SSL, settings: Settings, message: EmailMessage
) -> None:
    if settings.email_smtp_username:
        client.login(settings.email_smtp_username, settings.email_smtp_password)
    client.send_message(message)


def deliver_password_reset_email(email: str, token: str) -> None:
    try:
        send_password_reset_email(email, token)
    except (OSError, smtplib.SMTPException) as exc:
        with SessionLocal() as db:
            reset = db.get(PasswordResetToken, token_hash(token))
            if reset is not None and reset.consumed_at is None:
                reset.consumed_at = datetime.now(UTC)
                db.commit()
        logger.error(
            "password_reset_email_delivery_failed error_type=%s",
            type(exc).__name__,
        )


def complete_password_reset(db: Session, token: str, password: str) -> None:
    current = datetime.now(UTC)
    reset = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash(token))
        .with_for_update()
    )
    if reset is None or reset.consumed_at is not None or aware(reset.expires_at) <= current:
        raise HTTPException(400, "This password reset link is invalid or has expired")
    user = db.scalar(select(User).where(User.id == reset.user_id).with_for_update())
    if user is None or not user.is_active:
        raise HTTPException(400, "This password reset link is invalid or has expired")

    reset.consumed_at = current
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.consumed_at.is_(None),
        )
        .values(consumed_at=current)
    )
    reset_password(db, user, user.id, password, commit=False)
    db.commit()


def reset_password(
    db: Session, actor: User, user_id: str, password: str, *, commit: bool = True
) -> None:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    user.password_hash = hasher.hash(password)
    user.neon_subject = None
    db.execute(
        update(LoginSession)
        .where(LoginSession.user_id == user.id)
        .values(revoked_at=datetime.now(UTC))
    )
    throttle = db.get(LoginThrottle, token_hash(user.email))
    if throttle:
        db.delete(throttle)
    audit(db, actor, "user.password_reset", user.id)
    if commit:
        db.commit()
    else:
        db.flush()
