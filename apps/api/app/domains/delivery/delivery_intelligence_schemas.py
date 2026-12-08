from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

Assessment = Literal[
    "evidence_supports_delivery",
    "partial_evidence",
    "contradictory_evidence",
    "no_linked_evidence",
    "insufficient_information",
]
ReviewDecision = Literal["confirmed", "rejected", "request_more_evidence"]


class DeliveryAnalyzeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline_id: str


class DeliveryFindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    run_id: str
    baseline_id: str
    requirement_version_id: str
    assessment: Assessment
    explanation: str
    supporting_evidence_ids: list[str]
    contradictory_evidence_ids: list[str]
    missing_evidence: str
    next_action: str
    review_status: str
    revision: int
    reviewed_by: str | None
    reviewed_at: datetime | None


class DeliveryRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    baseline_id: str
    provider: str
    status: str
    metadata: dict[str, object] = Field(
        validation_alias=AliasChoices("run_metadata", "metadata"), serialization_alias="metadata"
    )
    error: str | None
    created_at: datetime
    findings: list[DeliveryFindingOut] = Field(default_factory=list)


class DeliveryDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)
    decision: ReviewDecision
    notes: str = Field(default="", max_length=5000)
