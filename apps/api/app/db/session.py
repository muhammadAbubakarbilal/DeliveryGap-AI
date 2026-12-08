import logging
from collections.abc import Generator
from time import monotonic
from typing import Any

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, DisconnectionError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger("deliverygap.db")

# Only ping a connection if it has been idle for longer than this threshold.
# Connections returned quickly (within the same request or tight loop) skip the
# round-trip entirely; stale ones caught by the 30-second window are still
# validated before use.
_POOL_PING_IDLE_SECONDS = 30

# SQLAlchemy pool settings tuned for Neon PgBouncer (transaction-mode pooling).
# pool_size=10 keeps enough warm connections for typical burst traffic without
# exhausting Neon's per-branch connection limit.
# max_overflow=5 allows short-lived spikes beyond the core pool.
# pool_timeout=30 surfaces pool exhaustion quickly rather than hanging a request.
# pool_recycle=600 replaces connections before Neon's idle-timeout (~300 s on
# free-tier branches) can close them underneath us.

# Pool sizing rationale for Neon PgBouncer (transaction-mode):
# Neon free/hobby branches allow ~20–25 physical connections per branch.
# A single process should not occupy more than half to leave headroom for
# migrations, health checks, and concurrent workers.
# pool_size=5 (always-open) + max_overflow=5 (burst) = 10 max per process.
# If you run multiple Uvicorn workers, multiply accordingly and reduce here.
_POOL_SIZE = 5
_MAX_OVERFLOW = 5
_POOL_TIMEOUT = 30
_POOL_RECYCLE = 600


class Base(DeclarativeBase):
    pass


def _install_idle_connection_check(engine: Engine, idle_seconds: int) -> None:
    # Keep health checks for stale connections without paying an RTT on every request.
    @event.listens_for(engine, "checkin")
    def record_checkin(
        dbapi_connection: Any, connection_record: Any
    ) -> None:
        if dbapi_connection is None:
            connection_record.info.pop("last_checkin_at", None)
        else:
            connection_record.info["last_checkin_at"] = monotonic()

    @event.listens_for(engine, "checkout")
    def ping_after_idle(
        dbapi_connection: Any,
        connection_record: Any,
        _connection_proxy: Any,
    ) -> None:
        last_checkin = connection_record.info.get("last_checkin_at")
        now = monotonic()
        if last_checkin is None or now - last_checkin < idle_seconds:
            return
        connection_record.info["last_checkin_at"] = now
        try:
            if not engine.dialect.do_ping(dbapi_connection):
                raise DisconnectionError("Database connection failed its idle health check.")
        except DBAPIError as exc:
            raise DisconnectionError("Database connection failed its idle health check.") from exc


def _build_engine() -> Engine:
    settings = get_settings()
    kwargs: dict[str, Any] = {
        "pool_size": _POOL_SIZE,
        "max_overflow": _MAX_OVERFLOW,
        "pool_timeout": _POOL_TIMEOUT,
        "pool_recycle": _POOL_RECYCLE,
    }
    return create_engine(settings.database_url, **kwargs)


def database_failure_details(exc: BaseException) -> tuple[str, str, str]:
    original = getattr(exc, "orig", exc)
    message = str(original).casefold()
    sqlstate = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    if "password authentication failed" in message or "authentication failed" in message:
        category = "authentication_failed"
    elif "could not translate host name" in message or "name or service not known" in message:
        category = "dns_resolution_failed"
    elif "database" in message and "does not exist" in message:
        category = "database_not_found"
    elif "connection timed out" in message or "timeout expired" in message:
        category = "connection_timeout"
    elif "connection refused" in message:
        category = "connection_refused"
    elif "network is unreachable" in message:
        category = "network_unreachable"
    elif "ssl" in message or "tls" in message or "certificate verify failed" in message:
        category = "tls_connection_failed"
    elif "too many connections" in message or "remaining connection slots" in message:
        category = "connection_limit"
    elif "no pg_hba.conf entry" in message or "not allowed to connect" in message:
        category = "network_access_denied"
    else:
        category = "database_driver_error"
    return type(original).__name__, str(sqlstate or "none"), category


engine = _build_engine()
_install_idle_connection_check(engine, _POOL_PING_IDLE_SECONDS)

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def warm_pool() -> None:
    """Pre-populate the connection pool at startup.

    Opens pool_size connections, verifies each with SELECT 1, and returns them
    to the pool so the first real requests don't pay TCP + TLS + Postgres
    handshake costs individually.  Failures are logged and swallowed — a
    warm-up failure must never prevent the process from starting.
    """
    warmed = 0
    connections = []
    try:
        for _ in range(_POOL_SIZE):
            conn = engine.connect()
            conn.execute(text("SELECT 1"))
            connections.append(conn)
            warmed += 1
    except Exception as exc:
        error_type, sqlstate, category = database_failure_details(exc)
        logger.warning(
            "pool_warmup_failed warmed=%d/%d driver_error_type=%s sqlstate=%s category=%s",
            warmed,
            _POOL_SIZE,
            error_type,
            sqlstate,
            category,
        )
    finally:
        for conn in connections:
            try:
                conn.close()
            except Exception:
                pass
    if warmed:
        logger.info("pool warm-up complete: %d connections ready", warmed)


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
