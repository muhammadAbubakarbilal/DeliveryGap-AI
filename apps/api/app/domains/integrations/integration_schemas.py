from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Provider = Literal["jira", "drive"]


class ConnectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    provider: Provider
    status: str
    actor_id: str
    remote_site_id: str | None
    remote_site_url: str | None
    remote_project_id: str | None
    remote_project_key: str | None
    remote_project_name: str | None
    auto_sync_enabled: bool
    sync_interval_minutes: int
    next_auto_sync_at: datetime | None
    last_sync_at: datetime | None
    last_error: str | None


class RecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    external_id: str
    source_url: str
    title: str
    selected: bool
    status: str
    source_version: str | None
    source_updated_at: str | None
    document_id: str | None
    artifact_id: str | None
    last_sync_at: datetime | None


class AuthorizeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    share_selected_copies_with_project: Literal[True]


class AuthorizationOut(BaseModel):
    url: str


class JiraMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")
    site_id: str = Field(pattern=r"^[A-Za-z0-9-]{1,100}$")
    project_id: str = Field(pattern=r"^[0-9]{1,30}$")


class JiraAutoSyncInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    interval_minutes: int = Field(ge=5, le=1440)


class DriveSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_ids: list[str] = Field(min_length=1, max_length=50)


class DriveSelectionRemoval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_id: str = Field(min_length=1, max_length=150)


class SyncInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline_id: str
