"""Promise vs. Reality aggregation service.

Deterministic calculations only.  No LLM calls.  Every number is traceable to
an existing model row.  Missing evidence is never converted to a passed status.
"""

from __future__ import annotations

from datetime import UTC, datetime
from math import floor
from typing import cast

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.analysis_models import Finding
from app.domains.delivery.delivery_intelligence_models import (
    DeliveryFinding,
    DeliveryIntelligenceRun,
)
from app.domains.integrations.integration_access import current_artifact_clause
from app.requirement_models import (
    Baseline,
    BaselineItem,
    Requirement,
    RequirementVersion,
)
from app.domains.risk.risk_models import ProjectRisk
from app.evidence_models import ArtifactLink, DeliveryArtifact
from app.models import AuditEvent, Project, User
from app.domains.delivery.promise_vs_reality_schemas import (
    CommitmentSummary,
    DeliveryDimension,
    DeliveryRadar,
    DimensionStatus,
    EvidenceItem,
    ExecutiveBriefCreate,
    ExecutiveBriefOut,
    FreshnessItem,
    FreshnessPageOut,
    FreshnessStatus,
    PromiseRow,
    PromiseVsRealityPage,
    RequirementAssessment,
    TimelineEvent,
    TimelineEventKind,
    TimelinePage,
    TraceabilityPageOut,
    TraceabilityRow,
)
from app.security import Principal, project_access

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FAILED_TEST_STATUSES = {"failed", "fail", "failure", "blocked", "error"}
_PASSED_TEST_STATUSES = {"passed", "pass", "success", "succeeded"}


def _now() -> datetime:
    return datetime.now(UTC)


def _status(score_pct: int | None) -> DimensionStatus:
    if score_pct is None:
        return "insufficient_data"
    if score_pct >= 70:
        return "good"
    if score_pct >= 40:
        return "warning"
    return "critical"


def _require_latest_baseline(db: Session, project_id: str, baseline_id: str) -> Baseline:
    row = db.scalar(
        select(Baseline).where(Baseline.project_id == project_id, Baseline.id == baseline_id)
    )
    if not row:
        raise HTTPException(404, "Baseline not found")
    return row


def _baseline_items(db: Session, project_id: str, baseline_id: str) -> list[BaselineItem]:
    return list(
        db.scalars(
            select(BaselineItem).where(
                BaselineItem.project_id == project_id,
                BaselineItem.baseline_id == baseline_id,
            )
        )
    )


def _version_map(
    db: Session, project_id: str, version_ids: list[str]
) -> dict[str, RequirementVersion]:
    if not version_ids:
        return {}
    return {
        rv.id: rv
        for rv in db.scalars(
            select(RequirementVersion).where(
                RequirementVersion.project_id == project_id,
                RequirementVersion.id.in_(version_ids),
            )
        )
    }


def _requirement_code_map(
    db: Session, project_id: str, requirement_ids: list[str]
) -> dict[str, str]:
    if not requirement_ids:
        return {}
    return {
        req.id: req.code
        for req in db.scalars(
            select(Requirement).where(
                Requirement.project_id == project_id,
                Requirement.id.in_(requirement_ids),
            )
        )
    }


def _accepted_links(
    db: Session, project_id: str, version_ids: list[str]
) -> dict[str, list[tuple[ArtifactLink, DeliveryArtifact]]]:
    """Return accepted, current-revision links grouped by requirement_version_id."""
    if not version_ids:
        return {}
    rows = list(
        db.execute(
            select(ArtifactLink, DeliveryArtifact)
            .join(DeliveryArtifact, ArtifactLink.artifact_id == DeliveryArtifact.id)
            .where(
                ArtifactLink.project_id == project_id,
                ArtifactLink.requirement_version_id.in_(version_ids),
                ArtifactLink.review_status == "accepted",
                current_artifact_clause(),
            )
        )
    )
    grouped: dict[str, list[tuple[ArtifactLink, DeliveryArtifact]]] = {v: [] for v in version_ids}
    for link, artifact in rows:
        grouped[link.requirement_version_id].append((link, artifact))
    return grouped


def _all_links(
    db: Session, project_id: str, version_ids: list[str]
) -> dict[str, list[tuple[ArtifactLink, DeliveryArtifact]]]:
    """All links (all statuses) for freshness analysis."""
    if not version_ids:
        return {}
    rows = list(
        db.execute(
            select(ArtifactLink, DeliveryArtifact)
            .join(DeliveryArtifact, ArtifactLink.artifact_id == DeliveryArtifact.id)
            .where(
                ArtifactLink.project_id == project_id,
                ArtifactLink.requirement_version_id.in_(version_ids),
            )
        )
    )
    grouped: dict[str, list[tuple[ArtifactLink, DeliveryArtifact]]] = {v: [] for v in version_ids}
    for link, artifact in rows:
        grouped[link.requirement_version_id].append((link, artifact))
    return grouped


def _to_evidence_item(link: ArtifactLink, artifact: DeliveryArtifact) -> EvidenceItem:
    # An artifact link is stale when the artifact revision it was accepted against
    # differs from the artifact's current revision.
    is_stale = (
        link.artifact_revision is not None
        and link.artifact_revision != artifact.revision
    )
    stale_reason = (
        "Evidence record was updated after the link was reviewed. Review again."
        if is_stale
        else ""
    )
    return EvidenceItem(
        artifact_id=artifact.id,
        external_id=artifact.external_id,
        title=artifact.title,
        kind=artifact.kind,
        status=artifact.status,
        provider=artifact.provider,
        url=artifact.url,
        updated_at=artifact.updated_at,
        is_stale=is_stale,
        stale_reason=stale_reason,
    )


def _assess_requirement(
    links_with_artifacts: list[tuple[ArtifactLink, DeliveryArtifact]],
    delivery_finding: DeliveryFinding | None,
) -> tuple[RequirementAssessment, str]:
    """
    Deterministic assessment.  Calculation rules:

    1.  If there are no accepted links → not_supported
        (missing evidence ≠ missing implementation, stated in explanation)
    2.  If any accepted link is stale → stale_evidence
    3.  If any accepted test artifact has a failed status → contradictory_evidence
    4.  If there is at least one accepted test artifact with passed status → supported
    5.  If there is accepted non-test evidence but no test → partially_supported
    6.  If a delivery finding exists and its review_status is 'confirmed' → supported
    7.  If a delivery finding review_status is 'request_more_evidence' → needs_human_review
    8.  Default for accepted links with no test → partially_supported
    """
    if not links_with_artifacts:
        return (
            "not_supported",
            "No accepted delivery evidence is linked to this requirement. "
            "Missing evidence does not prove the implementation is absent — "
            "it means no reviewed record exists yet.",
        )

    stale = [
        (link, art)
        for link, art in links_with_artifacts
        if link.artifact_revision is not None and link.artifact_revision != art.revision
    ]
    if stale:
        return (
            "stale_evidence",
            f"{len(stale)} linked evidence record(s) changed since the link was reviewed. "
            "Review again to confirm the evidence still supports this requirement.",
        )

    contradictory = [
        (link, art)
        for link, art in links_with_artifacts
        if art.kind == "test" and art.status.casefold() in _FAILED_TEST_STATUSES
    ]
    if contradictory:
        return (
            "contradictory_evidence",
            f"{len(contradictory)} accepted test record(s) report failure. "
            "A passing task does not override a failing acceptance test.",
        )

    if delivery_finding:
        if delivery_finding.review_status == "request_more_evidence":
            return (
                "needs_human_review",
                "A reviewer has requested more evidence before this requirement can be confirmed.",
            )

    passing_tests = [
        (link, art)
        for link, art in links_with_artifacts
        if art.kind == "test" and art.status.casefold() in _PASSED_TEST_STATUSES
    ]
    if passing_tests:
        return (
            "supported",
            f"At least {len(passing_tests)} accepted test record(s) with passing status are "
            "linked. The delivery finding supports this requirement.",
        )

    return (
        "partially_supported",
        f"{len(links_with_artifacts)} accepted evidence record(s) are linked, "
        "but none is a passed acceptance test. "
        "Adding a verified test record would strengthen the assessment.",
    )


# ---------------------------------------------------------------------------
# Commitment summary
# ---------------------------------------------------------------------------

def commitment_summary(
    project_id: str, baseline_id: str, auth: Principal, db: Session
) -> CommitmentSummary:
    project, _ = project_access(db, auth, project_id)
    baseline = _require_latest_baseline(db, project_id, baseline_id)
    items = _baseline_items(db, project_id, baseline_id)
    version_ids = [item.requirement_version_id for item in items]
    accepted = _accepted_links(db, project_id, version_ids)

    with_evidence = sum(1 for v in version_ids if accepted.get(v))
    without_evidence = len(version_ids) - with_evidence

    # "Needs verification": accepted links but no passed test
    needing_verification = 0
    for version_id, pairs in accepted.items():
        if pairs:
            has_passing_test = any(
                art.kind == "test" and art.status.casefold() in _PASSED_TEST_STATUSES
                for _, art in pairs
            )
            if not has_passing_test:
                needing_verification += 1

    high_priority_risks = db.scalar(
        select(func.count(ProjectRisk.id)).where(
            ProjectRisk.project_id == project_id,
            ProjectRisk.status == "open",
            ProjectRisk.severity.in_(["high", "critical"]),
        )
    ) or 0

    return CommitmentSummary(
        project_id=project.id,
        project_name=project.name,
        baseline_id=baseline.id,
        baseline_number=baseline.number,
        baseline_created_at=baseline.created_at,
        total_approved_requirements=len(version_ids),
        requirements_with_evidence=with_evidence,
        requirements_without_evidence=without_evidence,
        requirements_needing_verification=needing_verification,
        open_high_priority_findings=high_priority_risks,
    )


# ---------------------------------------------------------------------------
# Delivery radar
# ---------------------------------------------------------------------------

def delivery_radar(
    project_id: str, baseline_id: str, auth: Principal, db: Session
) -> DeliveryRadar:
    project_access(db, auth, project_id)
    baseline = _require_latest_baseline(db, project_id, baseline_id)
    items = _baseline_items(db, project_id, baseline_id)
    version_ids = [item.requirement_version_id for item in items]
    total = len(version_ids)
    base_url = f"/projects/{project_id}"

    if total == 0:
        # No requirements → every dimension is insufficient_data
        no_data = DeliveryDimension(
            name="",
            status="insufficient_data",
            score_pct=None,
            explanation="This baseline contains no requirements.",
            record_count=0,
        )
        return DeliveryRadar(
            scope_coverage=no_data.model_copy(update={"name": "Scope Coverage"}),
            evidence_quality=no_data.model_copy(update={"name": "Evidence Quality"}),
            verification_status=no_data.model_copy(update={"name": "Verification Status"}),
            change_exposure=no_data.model_copy(update={"name": "Change Exposure"}),
            unresolved_risks=no_data.model_copy(update={"name": "Unresolved Risks"}),
            calculated_at=_now(),
            baseline_id=baseline_id,
            baseline_number=baseline.number,
        )

    accepted = _accepted_links(db, project_id, version_ids)

    # --- 1. Scope Coverage ---
    # Percentage of approved requirements with at least one accepted, non-stale evidence link.
    with_current_evidence = sum(
        1
        for v_id, pairs in accepted.items()
        if any(
            link.artifact_revision is not None and link.artifact_revision == art.revision
            for link, art in pairs
        )
    )
    scope_pct = floor(100 * with_current_evidence / total)
    scope_dimension = DeliveryDimension(
        name="Scope Coverage",
        status=_status(scope_pct),
        score_pct=scope_pct,
        explanation=(
            f"{with_current_evidence} of {total} requirements have at least one accepted, "
            "current evidence record. "
            "Calculation: (requirements with accepted current evidence) / (total requirements)."
        ),
        record_count=with_current_evidence,
        detail_url=f"{base_url}/promise-vs-reality",
    )

    # --- 2. Evidence Quality ---
    # For requirements that have any accepted links, what fraction have a passed test record?
    # This distinguishes "task completed" claims from verified acceptance tests.
    total_with_evidence = sum(1 for v_id in version_ids if accepted.get(v_id))
    if total_with_evidence == 0:
        eq_dimension = DeliveryDimension(
            name="Evidence Quality",
            status="insufficient_data",
            score_pct=None,
            explanation=(
                "No requirements have accepted evidence links yet. "
                "Evidence quality cannot be calculated."
            ),
            record_count=0,
            detail_url=f"{base_url}/evidence",
        )
    else:
        with_passing_test = sum(
            1
            for v_id, pairs in accepted.items()
            if pairs
            and any(
                art.kind == "test" and art.status.casefold() in _PASSED_TEST_STATUSES
                for _, art in pairs
            )
        )
        eq_pct = floor(100 * with_passing_test / total_with_evidence)
        eq_dimension = DeliveryDimension(
            name="Evidence Quality",
            status=_status(eq_pct),
            score_pct=eq_pct,
            explanation=(
                f"{with_passing_test} of {total_with_evidence} evidence-linked requirements "
                "include at least one accepted passing test record. "
                "Calculation: (requirements with passing test) / (requirements with any evidence)."
            ),
            record_count=with_passing_test,
            detail_url=f"{base_url}/evidence#traceability",
        )

    # --- 3. Verification Status ---
    # Percentage of all requirements that have a 'confirmed' delivery finding.
    # A delivery finding is confirmed when a lead or reviewer decided it in the
    # delivery-intelligence run.
    latest_run = db.scalar(
        select(DeliveryIntelligenceRun)
        .where(
            DeliveryIntelligenceRun.project_id == project_id,
            DeliveryIntelligenceRun.baseline_id == baseline_id,
        )
        .order_by(DeliveryIntelligenceRun.created_at.desc())
        .limit(1)
    )
    confirmed_count = 0
    run_id: str | None = None
    if latest_run:
        run_id = latest_run.id
        confirmed_count = db.scalar(
            select(func.count(DeliveryFinding.id)).where(
                DeliveryFinding.project_id == project_id,
                DeliveryFinding.run_id == latest_run.id,
                DeliveryFinding.review_status == "confirmed",
            )
        ) or 0
    if latest_run is None:
        vs_dimension = DeliveryDimension(
            name="Verification Status",
            status="insufficient_data",
            score_pct=None,
            explanation=(
                "No delivery-intelligence run has been performed for this baseline. "
                "Run an analysis to generate verifiable findings."
            ),
            record_count=0,
            detail_url=f"{base_url}/delivery-intelligence",
        )
    else:
        vs_pct = floor(100 * confirmed_count / total)
        vs_dimension = DeliveryDimension(
            name="Verification Status",
            status=_status(vs_pct),
            score_pct=vs_pct,
            explanation=(
                f"{confirmed_count} of {total} requirements have a confirmed delivery finding "
                f"from the latest analysis run ({latest_run.created_at.strftime('%Y-%m-%d %H:%M UTC')}). "
                "Calculation: (confirmed findings) / (total requirements in baseline)."
            ),
            record_count=confirmed_count,
            detail_url=f"{base_url}/delivery-intelligence",
        )

    # --- 4. Change Exposure ---
    # Proportion of approved requirements that have at least one PENDING (unreviewed) Finding
    # (scope-change proposals) linked to them.
    pending_finding_req_ids = set(
        db.scalars(
            select(Finding.requirement_version_id).where(
                Finding.project_id == project_id,
                Finding.requirement_version_id.in_(version_ids),
                Finding.review_status == "pending",
                Finding.requirement_version_id.is_not(None),
            )
        )
    )
    confirmed_finding_req_ids = set(
        db.scalars(
            select(Finding.requirement_version_id).where(
                Finding.project_id == project_id,
                Finding.requirement_version_id.in_(version_ids),
                Finding.review_status == "confirmed",
                Finding.requirement_version_id.is_not(None),
            )
        )
    )
    affected_ids = pending_finding_req_ids | confirmed_finding_req_ids
    affected_count = len(affected_ids)
    if affected_count == 0:
        ce_dimension = DeliveryDimension(
            name="Change Exposure",
            status="good",
            score_pct=100,
            explanation=(
                "No scope-change proposals are linked to requirements in this baseline. "
                "All requirements appear unaffected by recorded change requests."
            ),
            record_count=0,
            detail_url=f"{base_url}/analysis#findings",
        )
    else:
        # Lower = worse: a high proportion of changed requirements is a risk.
        unchanged_pct = floor(100 * (total - affected_count) / total)
        ce_dimension = DeliveryDimension(
            name="Change Exposure",
            status=_status(unchanged_pct),
            score_pct=unchanged_pct,
            explanation=(
                f"{affected_count} of {total} requirements are linked to scope-change proposals "
                f"({len(pending_finding_req_ids)} pending, "
                f"{len(confirmed_finding_req_ids)} confirmed). "
                "Calculation: (unaffected requirements) / (total requirements). "
                "Review the analysis findings to understand the scope impact."
            ),
            record_count=affected_count,
            detail_url=f"{base_url}/analysis#findings",
        )

    # --- 5. Unresolved Risks ---
    # Count of open risks; convert to a 0-100 score where 0 open = 100.
    # Cap decay at 10 open high/critical risks = 0 score for readability.
    open_critical = db.scalar(
        select(func.count(ProjectRisk.id)).where(
            ProjectRisk.project_id == project_id,
            ProjectRisk.status == "open",
            ProjectRisk.severity == "critical",
        )
    ) or 0
    open_high = db.scalar(
        select(func.count(ProjectRisk.id)).where(
            ProjectRisk.project_id == project_id,
            ProjectRisk.status == "open",
            ProjectRisk.severity == "high",
        )
    ) or 0
    open_medium = db.scalar(
        select(func.count(ProjectRisk.id)).where(
            ProjectRisk.project_id == project_id,
            ProjectRisk.status == "open",
            ProjectRisk.severity == "medium",
        )
    ) or 0
    total_open = open_critical + open_high + open_medium
    # Weight: critical=3, high=2, medium=1; cap at 20 weighted points = 0%
    weighted = min(open_critical * 3 + open_high * 2 + open_medium, 20)
    risk_pct = max(0, floor(100 * (20 - weighted) / 20))
    ur_dimension = DeliveryDimension(
        name="Unresolved Risks",
        status=_status(risk_pct),
        score_pct=risk_pct,
        explanation=(
            f"{total_open} open risk signal(s): {open_critical} critical, "
            f"{open_high} high, {open_medium} medium. "
            "Score = 100 − (weighted risk points / 20 × 100); "
            "capped at 0 when weighted points ≥ 20."
        ),
        record_count=total_open,
        detail_url=f"{base_url}/risks",
    )

    return DeliveryRadar(
        scope_coverage=scope_dimension,
        evidence_quality=eq_dimension,
        verification_status=vs_dimension,
        change_exposure=ce_dimension,
        unresolved_risks=ur_dimension,
        calculated_at=_now(),
        baseline_id=baseline_id,
        baseline_number=baseline.number,
        run_id=run_id,
    )


# ---------------------------------------------------------------------------
# Promise vs. Reality comparison (paged)
# ---------------------------------------------------------------------------

def promise_vs_reality_page(
    project_id: str,
    baseline_id: str,
    auth: Principal,
    db: Session,
    page: int = 1,
    page_size: int = 25,
) -> PromiseVsRealityPage:
    project_access(db, auth, project_id)
    baseline = _require_latest_baseline(db, project_id, baseline_id)
    items = _baseline_items(db, project_id, baseline_id)
    version_ids = [item.requirement_version_id for item in items]
    total = len(version_ids)

    # Paginate the item list
    start = (page - 1) * page_size
    page_items = items[start: start + page_size]
    page_version_ids = [item.requirement_version_id for item in page_items]

    versions = _version_map(db, project_id, page_version_ids)
    # Requirement IDs
    req_ids = [versions[v_id].requirement_id for v_id in page_version_ids if v_id in versions]
    codes = _requirement_code_map(db, project_id, req_ids)

    accepted = _accepted_links(db, project_id, page_version_ids)

    # Latest delivery findings for this page's requirements
    latest_run = db.scalar(
        select(DeliveryIntelligenceRun)
        .where(
            DeliveryIntelligenceRun.project_id == project_id,
            DeliveryIntelligenceRun.baseline_id == baseline_id,
        )
        .order_by(DeliveryIntelligenceRun.created_at.desc())
        .limit(1)
    )
    findings_by_version: dict[str, DeliveryFinding] = {}
    if latest_run:
        for finding in db.scalars(
            select(DeliveryFinding).where(
                DeliveryFinding.project_id == project_id,
                DeliveryFinding.run_id == latest_run.id,
                DeliveryFinding.requirement_version_id.in_(page_version_ids),
            )
        ):
            findings_by_version[finding.requirement_version_id] = finding

    rows: list[PromiseRow] = []
    for item in page_items:
        v_id = item.requirement_version_id
        rv = versions.get(v_id)
        if rv is None:
            continue
        pairs = accepted.get(v_id, [])
        finding = findings_by_version.get(v_id)
        assessment, explanation = _assess_requirement(pairs, finding)
        evidence_items = [_to_evidence_item(link, art) for link, art in pairs]
        rows.append(
            PromiseRow(
                requirement_id=rv.requirement_id,
                requirement_code=codes.get(rv.requirement_id, item.requirement_code),
                requirement_version_id=v_id,
                title=rv.title,
                content=rv.content,
                acceptance_criteria=rv.acceptance_criteria,
                baseline_number=baseline.number,
                source_document_id=rv.source_version_id,
                evidence=evidence_items,
                assessment=assessment,
                assessment_explanation=explanation,
                delivery_finding_id=finding.id if finding else None,
                delivery_run_id=latest_run.id if latest_run else None,
            )
        )

    return PromiseVsRealityPage(
        items=rows,
        total=total,
        page=page,
        baseline_id=baseline_id,
        baseline_number=baseline.number,
    )


# ---------------------------------------------------------------------------
# Scope change timeline
# ---------------------------------------------------------------------------

def _map_audit_to_timeline_kind(event_type: str) -> TimelineEventKind | None:
    mapping: dict[str, TimelineEventKind] = {
        "baseline.published": "baseline_published",
        "requirement.created": "requirement_created",
        "requirement.revised": "requirement_revised",
        "requirement.approved": "requirement_approved",
        "requirement.rejected": "requirement_rejected",
        "finding.confirmed": "finding_confirmed",
        "finding.dismissed": "finding_dismissed",
        "risk.opened": "risk_opened",
        "risk.resolved": "risk_resolved",
        "risk.acknowledged": "risk_acknowledged",
        "delivery_intelligence.analyzed": "delivery_analysis_run",
    }
    return mapping.get(event_type)


def scope_change_timeline(
    project_id: str,
    auth: Principal,
    db: Session,
    page: int = 1,
    page_size: int = 50,
    event_type_filter: str | None = None,
) -> TimelinePage:
    project_access(db, auth, project_id)

    mapped_types = list(
        {
            "baseline.published",
            "requirement.created",
            "requirement.revised",
            "requirement.approved",
            "requirement.rejected",
            "finding.confirmed",
            "finding.dismissed",
            "risk.opened",
            "risk.resolved",
            "risk.acknowledged",
            "delivery_intelligence.analyzed",
        }
    )
    if event_type_filter:
        # Keep only audit event types that map to the requested kind
        reverse: dict[str, str] = {
            v: k
            for k, v in {
                "baseline.published": "baseline_published",
                "requirement.created": "requirement_created",
                "requirement.revised": "requirement_revised",
                "requirement.approved": "requirement_approved",
                "requirement.rejected": "requirement_rejected",
                "finding.confirmed": "finding_confirmed",
                "finding.dismissed": "finding_dismissed",
                "risk.opened": "risk_opened",
                "risk.resolved": "risk_resolved",
                "risk.acknowledged": "risk_acknowledged",
                "delivery_intelligence.analyzed": "delivery_analysis_run",
            }.items()
        }
        audit_type = reverse.get(event_type_filter)
        mapped_types = [audit_type] if audit_type else []

    total_q = select(func.count(AuditEvent.id)).where(
        AuditEvent.project_id == project_id,
        AuditEvent.event_type.in_(mapped_types),
    )
    total = db.scalar(total_q) or 0

    events = list(
        db.execute(
            select(AuditEvent, User)
            .outerjoin(User, User.id == AuditEvent.actor_id)
            .where(
                AuditEvent.project_id == project_id,
                AuditEvent.event_type.in_(mapped_types),
            )
            .order_by(AuditEvent.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    # Pre-fetch requirement codes for events that reference requirement IDs
    target_ids = [str(e.target_id) for e, _ in events]
    # Try to find requirement codes matching target IDs (many will not be requirements)
    from app.requirement_models import RequirementVersion as RV

    rv_code_map: dict[str, str] = {}
    if target_ids:
        from app.requirement_models import Requirement as Req

        for rv in db.execute(
            select(RV.id, Req.code)
            .join(Req, Req.id == RV.requirement_id)
            .where(RV.project_id == project_id, RV.id.in_(target_ids))
        ):
            rv_code_map[rv[0]] = rv[1]

    result: list[TimelineEvent] = []
    for audit_event, user in events:
        kind = _map_audit_to_timeline_kind(audit_event.event_type)
        if not kind:
            continue
        details = cast(dict, audit_event.details or {})
        req_code = rv_code_map.get(audit_event.target_id)
        # Build human-readable title
        title_map: dict[TimelineEventKind, str] = {
            "baseline_published": f"Baseline B{details.get('number', '')} published",
            "requirement_created": f"Requirement {req_code or audit_event.target_id} created",
            "requirement_revised": f"Requirement {req_code or audit_event.target_id} revised",
            "requirement_approved": f"Requirement {req_code or audit_event.target_id} approved",
            "requirement_rejected": f"Requirement {req_code or audit_event.target_id} rejected",
            "finding_confirmed": "Scope-change finding confirmed",
            "finding_dismissed": "Scope-change finding dismissed",
            "risk_opened": "New risk signal detected",
            "risk_resolved": "Risk signal resolved",
            "risk_acknowledged": "Risk acknowledged",
            "delivery_analysis_run": "Delivery intelligence analysis run",
        }
        new_state_map: dict[TimelineEventKind, str] = {
            "requirement_approved": "approved",
            "requirement_rejected": "rejected",
            "requirement_revised": f"v{details.get('version', '')}",
            "finding_confirmed": "confirmed",
            "finding_dismissed": "dismissed",
            "risk_resolved": "resolved",
            "risk_acknowledged": "acknowledged",
        }
        base_path = f"/projects/{project_id}"
        url_map: dict[TimelineEventKind, str] = {
            "baseline_published": f"{base_path}/requirements#baselines",
            "requirement_created": f"{base_path}/requirements",
            "requirement_revised": f"{base_path}/requirements",
            "requirement_approved": f"{base_path}/requirements",
            "requirement_rejected": f"{base_path}/requirements",
            "finding_confirmed": f"{base_path}/analysis#findings",
            "finding_dismissed": f"{base_path}/analysis#findings",
            "risk_opened": f"{base_path}/risks",
            "risk_resolved": f"{base_path}/risks",
            "risk_acknowledged": f"{base_path}/risks",
            "delivery_analysis_run": f"{base_path}/delivery-intelligence",
        }
        result.append(
            TimelineEvent(
                event_id=audit_event.id,
                kind=kind,
                title=title_map.get(kind, audit_event.event_type),
                occurred_at=audit_event.created_at,
                actor_id=audit_event.actor_id,
                actor_display=user.display_name if user else None,
                target_id=audit_event.target_id,
                new_state=new_state_map.get(kind),
                related_requirement_code=req_code,
                source_ref=audit_event.id,
                detail_url=url_map.get(kind, base_path),
            )
        )

    return TimelinePage(items=result, total=total, page=page)


# ---------------------------------------------------------------------------
# Evidence traceability (paged)
# ---------------------------------------------------------------------------

def traceability_page(
    project_id: str,
    baseline_id: str,
    auth: Principal,
    db: Session,
    page: int = 1,
    page_size: int = 25,
    q: str = "",
) -> TraceabilityPageOut:
    project_access(db, auth, project_id)
    baseline = _require_latest_baseline(db, project_id, baseline_id)
    items = _baseline_items(db, project_id, baseline_id)
    version_ids = [item.requirement_version_id for item in items]
    total = len(version_ids)

    start = (page - 1) * page_size
    page_items = items[start: start + page_size]
    page_version_ids = [item.requirement_version_id for item in page_items]

    versions = _version_map(db, project_id, page_version_ids)
    req_ids = [versions[v_id].requirement_id for v_id in page_version_ids if v_id in versions]
    codes = _requirement_code_map(db, project_id, req_ids)

    # All links (all review_status values) for traceability
    all_lnks = _all_links(db, project_id, page_version_ids)
    accepted = _accepted_links(db, project_id, page_version_ids)

    # Latest delivery findings
    latest_run = db.scalar(
        select(DeliveryIntelligenceRun)
        .where(
            DeliveryIntelligenceRun.project_id == project_id,
            DeliveryIntelligenceRun.baseline_id == baseline_id,
        )
        .order_by(DeliveryIntelligenceRun.created_at.desc())
        .limit(1)
    )
    findings_by_version: dict[str, DeliveryFinding] = {}
    if latest_run:
        for finding in db.scalars(
            select(DeliveryFinding).where(
                DeliveryFinding.project_id == project_id,
                DeliveryFinding.run_id == latest_run.id,
                DeliveryFinding.requirement_version_id.in_(page_version_ids),
            )
        ):
            findings_by_version[finding.requirement_version_id] = finding

    rows: list[TraceabilityRow] = []
    for item in page_items:
        v_id = item.requirement_version_id
        rv = versions.get(v_id)
        if rv is None:
            continue

        code = codes.get(rv.requirement_id, item.requirement_code)
        # Apply search filter
        if q and q.lower() not in rv.title.lower() and q.lower() not in code.lower():
            continue

        all_pairs = all_lnks.get(v_id, [])
        acc_pairs = accepted.get(v_id, [])
        finding = findings_by_version.get(v_id)
        assessment, _ = _assess_requirement(acc_pairs, finding)

        jira_issues = [
            art.external_id
            for _, art in all_pairs
            if art.provider in ("jira", "atlassian") or art.external_id.upper().startswith(
                tuple(["JIRA-", "TASK-", "BUG-", "STORY-", "EPIC-"])
            )
        ]
        impl_evidence = [
            _to_evidence_item(link, art)
            for link, art in acc_pairs
            if art.kind in ("task", "pull_request", "deployment", "manual")
        ]
        verify_evidence = [
            _to_evidence_item(link, art)
            for link, art in acc_pairs
            if art.kind == "test"
        ]

        gaps: list[str] = []
        if not acc_pairs:
            gaps.append("No accepted evidence links")
        if not verify_evidence:
            gaps.append("No acceptance test record")
        if not impl_evidence:
            gaps.append("No implementation task or PR record")
        stale_count = sum(
            1
            for link, art in acc_pairs
            if link.artifact_revision is not None and link.artifact_revision != art.revision
        )
        if stale_count:
            gaps.append(f"{stale_count} evidence record(s) changed after last review")

        rows.append(
            TraceabilityRow(
                requirement_id=rv.requirement_id,
                requirement_code=code,
                requirement_version_id=v_id,
                title=rv.title,
                baseline_number=baseline.number,
                jira_issues=jira_issues,
                implementation_evidence=impl_evidence,
                verification_evidence=verify_evidence,
                status=assessment,
                evidence_gaps=gaps,
            )
        )

    return TraceabilityPageOut(
        items=rows,
        total=total,
        page=page,
        baseline_id=baseline_id,
    )


# ---------------------------------------------------------------------------
# Evidence freshness
# ---------------------------------------------------------------------------

def evidence_freshness(
    project_id: str,
    baseline_id: str,
    auth: Principal,
    db: Session,
    page: int = 1,
    page_size: int = 50,
) -> FreshnessPageOut:
    project_access(db, auth, project_id)
    baseline = _require_latest_baseline(db, project_id, baseline_id)
    items = _baseline_items(db, project_id, baseline_id)
    version_ids = [item.requirement_version_id for item in items]
    all_versions = _version_map(db, project_id, version_ids)
    req_ids = [rv.requirement_id for rv in all_versions.values()]
    codes = _requirement_code_map(db, project_id, req_ids)
    version_to_code: dict[str, str] = {
        v_id: codes.get(rv.requirement_id, "?")
        for v_id, rv in all_versions.items()
    }

    all_lnks = _all_links(db, project_id, version_ids)

    freshness_rows: list[FreshnessItem] = []
    for v_id, pairs in all_lnks.items():
        for link, artifact in pairs:
            freshness: FreshnessStatus
            reason: str

            if link.review_status == "rejected":
                freshness = "invalidated"
                reason = "This evidence link was rejected by a reviewer."
            elif link.review_status == "proposed":
                freshness = "needs_human_review"
                reason = "This link is proposed but has not yet been reviewed by a lead."
            elif (
                link.artifact_revision is not None
                and link.artifact_revision != artifact.revision
            ):
                freshness = "stale"
                reason = (
                    f"Evidence was at revision {link.artifact_revision} when reviewed; "
                    f"current revision is {artifact.revision}. Review again."
                )
            elif artifact.kind == "test" and artifact.status.casefold() in _FAILED_TEST_STATUSES:
                freshness = "conflicting"
                reason = (
                    f"Accepted test record has status '{artifact.status}' (failing). "
                    "This directly conflicts with delivery evidence."
                )
            else:
                freshness = "current"
                reason = "Accepted link is current with the latest artifact revision."

            freshness_rows.append(
                FreshnessItem(
                    artifact_id=artifact.id,
                    external_id=artifact.external_id,
                    title=artifact.title,
                    kind=artifact.kind,
                    provider=artifact.provider,
                    url=artifact.url,
                    current_status=artifact.status,
                    freshness=freshness,
                    freshness_reason=reason,
                    last_updated=artifact.updated_at,
                    requirement_version_id=v_id,
                    requirement_code=version_to_code.get(v_id, "?"),
                    link_id=link.id,
                )
            )

    # Sort: stale/conflicting/needs_review first
    priority = {
        "conflicting": 0,
        "stale": 1,
        "needs_human_review": 2,
        "invalidated": 3,
        "missing": 4,
        "current": 5,
    }
    freshness_rows.sort(key=lambda r: (priority.get(r.freshness, 9), r.last_updated))

    # Add missing entries (requirements with zero links)
    all_linked_vids = {r.requirement_version_id for r in freshness_rows}
    for item in items:
        if item.requirement_version_id not in all_linked_vids:
            rv = all_versions.get(item.requirement_version_id)
            # We don't create an artifact record for "missing" — we create a sentinel row
            # so the UI can show it without constructing a fake artifact.
            freshness_rows.append(
                FreshnessItem(
                    artifact_id="",
                    external_id="",
                    title="No evidence linked",
                    kind="missing",
                    provider="none",
                    url=None,
                    current_status="missing",
                    freshness="missing",
                    freshness_reason="No evidence records are linked to this requirement.",
                    last_updated=_now(),
                    requirement_version_id=item.requirement_version_id,
                    requirement_code=version_to_code.get(item.requirement_version_id, "?"),
                    link_id="",
                )
            )

    total = len(freshness_rows)
    start = (page - 1) * page_size
    paged = freshness_rows[start: start + page_size]

    return FreshnessPageOut(
        items=paged,
        total=total,
        page=page,
        baseline_id=baseline_id,
    )


# ---------------------------------------------------------------------------
# Executive brief (read-only, frozen in time)
# ---------------------------------------------------------------------------

def executive_brief(
    project_id: str,
    body: ExecutiveBriefCreate,
    auth: Principal,
    db: Session,
) -> ExecutiveBriefOut:
    project, _ = project_access(db, auth, project_id)
    baseline = _require_latest_baseline(db, project_id, body.baseline_id)
    items = _baseline_items(db, project_id, body.baseline_id)
    version_ids = [item.requirement_version_id for item in items]
    total = len(version_ids)

    accepted = _accepted_links(db, project_id, version_ids)

    latest_run = db.scalar(
        select(DeliveryIntelligenceRun)
        .where(
            DeliveryIntelligenceRun.project_id == project_id,
            DeliveryIntelligenceRun.baseline_id == body.baseline_id,
        )
        .order_by(DeliveryIntelligenceRun.created_at.desc())
        .limit(1)
    )
    findings_by_version: dict[str, DeliveryFinding] = {}
    if latest_run:
        for finding in db.scalars(
            select(DeliveryFinding).where(
                DeliveryFinding.project_id == project_id,
                DeliveryFinding.run_id == latest_run.id,
            )
        ):
            findings_by_version[finding.requirement_version_id] = finding

    # Count by assessment
    supported = partially = not_supported = unverified = 0
    for v_id in version_ids:
        pairs = accepted.get(v_id, [])
        finding = findings_by_version.get(v_id)
        assessment, _ = _assess_requirement(pairs, finding)
        if assessment == "supported":
            supported += 1
        elif assessment in ("partially_supported", "stale_evidence", "needs_human_review"):
            partially += 1
        elif assessment == "not_supported":
            not_supported += 1
        else:  # contradictory or unverified fallback
            unverified += 1

    # Scope change summary
    confirmed_findings = db.scalar(
        select(func.count(Finding.id)).where(
            Finding.project_id == project_id,
            Finding.review_status == "confirmed",
        )
    ) or 0
    pending_findings = db.scalar(
        select(func.count(Finding.id)).where(
            Finding.project_id == project_id,
            Finding.review_status == "pending",
        )
    ) or 0

    scope_change_summary = (
        f"{confirmed_findings} scope-change finding(s) confirmed, "
        f"{pending_findings} pending review."
    )

    # Evidence gaps
    evidence_gaps = not_supported + sum(
        1 for v_id in version_ids if accepted.get(v_id) and any(
            link.artifact_revision is not None and link.artifact_revision != art.revision
            for link, art in accepted[v_id]
        )
    )
    stale_count = sum(
        1 for v_id in version_ids for link, art in accepted.get(v_id, [])
        if link.artifact_revision is not None and link.artifact_revision != art.revision
    )

    # Risks
    open_critical = db.scalar(
        select(func.count(ProjectRisk.id)).where(
            ProjectRisk.project_id == project_id,
            ProjectRisk.status == "open",
            ProjectRisk.severity == "critical",
        )
    ) or 0
    open_high = db.scalar(
        select(func.count(ProjectRisk.id)).where(
            ProjectRisk.project_id == project_id,
            ProjectRisk.status == "open",
            ProjectRisk.severity == "high",
        )
    ) or 0

    # Decisions required
    decisions: list[str] = []
    if not_supported > 0:
        decisions.append(
            f"Provide or locate evidence for {not_supported} requirement(s) with no linked records."
        )
    if stale_count > 0:
        decisions.append(
            f"Re-review {stale_count} evidence link(s) that changed since last acceptance."
        )
    if pending_findings > 0:
        decisions.append(
            f"Review {pending_findings} pending scope-change finding(s) in Change Reviews."
        )
    if open_critical + open_high > 0:
        decisions.append(
            f"Address {open_critical + open_high} open high/critical risk signal(s)."
        )
    if partially > 0 and not decisions:
        decisions.append(
            f"Add acceptance test records for {partially} requirement(s) with partial evidence."
        )

    # Recommended actions
    actions: list[str] = []
    if not latest_run:
        actions.append("Run a Delivery Intelligence analysis to generate requirement-level findings.")
    if not_supported > 0:
        actions.append("Link delivery tasks, test results, or pull requests to uncovered requirements.")
    if stale_count > 0:
        actions.append("Review stale evidence links and re-accept or update the records.")
    if confirmed_findings > 0:
        actions.append("Review confirmed scope-change findings and assess impact on delivery timeline.")

    # Radar
    radar = delivery_radar(project_id, body.baseline_id, auth, db)

    # Optionally save a frozen snapshot
    snapshot_id: str | None = None
    if body.save_snapshot:
        from app.models import AuditEvent as AE
        from app.operation_models import Operation, ReportSnapshot
        from app.models import new_id

        op = Operation(
            project_id=project_id,
            actor_id=auth.user.id,
            kind="promise_vs_reality_brief",
            status="succeeded",
            payload={"baseline_id": body.baseline_id},
            result={"generated_at": _now().isoformat()},
        )
        db.add(op)
        db.flush()
        snapshot = ReportSnapshot(
            project_id=project_id,
            operation_id=op.id,
            generation_provenance={
                "baseline_id": body.baseline_id,
                "baseline_number": baseline.number,
                "run_id": latest_run.id if latest_run else None,
                "generated_at": _now().isoformat(),
            },
            payload={
                "total": total,
                "supported": supported,
                "partially": partially,
                "not_supported": not_supported,
                "unverified": unverified,
                "decisions": decisions,
                "actions": actions,
            },
        )
        db.add(snapshot)
        db.flush()
        snapshot_id = snapshot.id
        db.commit()

    return ExecutiveBriefOut(
        project_id=project_id,
        project_name=project.name,
        baseline_id=body.baseline_id,
        baseline_number=baseline.number,
        generated_at=_now(),
        total_requirements=total,
        supported_count=supported,
        partially_supported_count=partially,
        not_supported_count=not_supported,
        unverified_count=unverified,
        scope_change_summary=scope_change_summary,
        confirmed_findings_count=confirmed_findings,
        pending_findings_count=pending_findings,
        evidence_gaps_count=evidence_gaps,
        stale_evidence_count=stale_count,
        open_critical_risks=open_critical,
        open_high_risks=open_high,
        decisions_required=decisions,
        recommended_actions=actions,
        radar=radar,
        snapshot_id=snapshot_id,
    )
