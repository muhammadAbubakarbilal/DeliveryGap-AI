from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PromptTemplateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    version: str = Field(min_length=1, max_length=40)
    purpose: str = Field(min_length=1, max_length=200)
    template: str = Field(min_length=1, max_length=100000)
    model_compatibility: list[str] = Field(default_factory=list, max_length=20)
    active: bool = True
    change_description: str = Field(default="", max_length=500)


class PromptTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    version: str
    purpose: str
    template: str
    template_sha256: str
    model_compatibility: list[str]
    active: bool
    change_description: str
    created_at: datetime
