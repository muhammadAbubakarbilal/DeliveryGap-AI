from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field

from app.domains.evaluation import evaluation_snapshot_service as service
from app.domains.evaluation.evaluation_generation import compare_experiments
from app.domains.evaluation.evaluation_snapshot_schemas import (
    EvaluationSnapshotCompare,
    EvaluationSnapshotCreate,
    EvaluationSnapshotOut,
)
from app.security import DB, Auth

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/evaluation-snapshots", tags=["AI evaluation review"]
)


class ExperimentCompareIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_ids: list[str] = Field(min_length=2, max_length=10)
    labels: list[str] | None = Field(default=None, max_length=10)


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


@router.post("/compare-experiments")
def compare_evaluation_experiments(
    project_id: str, body: ExperimentCompareIn, auth: Auth, db: DB
) -> dict:
    """Compare multiple completed evaluation runs side-by-side.

    Requires project lead access.
    Returns metric tables for each run with an honest comparison summary.
    """
    from app.security import project_access
    from app.operation_models import Operation
    from sqlalchemy import select

    _, role = project_access(db, auth, project_id)
    from fastapi import HTTPException
    if not auth.user.is_admin and role != "lead":
        raise HTTPException(403, "Project lead required for experiment comparison")

    runs = []
    labels = body.labels or []
    for i, op_id in enumerate(body.operation_ids):
        operation = db.scalar(
            select(Operation).where(
                Operation.project_id == project_id,
                Operation.id == op_id,
                Operation.kind == "evaluation",
                Operation.status == "succeeded",
            )
        )
        if operation is None:
            raise HTTPException(404, f"Completed evaluation operation not found: {op_id}")
        runs.append(
            {
                "id": op_id,
                "label": labels[i] if i < len(labels) else f"Run {i + 1}",
                "result": operation.result or {},
            }
        )

    return compare_experiments(runs)


@router.post("/{snapshot_id}/compare", response_model=dict[str, object])
def compare_snapshots(
    project_id: str,
    snapshot_id: str,
    body: EvaluationSnapshotCompare,
    auth: Auth,
    db: DB,
) -> dict[str, object]:
    return service.compare_snapshots(db, auth, project_id, snapshot_id, body.snapshot_b_id)
