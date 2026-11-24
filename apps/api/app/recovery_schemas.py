from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RecoveryEvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    revision: int = Field(ge=1)


class RecoveryTaskAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["create_draft_task"]
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(min_length=1, max_length=2000)
    acceptance_criteria: str = Field(min_length=1, max_length=2000)
    requirement_ids: list[str] = Field(max_length=5)
    evidence_refs: list[RecoveryEvidenceReference] = Field(max_length=5)


class RecoveryTaskProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(min_length=1, max_length=2000)
    acceptance_criteria: str = Field(min_length=1, max_length=2000)
    requirement_ids: list[str] = Field(max_length=5)
    evidence_ids: list[str] = Field(max_length=5)


class RecoveryRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    corrective_actions: list[str] = Field(min_length=1, max_length=8)
    suggested_tasks: list[RecoveryTaskProposal] = Field(min_length=1, max_length=3)
    clarification_questions: list[str] = Field(max_length=8)
    draft_client_update: str | None = Field(max_length=2000)
    missing_information: list[str] = Field(max_length=8)


class RecoveryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    risk_id: str


class RecoveryDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]


class RecoveryExecute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str


class RecoveryPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    risk_id: str
    title: str
    rationale: str
    actions: list[dict[str, object]]
    recommendations: dict[str, object]
    generation_warning: str | None
    generation_status: str
    generation_operation_id: str | None
    status: str
    provenance: str
    created_by: str
    approved_by: str | None
    approved_at: datetime | None
    executed_at: datetime | None
    created_at: datetime


class RecoveryExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    plan_id: str
    action_index: int
    action_type: str
    payload: dict[str, object]
    status: str
    result: dict[str, object]
    actor_id: str
    created_at: datetime


class RecoveryExecutionList(BaseModel):
    items: list[RecoveryExecutionOut]
