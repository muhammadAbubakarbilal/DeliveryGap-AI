from datetime import date, datetime

from pydantic import BaseModel


class PortfolioMetrics(BaseModel):
    total_projects: int
    active_projects: int
    projects_requiring_attention: int
    overdue_milestones: int
    overdue_tasks: int
    unresolved_risks: int
    pending_change_reviews: int
    pending_requirement_approvals: int
    recovery_proposals_awaiting_decision: int
    evidence_links_awaiting_review: int
    requirements_without_accepted_evidence: int
    unassigned_important_tasks: int


class ManagementProjectRow(BaseModel):
    id: str
    name: str
    client_name: str | None
    client_id: str | None
    lead_id: str
    lead_name: str
    status: str
    next_milestone_title: str | None
    next_milestone_due: date | None
    overdue_tasks: int
    open_risks: int
    pending_decisions: int
    evidence_gaps: int
    last_activity: datetime | None
    href: str


class ManagementActionItem(BaseModel):
    id: str
    project_id: str
    project_name: str
    kind: str
    title: str
    status: str
    href: str
    created_at: datetime | None = None


class TeamMemberSummary(BaseModel):
    user_id: str
    display_name: str
    project_count: int
    assigned_active_tasks: int
    overdue_tasks: int
    blocked_tasks: int


class TaskAssignmentRow(BaseModel):
    task_id: str
    project_id: str
    project_name: str
    title: str
    owner_id: str | None
    owner_name: str | None
    status: str
    priority: str
    due_date: date | None
    overdue: bool
    blocked: bool
    updated_at: datetime
    href: str


class ManagementActivityItem(BaseModel):
    id: str
    project_id: str
    project_name: str
    actor_name: str
    event_type: str
    created_at: datetime
    href: str


class ManagementFilterOption(BaseModel):
    id: str
    name: str


class ManagementFilterOptions(BaseModel):
    projects: list[ManagementFilterOption]
    leads: list[ManagementFilterOption]
    members: list[ManagementFilterOption]
    clients: list[ManagementFilterOption]


class ManagementDashboardOut(BaseModel):
    metrics: PortfolioMetrics
    filter_options: ManagementFilterOptions
    projects: list[ManagementProjectRow]
    actions: list[ManagementActionItem]
    team: list[TeamMemberSummary]
    assignments: list[TaskAssignmentRow]
    activity: list[ManagementActivityItem]
    total_projects: int
    page: int
    page_size: int
    project_count: int
