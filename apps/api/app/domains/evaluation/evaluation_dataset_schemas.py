from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProjectEvaluationDatasetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    baseline_id: str
    split: Literal["train", "development", "test"] = "development"
    held_out_of: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def split_metadata(self) -> "ProjectEvaluationDatasetCreate":
        if len(set(self.held_out_of)) != len(self.held_out_of):
            raise ValueError("Development family IDs must be unique")
        if self.split == "test" and not self.held_out_of:
            raise ValueError("Test datasets must identify the development families they exclude")
        if self.split != "test" and self.held_out_of:
            raise ValueError("Only test datasets may declare excluded development families")
        return self


class EvaluationCaseSource(BaseModel):
    id: str
    request_text: str


class EvaluationCaseSourceList(BaseModel):
    sources: list[EvaluationCaseSource]


class EvaluationRequirementOption(BaseModel):
    version_id: str
    title: str
    quote: str


class ProjectEvaluationCaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    input_text: str = Field(default="", max_length=4000)
    review_rationale: str = Field(min_length=8, max_length=2000)
    classification_reviewed: bool = False
    relevance_reviewed: bool = False
    case_tags: list[
        Literal[
            "ambiguous",
            "conflict",
            "insufficient_evidence",
            "unsupported_request",
            "adversarial",
            "prompt_injection",
            "fabricated_reference",
            "incorrect_citation",
            "conflicting_baseline",
            "missing_evidence",
            "cross_project_attempt",
        ]
    ] = Field(default_factory=list, max_length=11)
    expected_class: Literal[
        "IN_SCOPE",
        "POTENTIAL_SCOPE_ADDITION",
        "CONFLICT",
        "AMBIGUOUS",
        "INSUFFICIENT_EVIDENCE",
    ]
    relevant_requirement_version_ids: list[str] = Field(default_factory=list, max_length=20)
    source_finding_id: str | None = None

    @model_validator(mode="after")
    def request_source(self) -> "ProjectEvaluationCaseCreate":
        if bool(self.input_text) == bool(self.source_finding_id):
            raise ValueError("Provide either request text or a saved scope finding, not both")
        if len(set(self.case_tags)) != len(self.case_tags):
            raise ValueError("Evaluation case tags must be unique")
        return self


class ProjectEvaluationDatasetVersionOut(BaseModel):
    id: str
    dataset_id: str
    revision: int
    baseline_id: str
    split: str
    family_id: str
    held_out_of: list[str]
    status: str
    sha256: str
    created_at: datetime
    frozen_at: datetime | None
    requirement_options: list[EvaluationRequirementOption]
    cases: int


class ProjectEvaluationDatasetOut(BaseModel):
    id: str
    name: str
    created_at: datetime
    versions: list[ProjectEvaluationDatasetVersionOut]


class ProjectEvaluationDatasetList(BaseModel):
    datasets: list[ProjectEvaluationDatasetOut]


class ProjectEvaluationDatasetCreateOut(ProjectEvaluationDatasetOut):
    pass
