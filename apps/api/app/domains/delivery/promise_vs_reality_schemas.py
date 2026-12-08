"""Schemas for the Promise vs. Reality aggregation endpoint."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Delivery dimension score
# ---------------------------------------------------------------------------

DimensionStatus = Literal[
    "good",        # calculated value is healthy
    "warning",     # calculated value indicates attention needed
    "critical",    # calculated value indicates serious problem
    "insufficient_data",  # not enough records to calculate
]


class DeliveryDimension(BaseModel):
    name: str
    status: DimensionStatus
    score_pct: int | None = None          # 0-100, None when insufficient data
    explanation: str
    record_count: int
    detail_url: str = ""                  # relative URL to the underlying records


class DeliveryRadar(BaseModel):
    scope_coverage: DeliveryDimension
    evidence_quality: DeliveryDimension
    verification_status: DeliveryDimension
    change_exposure: DeliveryDimension
    unresolved_risks: DeliveryDimension
    calculated_at: datetime
    baseline_id: str
    baseline_number: int
    run_id: str | None = None             # ID of the latest delivery-intelligence run used


# ---------------------------------------------------------------------------
# Project commitment summary
# ---------------------------------------------------------------------------

class CommitmentSummary(BaseModel):
    project_id: str
    project_name: str
    baseline_id: str
    baseline_number: int
    baseline_created_at: datetime
    total_approved_requirements: int
    requirements_with_evidence: int
    requirements_without_evidence: int
    requirements_needing_verification: int
    open_high_priority_findings: int     # open risks with severity=high or critical


# ---------------------------------------------------------------------------
# Promise vs. Reality comparison row
# ---------------------------------------------------------------------------

RequirementAssessment = Literal[
    "supported",
    "partially_supported",
    "not_supported",
    "unverified",
    "contradictory_evidence",
    "stale_evidence",
    "needs_human_review",
]


class EvidenceItem(BaseModel):
    artifact_id: str
    external_id: str
    title: str
    kind: str
    status: str
    provider: str
    url: str | None
    updated_at: datetime
    is_stale: bool
    stale_reason: str = ""


class PromiseRow(BaseModel):
    requirement_id: str
    requirement_code: str
    requirement_version_id: str
    title: str
    content: str
    acceptance_criteria: str
    baseline_number: int
    source_document_id: str | None
    evidence: list[EvidenceItem]
    assessment: RequirementAssessment
    assessment_explanation: str
    delivery_finding_id: str | None
    delivery_run_id: str | None


class PromiseVsRealityPage(BaseModel):
    items: list[PromiseRow]
    total: int
    page: int
    baseline_id: str
    baseline_number: int


# ---------------------------------------------------------------------------
# Scope change timeline
# ---------------------------------------------------------------------------

TimelineEventKind = Literal[
    "baseline_published",
    "requirement_created",
    "requirement_revised",
    "requirement_approved",
    "requirement_rejected",
    "finding_confirmed",
    "finding_dismissed",
    "risk_opened",
    "risk_resolved",
    "risk_acknowledged",
    "artifact_linked",
    "artifact_link_accepted",
    "artifact_link_rejected",
    "delivery_analysis_run",
]


class TimelineEvent(BaseModel):
    event_id: str
    kind: TimelineEventKind
    title: str
    occurred_at: datetime
    actor_id: str | None = None
    actor_display: str | None = None
    target_id: str
    previous_state: str | None = None
    new_state: str | None = None
    related_requirement_code: str | None = None
    source_ref: str | None = None          # Audit event ID or model ID
    detail_url: str = ""


class TimelinePage(BaseModel):
    items: list[TimelineEvent]
    total: int
    page: int


# ---------------------------------------------------------------------------
# Evidence traceability row
# ---------------------------------------------------------------------------

class TraceabilityRow(BaseModel):
    requirement_id: str
    requirement_code: str
    requirement_version_id: str
    title: str
    baseline_number: int
    jira_issues: list[str]                 # external_ids of Jira artifacts
    implementation_evidence: list[EvidenceItem]
    verification_evidence: list[EvidenceItem]
    status: RequirementAssessment
    evidence_gaps: list[str]              # human-readable gap descriptions


class TraceabilityPageOut(BaseModel):
    items: list[TraceabilityRow]
    total: int
    page: int
    baseline_id: str


# ---------------------------------------------------------------------------
# Evidence freshness
# ---------------------------------------------------------------------------

FreshnessStatus = Literal[
    "current",
    "stale",
    "invalidated",
    "conflicting",
    "missing",
    "needs_human_review",
]


class FreshnessItem(BaseModel):
    artifact_id: str
    external_id: str
    title: str
    kind: str
    provider: str
    url: str | None
    current_status: str                    # artifact status field
    freshness: FreshnessStatus
    freshness_reason: str
    last_updated: datetime
    requirement_version_id: str
    requirement_code: str
    link_id: str


class FreshnessPageOut(BaseModel):
    items: list[FreshnessItem]
    total: int
    page: int
    baseline_id: str


# ---------------------------------------------------------------------------
# Executive brief
# ---------------------------------------------------------------------------

class ExecutiveBriefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    project_id: str
    project_name: str
    baseline_id: str
    baseline_number: int
    generated_at: datetime
    # Delivery progress
    total_requirements: int
    supported_count: int
    partially_supported_count: int
    not_supported_count: int
    unverified_count: int
    # Scope changes
    scope_change_summary: str
    confirmed_findings_count: int
    pending_findings_count: int
    # Evidence
    evidence_gaps_count: int
    stale_evidence_count: int
    # Risks
    open_critical_risks: int
    open_high_risks: int
    # Decisions
    decisions_required: list[str]
    recommended_actions: list[str]
    # Provenance
    radar: DeliveryRadar
    snapshot_id: str | None = None        # ReportSnapshot.id if one was created


class ExecutiveBriefCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline_id: str
    save_snapshot: bool = False
