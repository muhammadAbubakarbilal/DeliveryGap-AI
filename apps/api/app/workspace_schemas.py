from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class AttentionItem(BaseModel):
    id: str
    project_id: str
    project_name: str
    kind: str
    title: str
    status: str
    href: str


class ActivityItem(BaseModel):
    id: str
    project_id: str
    project_name: str
    actor: str
    event: str
    created_at: datetime


class WorkspaceOverview(BaseModel):
    project_count: int
    active_projects: int
    clients: int
    upcoming_milestones: list["UpcomingMilestone"]
    pending_requirements: int
    pending_findings: int
    pending_evidence: int
    proposed_risks: int
    attention: list[AttentionItem]
    activity: list[ActivityItem]
    attention_limit: int = 100


class IntegrationReadiness(BaseModel):
    provider: Literal["jira", "drive"]
    status: str
    assigned: bool
    selected_sources: int
    synced_sources: int
    failed_sources: int
    last_sync_at: datetime | None
    last_error: str | None


class FailedOperation(BaseModel):
    id: str
    kind: str
    created_at: datetime


class ProjectReadiness(BaseModel):
    lead_name: str | None
    team_size: int
    document_count: int
    ready_documents: int
    processing_documents: int
    attention_documents: int
    requirement_count: int
    approved_requirements: int
    draft_requirements: int
    rejected_requirements: int
    integrations: list[IntegrationReadiness]
    active_syncs: int
    failed_operations: list[FailedOperation]
    workspace: WorkspaceOverview


class UpcomingMilestone(BaseModel):
    id: str
    project_id: str
    title: str
    due_date: date
    status: str
