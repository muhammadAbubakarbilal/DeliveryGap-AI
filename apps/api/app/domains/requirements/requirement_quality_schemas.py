from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RequirementQualityAnalyze(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement_ids: list[str] | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_requirements(self) -> "RequirementQualityAnalyze":
        if self.requirement_ids is not None and len(self.requirement_ids) != len(
            set(self.requirement_ids)
        ):
            raise ValueError("Requirement IDs must be unique")
        return self


class RequirementQualityReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["accepted", "dismissed", "needs_revision"]
    expected_revision: int = Field(ge=1)


class RequirementQualityCitationOut(BaseModel):
    requirement_id: str
    requirement_code: str
    requirement_version_id: str
    source_version_id: str | None
    source_span_id: str | None
    quote: str


class RequirementQualityFindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    category: str
    severity: str
    requirement_ids: list[str]
    citations: list[RequirementQualityCitationOut]
    summary: str
    recommendation: str
    review_status: str
    revision: int


class RequirementQualityRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    operation_id: str
    status: str
    provider: str
    model: str
    prompt_version: str
    prompt_sha256: str
    input_sha256: str
    provider_observations: list[dict[str, object]]
    error: str | None
    created_at: datetime
    completed_at: datetime | None
    findings: list[RequirementQualityFindingOut]


class RequirementQualityHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    operation_id: str
    status: str
    provider: str
    model: str
    created_at: datetime
    completed_at: datetime | None
    findings_count: int
    requirements_count: int = 0
