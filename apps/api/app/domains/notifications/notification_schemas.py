from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

NotificationCategory = Literal[
    "account_request",
    "project_review",
    "assigned_task",
    "source_failure",
]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    category: NotificationCategory
    title: str
    message: str
    href: str
    project_name: str | None
    created_at: datetime
    read_at: datetime | None
    dismissed_at: datetime | None


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    unread_count: int
    page: int
    page_size: int
