from fastapi import APIRouter

from app import evaluation_snapshot_service as service
from app.evaluation_snapshot_schemas import (
    EvaluationSnapshotCompare,
    EvaluationSnapshotCreate,
    EvaluationSnapshotOut,
)
from app.security import DB, Auth

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/evaluation-snapshots", tags=["AI evaluation review"]
)


@router.get("", response_model=list[EvaluationSnapshotOut])
def list_snapshots(project_id: str, auth: Auth, db: DB) -> list[EvaluationSnapshotOut]:
    return [
        EvaluationSnapshotOut.model_validate(row) for row in service.snapshots(db, auth, project_id)
    ]


@router.post("", response_model=EvaluationSnapshotOut, status_code=201)
def create_snapshot(
    project_id: str, body: EvaluationSnapshotCreate, auth: Auth, db: DB
) -> EvaluationSnapshotOut:
    return EvaluationSnapshotOut.model_validate(
        service.create_snapshot(db, auth, project_id, body.operation_id)
    )


@router.post("/{snapshot_id}/compare", response_model=dict[str, object])
def compare_snapshots(
    project_id: str,
    snapshot_id: str,
    body: EvaluationSnapshotCompare,
    auth: Auth,
    db: DB,
) -> dict[str, object]:
    return service.compare_snapshots(db, auth, project_id, snapshot_id, body.snapshot_b_id)
