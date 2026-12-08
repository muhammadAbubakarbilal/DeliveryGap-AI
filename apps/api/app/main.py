import logging
import time
import traceback
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

# Ensure claim models are registered with SQLAlchemy metadata on startup.
import app.claim_models  # noqa: F401
from app.config import get_settings
from app.db.session import database_failure_details, warm_pool
from app.domains.analysis.analysis_routes import router as analysis_router
from app.domains.delivery.delivery_intelligence_routes import (
    router as delivery_intelligence_router,
)
from app.domains.delivery.promise_vs_reality_routes import (
    router as promise_vs_reality_router,
)
from app.domains.evaluation.evaluation_annotation_routes import (
    router as evaluation_annotation_router,
)
from app.domains.evaluation.evaluation_dataset_routes import router as evaluation_dataset_router
from app.domains.evaluation.evaluation_routes import router as evaluation_router
from app.domains.evaluation.evaluation_snapshot_routes import (
    router as evaluation_snapshot_router,
)
from app.domains.evidence.evidence_routes import router as evidence_router
from app.domains.inspector.inspector_routes import router as inspector_router
from app.domains.integrations.github_routes import router as github_router
from app.domains.integrations.integration_routes import router as integration_router
from app.domains.management_assistant.management_assistant_routes import (
    router as management_assistant_router,
)
from app.domains.notifications.notification_routes import router as notification_router
from app.domains.planning.planning_routes import router as planning_router
from app.domains.prompts.prompt_routes import router as prompt_router
from app.domains.recovery.recovery_routes import router as recovery_router
from app.domains.requirements.requirement_quality_routes import (
    router as requirement_quality_router,
)
from app.domains.requirements.requirement_routes import router as requirement_router
from app.domains.risk.risk_routes import router as risk_router
from app.domains.scenarios.scenario_routes import router as scenario_router
from app.domains.sources.source_routes import router as source_router
from app.domains.workspace.management_workspace_routes import (
    router as management_workspace_router,
)
from app.domains.workspace.workspace_routes import router as workspace_router
from app.operation_routes import router as operation_router
from app.routes import router
from app.security import DB

logger = logging.getLogger("deliverygap")
logger.setLevel(logging.INFO)
if not logger.handlers and not logging.getLogger().handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    # Pre-populate the connection pool so the first requests don't pay cold-start
    # TCP + TLS + Postgres handshake costs.  warm_pool() swallows its own errors.
    # Skip in test mode: the test DB is SQLite in-memory and warm-up is irrelevant.
    if get_settings().app_environment != "test":
        import anyio

        await anyio.to_thread.run_sync(warm_pool)
    yield


app = FastAPI(title="DeliveryGap AI", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.include_router(source_router)
app.include_router(requirement_router)
app.include_router(requirement_quality_router)
app.include_router(analysis_router)
app.include_router(evidence_router)
app.include_router(delivery_intelligence_router)
app.include_router(evaluation_router)
app.include_router(evaluation_dataset_router)
app.include_router(evaluation_snapshot_router)
app.include_router(evaluation_annotation_router)
app.include_router(risk_router)
app.include_router(scenario_router)
app.include_router(recovery_router)
app.include_router(inspector_router)
app.include_router(github_router)
app.include_router(integration_router)
app.include_router(operation_router)
app.include_router(management_assistant_router)
app.include_router(management_workspace_router)
app.include_router(notification_router)
app.include_router(workspace_router)
app.include_router(planning_router)
app.include_router(promise_vs_reality_router)
app.include_router(prompt_router)


def error(request: Request, status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": getattr(request.state, "request_id", "unknown"),
                "details": {},
            }
        },
    )


@app.middleware("http")
async def request_boundary(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request.state.request_id = str(uuid4())
    start = time.monotonic()
    response: Response
    if request.method not in {"GET", "HEAD", "OPTIONS"} and (
        request.headers.get("origin") != get_settings().app_origin
    ):
        # Fail closed: browser and script mutations must send the configured Origin.
        response = error(request, 403, "INVALID_ORIGIN", "Request origin is not allowed")
    else:
        try:
            response = await call_next(request)
        except Exception as exc:
            stack = " | ".join(
                f"{frame.filename}:{frame.lineno}:{frame.name}"
                for frame in traceback.extract_tb(exc.__traceback__)
            )
            logger.error(
                "request_failed request_id=%s method=%s path=%s error_type=%s stack=%s",
                request.state.request_id,
                request.method,
                request.url.path,
                type(exc).__name__,
                stack,
            )
            response = error(request, 500, "INTERNAL_ERROR", "An unexpected error occurred")
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    logger.info(
        "request_complete request_id=%s method=%s path=%s status=%s elapsed_ms=%.1f",
        request.state.request_id,
        request.method,
        request.url.path,
        response.status_code,
        (time.monotonic() - start) * 1000,
    )
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    codes = {
        401: "UNAUTHENTICATED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        413: "UPLOAD_TOO_LARGE",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
        503: "DEPENDENCY_UNAVAILABLE",
    }
    return error(
        request, exc.status_code, codes.get(exc.status_code, "REQUEST_ERROR"), str(exc.detail)
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Never echo submitted password/cookie/input values from Pydantic errors.
    return error(request, 422, "VALIDATION_ERROR", "Check the submitted fields and try again")


@app.exception_handler(IntegrityError)
async def conflict_error(request: Request, exc: IntegrityError) -> JSONResponse:
    return error(request, 409, "CONFLICT", "This record already exists or conflicts with another")


@app.exception_handler(OperationalError)
async def dependency_error(request: Request, exc: OperationalError) -> JSONResponse:
    error_type, sqlstate, category = database_failure_details(exc)
    logger.error(
        "database_operation_failed request_id=%s method=%s path=%s "
        "driver_error_type=%s sqlstate=%s category=%s",
        getattr(request.state, "request_id", "unknown"),
        request.method,
        request.url.path,
        error_type,
        sqlstate,
        category,
    )
    return error(
        request, 503, "DEPENDENCY_UNAVAILABLE", "Database is unavailable. Try again later."
    )


@app.get("/api/v1/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/health/ready")
def ready(db: DB) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except OperationalError as exc:
        raise HTTPException(503, "Database is unavailable") from exc
    return {"status": "ready"}
