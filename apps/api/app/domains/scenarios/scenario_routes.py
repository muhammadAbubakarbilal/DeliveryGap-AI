from typing import Annotated

from fastapi import APIRouter, Header

from app import workflow_explanations
from app.domains.scenarios import scenario_service
from app.operation_schemas import OperationOut
from app.domains.scenarios.scenario_schemas import ScenarioCreate, ScenarioOut
from app.security import DB, Auth

router = APIRouter(prefix="/api/v1/projects/{project_id}/scenarios", tags=["Scenario simulation"])
Key = Annotated[str, Header(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")]


@router.post("", response_model=ScenarioOut, status_code=201)
def simulate(project_id: str, body: ScenarioCreate, auth: Auth, db: DB) -> ScenarioOut:
    return ScenarioOut.model_validate(scenario_service.simulate(db, auth, project_id, body))


@router.get("", response_model=list[ScenarioOut])
def history(project_id: str, auth: Auth, db: DB) -> list[ScenarioOut]:
    return [
        ScenarioOut.model_validate(row) for row in scenario_service.history(db, auth, project_id)
    ]


@router.post("/{scenario_id}/explanation", response_model=OperationOut, status_code=202)
def request_explanation(
    project_id: str, scenario_id: str, auth: Auth, db: DB, idempotency_key: Key
) -> OperationOut:
    return workflow_explanations.enqueue(
        db, auth, project_id, "scenario", scenario_id, idempotency_key
    )
