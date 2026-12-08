from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RetrievalMethod = Literal["lexical", "semantic", "hybrid"]


class AnnotationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: str
    case_id: str = Field(min_length=1, max_length=120)
    stage: Literal["blind", "semantic"] = "blind"
    label: Literal[
        "IN_SCOPE",
        "POTENTIAL_SCOPE_ADDITION",
        "CONFLICT",
        "AMBIGUOUS",
        "INSUFFICIENT_EVIDENCE",
    ]
    classification_reviewed: bool = False
    classification_rationale: str = Field(default="", min_length=8, max_length=2000)
    relevant_requirement_version_ids: list[str] = Field(default_factory=list, max_length=20)
    grounding_supported: bool = False
    grounding_reviewed: bool = False
    semantic_support_by_method: dict[RetrievalMethod, bool] = Field(default_factory=dict)
    semantic_support_reviewed_methods: list[RetrievalMethod] = Field(
        default_factory=list, max_length=3
    )
    relevant_evidence_span_ids: list[str] = Field(default_factory=list, max_length=20)
    retrieval_reviewed: bool = False
    notes: str = Field(default="", max_length=4000)
    expected_revision: int = Field(default=0, ge=0)


class AnnotationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    operation_id: str
    case_id: str
    label: str
    classification_reviewed: bool
    classification_rationale: str
    relevant_requirement_version_ids: list[str]
    grounding_supported: bool
    grounding_reviewed: bool
    semantic_support_by_method: dict[str, bool]
    semantic_support_reviewed_methods: list[str]
    semantic_reviewer_id: str | None
    relevant_evidence_span_ids: list[str]
    retrieval_reviewed: bool
    notes: str
    revision: int
    reviewer_id: str
    created_at: datetime


class EvaluationReviewRequirement(BaseModel):
    version_id: str
    title: str
    quote: str


class EvaluationReviewContext(BaseModel):
    operation_id: str
    case_id: str
    request_text: str
    dataset_version: str
    dataset_sha256: str
    synthetic: bool
    split: str
    requirements: list[EvaluationReviewRequirement]
