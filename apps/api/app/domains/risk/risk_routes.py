from fastapi import APIRouter

from app.domains.risk import risk_service
from app.domains.risk.risk_schemas import RiskDecisionIn, RiskOut, RiskRefreshIn
from app.domains.evidence.evidence_routes import Key
from app.operation_schemas import OperationOut
from app.security import DB, Auth
from app.workflow_explanations import enqueue as enqueue_explanation

router = APIRouter(prefix="/api/v1/projects/{project_id}/risks", tags=["Project risks"])


@router.post("/refresh", response_model=list[RiskOut])
def refresh(project_id: str, body: RiskRefreshIn, auth: Auth, db: DB) -> list[RiskOut]:
    return [RiskOut.model_validate(row) for row in risk_service.refresh(project_id, body, auth, db)]


@router.get("", response_model=list[RiskOut])
def list_risks(
    project_id: str, auth: Auth, db: DB, baseline_id: str | None = None
) -> list[RiskOut]:
    return [
        RiskOut.model_validate(row)
        for row in risk_service.list_risks(project_id, auth, db, baseline_id)
    ]


@router.post("/{risk_id}/decision", response_model=RiskOut)
def decision(project_id: str, risk_id: str, body: RiskDecisionIn, auth: Auth, db: DB) -> RiskOut:
    return RiskOut.model_validate(risk_service.decide(project_id, risk_id, body, auth, db))


@router.post("/{risk_id}/explanation", response_model=OperationOut, status_code=202)
def request_explanation(
    project_id: str, risk_id: str, auth: Auth, db: DB, idempotency_key: Key
) -> OperationOut:
    return enqueue_explanation(db, auth, project_id, "risk", risk_id, idempotency_key)
