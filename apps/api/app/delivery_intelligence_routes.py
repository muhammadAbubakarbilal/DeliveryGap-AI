from typing import Annotated

from fastapi import APIRouter, Header

from app import delivery_intelligence_service as service
from app.delivery_intelligence_schemas import (
    DeliveryAnalyzeCreate,
    DeliveryDecisionIn,
    DeliveryFindingOut,
    DeliveryRunOut,
)
from app.security import DB, Auth

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/delivery-intelligence", tags=["Delivery intelligence"]
)
Key = Annotated[str, Header(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")]


@router.post("/analyze", response_model=DeliveryRunOut, status_code=201)
def analyze(
    project_id: str, body: DeliveryAnalyzeCreate, auth: Auth, db: DB, idempotency_key: Key
) -> DeliveryRunOut:
    return service.create_run(project_id, body, auth, db, idempotency_key)


@router.get("", response_model=list[DeliveryRunOut])
def list_runs(
    project_id: str, auth: Auth, db: DB, baseline_id: str | None = None
) -> list[DeliveryRunOut]:
    return service.runs(project_id, auth, db, baseline_id)


@router.get("/{run_id}", response_model=DeliveryRunOut)
def detail(project_id: str, run_id: str, auth: Auth, db: DB) -> DeliveryRunOut:
    return service.get_run(project_id, run_id, auth, db)


@router.post("/findings/{finding_id}/decision", response_model=DeliveryFindingOut)
def decision(
    project_id: str, finding_id: str, body: DeliveryDecisionIn, auth: Auth, db: DB
) -> DeliveryFindingOut:
    return DeliveryFindingOut.model_validate(service.decide(project_id, finding_id, body, auth, db))
