from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EvaluationSnapshotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: str


class EvaluationSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    operation_id: str
    dataset_version: str
    dataset_sha256: str
    annotation_sha256: str
    metrics: dict[str, object]
    created_by: str
    created_at: datetime


class EvaluationSnapshotCompare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_b_id: str
