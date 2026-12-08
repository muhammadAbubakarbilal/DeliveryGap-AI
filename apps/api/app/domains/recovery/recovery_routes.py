from typing import Annotated

from fastapi import APIRouter, Header

from app.domains.recovery import recovery_service
from app.domains.recovery.recovery_schemas import (
    RecoveryCreate,
    RecoveryDecision,
    RecoveryExecutionOut,
    RecoveryPlanOut,
)
from app.security import DB, Auth

router = APIRouter(prefix="/api/v1/projects/{project_id}/recovery", tags=["Recovery copilot"])
Key = Annotated[str, Header(min_length=1, max_length=128)]


@router.get("", response_model=list[RecoveryPlanOut])
def list_plans(project_id: str, auth: Auth, db: DB) -> list[RecoveryPlanOut]:
    return [
        RecoveryPlanOut.model_validate(row) for row in recovery_service.plans(db, auth, project_id)
    ]


@router.post("", response_model=RecoveryPlanOut, status_code=201)
def create_plan(
    project_id: str, body: RecoveryCreate, auth: Auth, db: DB, idempotency_key: Key
) -> RecoveryPlanOut:
    return RecoveryPlanOut.model_validate(
        recovery_service.create(db, auth, project_id, body, idempotency_key)
    )


@router.post("/{plan_id}/decision", response_model=RecoveryPlanOut)
def decision(
    project_id: str, plan_id: str, body: RecoveryDecision, auth: Auth, db: DB
) -> RecoveryPlanOut:
    return RecoveryPlanOut.model_validate(
        recovery_service.decide(db, auth, project_id, plan_id, body)
    )


@router.post("/{plan_id}/execute", response_model=list[RecoveryExecutionOut])
def execute(
    project_id: str, plan_id: str, auth: Auth, db: DB, idempotency_key: Key
) -> list[RecoveryExecutionOut]:
    return [
        RecoveryExecutionOut.model_validate(row)
        for row in recovery_service.execute(db, auth, project_id, plan_id, idempotency_key)
    ]
