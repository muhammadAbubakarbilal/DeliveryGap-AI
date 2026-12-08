from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.schemas import Input


class ClientInput(Input):
    name: str = Field(min_length=1, max_length=120)
    contact_email: EmailStr | Literal[""] = ""
    notes: str = Field(default="", max_length=4000)


class ClientUpdate(ClientInput):
    revision: int = Field(ge=1)


class ClientOut(ClientInput):
    model_config = ConfigDict(from_attributes=True)
    id: str
    revision: int
    created_at: datetime
    archived: bool = False


class ArchiveUpdate(Input):
    archived: bool
    revision: int = Field(ge=1)


class ProjectPlanInput(Input):
    client_id: str | None = None
    start_date: date | None = None
    target_date: date | None = None
    budget_amount: Decimal | None = Field(default=None, ge=0, decimal_places=2, max_digits=12)
    internal_hourly_cost: Decimal | None = Field(
        default=None, ge=0, decimal_places=2, max_digits=10
    )
    billing_hourly_rate: Decimal | None = Field(default=None, ge=0, decimal_places=2, max_digits=10)
    approved_change_fees: Decimal | None = Field(
        default=None, ge=0, decimal_places=2, max_digits=12
    )
    revision: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def dates(self) -> Self:
        if self.start_date and self.target_date and self.target_date < self.start_date:
            raise ValueError("Target date must follow start date")
        return self


class ProjectPlanOut(ProjectPlanInput):
    model_config = ConfigDict(from_attributes=True)
    project_id: str


class CommercialInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    estimated_hours: Decimal | None = Field(default=None, ge=0, decimal_places=2, max_digits=10)
    approved_change_fee: Decimal | None = Field(default=None, ge=0, decimal_places=2, max_digits=12)
    assumptions: str = Field(default="", max_length=4000)
    expected_revision: int = Field(default=0, ge=0)


class CommercialAssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    finding_id: str
    estimated_hours: Decimal | None
    approved_change_fee: Decimal | None
    assumptions: str
    revision: int
    actor_id: str
    created_at: datetime
    ai_explanation: str | None = None
    ai_explanation_status: str = "not_requested"
    ai_generation_warning: str | None = None


class CommercialImpactOut(BaseModel):
    finding_id: str
    budget_amount: Decimal | None
    internal_hourly_cost: Decimal | None
    billing_hourly_rate: Decimal | None
    estimated_hours: Decimal | None
    approved_change_fee: Decimal | None
    cost_exposure: Decimal | None
    billable_exposure: Decimal | None
    margin_impact: Decimal | None
    missing_inputs: list[str]
    explanation: str
    ai_explanation: str | None = None
    ai_explanation_status: str = "not_requested"
    ai_generation_warning: str | None = None
    latest_revision: int
    history: list[CommercialAssessmentOut]


class MilestoneInput(Input):
    title: str = Field(min_length=1, max_length=200)
    due_date: date | None = None
    status: Literal["planned", "in_progress", "completed"] = "planned"
    revision: int = Field(default=0, ge=0)


class MilestoneOut(MilestoneInput):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    archived: bool = False
    total_tasks: int | None = None
    done_tasks: int | None = None


class TaskNameOut(BaseModel):
    """Minimal task projection for dependency pickers. Much smaller than TaskOut."""

    id: str
    title: str
    archived: bool
    depends_on_id: str | None


class TaskInput(Input):
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=10000)
    status: Literal["todo", "in_progress", "blocked", "in_review", "done"] = "todo"
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    assigned_to: str | None = None
    milestone_id: str | None = None
    depends_on_id: str | None = None
    due_date: date | None = None
    acceptance_criteria: str = Field(default="", max_length=4000)
    estimated_days: int = Field(default=1, ge=1, le=365)
    revision: int = Field(default=0, ge=0)


class TaskOut(BaseModel):
    id: str
    project_id: str
    title: str
    description: str
    status: str
    priority: str
    assigned_to: str | None
    milestone_id: str | None
    depends_on_id: str | None
    due_date: date | None
    acceptance_criteria: str
    estimated_days: int
    revision: int
    archived: bool = False
