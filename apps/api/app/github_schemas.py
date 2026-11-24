from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GitHubConfigure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    repository: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    access_token: str = Field(min_length=1, max_length=500)


class GitHubSyncIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    access_token: str | None = Field(default=None, max_length=500)


class GitHubConnectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    owner: str
    repository: str
    token_last4: str
    status: str
    last_sync_at: datetime | None
    last_error: str | None
    updated_at: datetime


class GitHubSyncOut(BaseModel):
    connection: GitHubConnectionOut
    synced: int
    errors: list[str]
