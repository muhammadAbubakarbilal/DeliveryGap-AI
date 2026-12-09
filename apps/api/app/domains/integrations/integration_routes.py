from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.domains.integrations import integration_oauth, integration_service
from app.domains.integrations.integration_models import IntegrationConnection, IntegrationRecord
from app.domains.integrations.integration_providers import IntegrationFailure
from app.domains.integrations.integration_schemas import (
    AuthorizationOut,
    AuthorizeInput,
    ConnectionOut,
    DriveSelection,
    DriveSelectionRemoval,
    EvidenceReviewInput,
    JiraAutoSyncInput,
    JiraMapping,
    Provider,
    RecordOut,
)
from app.operation_schemas import OperationOut
from app.security import DB, Auth, project_access

router = APIRouter(tags=["External integrations"])
BASE = "/api/v1/projects/{project_id}/integrations"
Key = Annotated[str, Header(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")]


@router.post(BASE + "/review", response_model=OperationOut, status_code=202)
def review(
    project_id: str, body: EvidenceReviewInput, auth: Auth, db: DB, idempotency_key: Key
) -> OperationOut:
    from app.domains.integrations.integration_review import enqueue

    return enqueue(db, auth, project_id, body, idempotency_key)


@router.get(BASE, response_model=list[ConnectionOut])
def connections(project_id: str, auth: Auth, db: DB) -> list[IntegrationConnection]:
    project_access(db, auth, project_id)
    return list(
        db.scalars(
            select(IntegrationConnection).where(IntegrationConnection.project_id == project_id)
        )
    )


@router.post(BASE + "/{provider}/authorize", response_model=AuthorizationOut)
def authorize(
    project_id: str, provider: Provider, body: AuthorizeInput, auth: Auth, db: DB
) -> AuthorizationOut:
    return AuthorizationOut(url=integration_oauth.start(db, auth, project_id, provider))


@router.get("/api/v1/integrations/{provider}/callback")
def callback(
    provider: Provider,
    request: Request,
    auth: Auth,
    db: DB,
    state: Annotated[str, Query(min_length=20, max_length=200)],
    code: Annotated[str | None, Query(max_length=4000)] = None,
    error: Annotated[str | None, Query(max_length=200)] = None,
) -> RedirectResponse:
    try:
        project_id = integration_oauth.finish(
            db,
            auth,
            provider,
            state,
            None if error else code,
            request_id=getattr(request.state, "request_id", None),
        )
    except IntegrationFailure as exc:
        raise HTTPException(400, str(exc)) from None
    return RedirectResponse(
        f"/projects/{project_id}/integrations?connected={provider}",
        status_code=303,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.get(BASE + "/{provider}/browse")
def browse(
    project_id: str,
    provider: Provider,
    auth: Auth,
    db: DB,
    site: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[str | None, Query(max_length=2000)] = None,
    folder: Annotated[str | None, Query(max_length=150)] = None,
) -> dict[str, Any]:
    try:
        return integration_service.browse(db, auth, project_id, provider, site, page, folder)
    except IntegrationFailure as exc:
        raise HTTPException(503, str(exc)) from None


@router.post(BASE + "/jira/mapping", response_model=ConnectionOut)
def jira_mapping(project_id: str, body: JiraMapping, auth: Auth, db: DB) -> IntegrationConnection:
    try:
        return integration_service.map_jira(db, auth, project_id, body)
    except IntegrationFailure as exc:
        raise HTTPException(503, str(exc)) from None


@router.put(BASE + "/jira/auto-sync", response_model=ConnectionOut)
def jira_auto_sync(
    project_id: str, body: JiraAutoSyncInput, auth: Auth, db: DB
) -> IntegrationConnection:
    return integration_service.configure_jira_auto_sync(db, auth, project_id, body)


@router.put(BASE + "/drive/selection", response_model=list[RecordOut])
def drive_selection(
    project_id: str, body: DriveSelection, auth: Auth, db: DB
) -> list[IntegrationRecord]:
    try:
        return integration_service.select_drive(db, auth, project_id, body)
    except IntegrationFailure as exc:
        raise HTTPException(503, str(exc)) from None


@router.delete(BASE + "/drive/selection", response_model=RecordOut)
def remove_drive_selection(
    project_id: str, body: DriveSelectionRemoval, auth: Auth, db: DB
) -> IntegrationRecord:
    try:
        return integration_service.unselect_drive(db, auth, project_id, body)
    except IntegrationFailure as exc:
        raise HTTPException(422, str(exc)) from None


@router.post(BASE + "/{provider}/sync", response_model=OperationOut, status_code=202)
def synchronize(
    project_id: str, provider: Provider, auth: Auth, db: DB, idempotency_key: Key
) -> OperationOut:
    return integration_service.enqueue_sync(db, auth, project_id, provider, idempotency_key)


@router.post(BASE + "/{provider}/disconnect", status_code=204)
def disconnect(project_id: str, provider: Provider, auth: Auth, db: DB) -> None:
    integration_service.disconnect(db, auth, project_id, provider)


@router.get(BASE + "/{provider}/records", response_model=list[RecordOut])
def records(
    project_id: str,
    provider: Provider,
    auth: Auth,
    db: DB,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
) -> list[IntegrationRecord]:
    row = integration_service.connection(db, auth, project_id, provider)
    filters = [IntegrationRecord.connection_id == row.id]
    if provider == "jira":
        filters.append(IntegrationRecord.binding_generation == row.binding_generation)
    return list(
        db.scalars(
            select(IntegrationRecord)
            .where(*filters)
            .order_by(IntegrationRecord.id)
            .offset((page - 1) * 50)
            .limit(50)
        )
    )
