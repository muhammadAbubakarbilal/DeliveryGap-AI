from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


class ManagementQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=2000)
    scope: Literal["all", "selected", "single"]
    project_ids: list[str] = Field(default_factory=list, max_length=500)
    conversation_id: str | None = Field(default=None, min_length=36, max_length=36)

    @model_validator(mode="after")
    def validate_scope(self) -> "ManagementQuery":
        if self.scope == "all" and self.project_ids:
            raise ValueError("All-project scope does not accept project IDs")
        if self.scope == "selected" and not self.project_ids:
            raise ValueError("Select at least one project")
        if self.scope == "selected" and len(self.project_ids) > 20:
            raise ValueError("Select no more than 20 projects for a detailed investigation")
        if self.scope == "single" and len(self.project_ids) != 1:
            raise ValueError("Single-project scope requires exactly one project")
        if len(self.project_ids) != len(set(self.project_ids)):
            raise ValueError("Project IDs must be unique")
        return self


class ManagementProjectOption(BaseModel):
    id: str
    name: str
    status: str
    external_ai_consent: bool


class ManagementProjectsOut(BaseModel):
    items: list[ManagementProjectOption]
    max_projects_per_query: int
    total: int
    consented_total: int
    offset: int
    page_size: int


class ManagementConversationOut(BaseModel):
    id: str
    title: str
    scope: Literal["all", "selected", "single"]
    project_ids: list[str]
    project_count: int
    created_at: datetime
    updated_at: datetime
    turn_count: int


class ManagementCitation(BaseModel):
    project_id: str
    project_name: str
    title: str
    quote: str
    href: str
    source_kind: Literal["record", "aggregate"] = "record"


class ManagementFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=2000)
    citations: list[ManagementCitation] = Field(min_length=1, max_length=5)


class ManagementAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    executive_summary: ManagementFinding
    findings: list[ManagementFinding] = Field(max_length=10)
    uncertainties: list[str] = Field(max_length=8)
    recommended_actions: list[str] = Field(max_length=8)
    follow_up_questions: list[str] = Field(max_length=5)


class ManagementProjectRef(BaseModel):
    id: str
    name: str


class ManagementMilestoneMetric(BaseModel):
    title: str
    due_date: str
    status: str


class ManagementProjectMetrics(BaseModel):
    project_id: str
    project_name: str
    status: str
    approved_baseline_requirements: int
    pending_change_decisions: int
    open_risks: int
    overdue_planned_tasks: int
    recorded_tasks: int
    completed_recorded_tasks: int
    draft_requirements: int
    proposed_evidence_links: int
    pending_recovery_plans: int
    saved_scenarios: int
    next_milestone: ManagementMilestoneMetric | None
    baseline_id: str | None = None


class ManagementFailure(BaseModel):
    category: str
    retryable: bool | None = None
    retry_after_seconds: float | None = None
    message: str | None = None


class ManagementCoverage(BaseModel):
    total_projects: int
    projects_examined: int
    complete: bool
    omitted_project_count: int


class ManagementInvestigationResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    scope: Literal["all", "selected", "single"] | None = None
    projects_examined: list[ManagementProjectRef] | None = None
    answer: ManagementAnswer | None = None
    comparison_metrics: list[ManagementProjectMetrics] | None = None
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    prompt_sha256: str | None = None
    retrieval_method: str | None = None
    citation_validation: str | None = None
    candidate_count: int | None = None
    investigation_plan: list[str] = Field(default_factory=list)
    coverage: ManagementCoverage | None = None
    failure: ManagementFailure | None = None
    message: str | None = None


class ManagementOperationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    conversation_id: str | None = None
    kind: Literal["management_assistant"]
    status: str
    result: ManagementInvestigationResult | None
    error: str | None
    attempts: int
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def display_status(self) -> str:
        failure = self.result.failure if self.result else None
        if self.status == "failed" and failure:
            return {
                "quota_exhausted": "Quota exhausted",
                "validation_failed": "Validation failed",
                "configuration_failed": "Configuration required",
            }.get(failure.category, "Temporarily unavailable")
        return {
            "queued": "Processing",
            "running": "Processing",
            "succeeded": "Completed",
            "failed": "Failed",
            "cancelled": "Cancelled",
        }.get(self.status, self.status)


class ManagementHistoryItem(BaseModel):
    id: str
    conversation_id: str | None = None
    question: str
    scope: Literal["all", "selected", "single"]
    status: str
    result: ManagementInvestigationResult | None
    error: str | None
    created_at: datetime


class ManagementConversationDetail(BaseModel):
    conversation: ManagementConversationOut
    messages: list[ManagementHistoryItem]


class ManagementInspectorOut(BaseModel):
    operation_id: str
    status: str
    provider: str | None
    model: str | None
    prompt_version: str | None
    prompt_sha256: str | None
    retrieval_method: str | None
    candidate_count: int | None
    stage_timings_ms: dict[str, float] | None
    provider_attempts: list[dict[str, object]]
    citation_validation: str | None
    failure_category: str | None
