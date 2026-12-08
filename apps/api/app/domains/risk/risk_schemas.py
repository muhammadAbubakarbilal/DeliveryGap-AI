from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RiskStatus = Literal["open", "acknowledged", "resolved", "dismissed"]
RiskDecision = Literal["acknowledged", "resolved", "dismissed", "reopen"]


class RiskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    baseline_id: str | None
    fingerprint: str
    kind: str
    severity: str
    title: str
    explanation: str
    record_ids: list[str]
    suggested_action: str
    provenance: str
    ai_explanation: str | None
    ai_explanation_status: str
    ai_generation_warning: str | None
    ai_operation_id: str | None
    status: RiskStatus
    revision: int
    reviewed_by: str | None
    reviewed_at: datetime | None
    detected_at: datetime
    updated_at: datetime


class RiskRefreshIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline_id: str


class RiskDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)
    decision: RiskDecision
