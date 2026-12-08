from typing import Annotated

from fastapi import APIRouter, Header, Query

from app.domains.requirements import requirement_quality_service as service
from app.domains.requirements.requirement_quality_schemas import (
    RequirementQualityAnalyze,
    RequirementQualityFindingOut,
    RequirementQualityHistoryOut,
    RequirementQualityReview,
    RequirementQualityRunOut,
)
from app.operation_schemas import OperationOut
from app.security import DB, Auth

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/requirement-quality", tags=["Requirement quality"]
)


@router.post("/analyze", response_model=OperationOut, status_code=202)
def analyze(
    project_id: str,
    body: RequirementQualityAnalyze,
    auth: Auth,
    db: DB,
    idempotency_key: Annotated[
        str, Header(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    ],
) -> OperationOut:
    return service.enqueue(db, auth, project_id, body, idempotency_key)


@router.get("", response_model=list[RequirementQualityHistoryOut])
def history(
    project_id: str, auth: Auth, db: DB, page: Annotated[int, Query(ge=1)] = 1
) -> list[RequirementQualityHistoryOut]:
    return service.history(db, auth, project_id, page)


@router.get("/{run_id}", response_model=RequirementQualityRunOut)
def detail(project_id: str, run_id: str, auth: Auth, db: DB) -> RequirementQualityRunOut:
    return service.detail(db, auth, project_id, run_id)


@router.post("/{run_id}/findings/{finding_id}/review", response_model=RequirementQualityFindingOut)
def review(
    project_id: str,
    run_id: str,
    finding_id: str,
    body: RequirementQualityReview,
    auth: Auth,
    db: DB,
) -> RequirementQualityFindingOut:
    return service.review(db, auth, project_id, run_id, finding_id, body)
