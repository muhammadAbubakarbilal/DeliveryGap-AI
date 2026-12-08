from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ScenarioType = Literal["delay_task", "resolve_blocker", "remove_task", "add_capacity"]


class ScenarioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_type: ScenarioType
    task_id: str | None = None
    days: int = Field(default=1, ge=1, le=365)


class ScenarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    scenario_type: str
    inputs: dict[str, object]
    result: dict[str, object]
    provenance: str
    explanation: str
    ai_explanation: str | None
    ai_explanation_status: str
    ai_generation_warning: str | None
    created_at: datetime
