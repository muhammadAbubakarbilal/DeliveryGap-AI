from fastapi import APIRouter

from app.domains.evaluation import evaluation_dataset_service as service
from app.domains.evaluation.evaluation_dataset_schemas import (
    EvaluationCaseSourceList,
    ProjectEvaluationCaseCreate,
    ProjectEvaluationDatasetCreate,
    ProjectEvaluationDatasetCreateOut,
    ProjectEvaluationDatasetList,
    ProjectEvaluationDatasetVersionOut,
)
from app.domains.evidence.evidence_routes import Key
from app.security import DB, Auth

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/evaluation-datasets",
    tags=["Project evaluation datasets"],
)


@router.get("", response_model=ProjectEvaluationDatasetList)
def list_datasets(project_id: str, auth: Auth, db: DB) -> dict[str, object]:
    return {"datasets": service.list_datasets(db, auth, project_id)}


@router.get("/case-sources", response_model=EvaluationCaseSourceList)
def list_case_sources(project_id: str, auth: Auth, db: DB) -> dict[str, object]:
    return {"sources": service.list_case_sources(db, auth, project_id)}


@router.post("", response_model=ProjectEvaluationDatasetCreateOut, status_code=201)
def create_dataset(
    project_id: str,
    body: ProjectEvaluationDatasetCreate,
    auth: Auth,
    db: DB,
    idempotency_key: Key,
) -> dict[str, object]:
    return service.create_dataset(db, auth, project_id, body, idempotency_key)


@router.post(
    "/{dataset_id}/cases",
    response_model=ProjectEvaluationDatasetVersionOut,
    status_code=201,
)
def add_case(
    project_id: str,
    dataset_id: str,
    body: ProjectEvaluationCaseCreate,
    auth: Auth,
    db: DB,
    idempotency_key: Key,
) -> dict[str, object]:
    return service.add_case(db, auth, project_id, dataset_id, body, idempotency_key)


@router.post(
    "/{dataset_id}/versions/{version_id}/freeze",
    response_model=ProjectEvaluationDatasetVersionOut,
)
def freeze_version(
    project_id: str,
    dataset_id: str,
    version_id: str,
    auth: Auth,
    db: DB,
) -> dict[str, object]:
    return service.freeze_version(db, auth, project_id, dataset_id, version_id)
