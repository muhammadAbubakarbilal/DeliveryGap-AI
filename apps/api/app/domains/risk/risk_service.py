"""Deterministic project risk detection with append-only review state."""

import hashlib
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.commands import lock_write
from app.domains.delivery.delivery_intelligence_models import DeliveryFinding
from app.domains.integrations.integration_access import current_artifact_clause
from app.requirement_models import Baseline, BaselineItem
from app.domains.risk.risk_models import ProjectRisk
from app.domains.risk.risk_schemas import RiskDecisionIn, RiskRefreshIn
from app.evidence_models import ArtifactLink, DeliveryArtifact
from app.models import now
from app.security import Principal, audit, project_access


def _fingerprint(kind: str, records: list[str]) -> str:
    return hashlib.sha256((kind + ":" + ",".join(sorted(records))).encode()).hexdigest()


def _risk(
    project_id: str,
    baseline_id: str | None,
    kind: str,
    severity: str,
    title: str,
    explanation: str,
    record_ids: list[str],
    suggested_action: str,
) -> ProjectRisk:
    return ProjectRisk(
        project_id=project_id,
        baseline_id=baseline_id,
        fingerprint=_fingerprint(kind, record_ids),
        kind=kind,
        severity=severity,
        title=title,
        explanation=explanation,
        record_ids=record_ids,
        suggested_action=suggested_action,
        provenance="deterministic",
    )


def refresh(
    project_id: str, body: RiskRefreshIn, auth: Principal, db: Session
) -> list[ProjectRisk]:
    lock_write(db, auth, project_id, lead=True)
    baseline = db.scalar(
        select(Baseline).where(Baseline.project_id == project_id, Baseline.id == body.baseline_id)
    )
    if baseline is None:
        raise HTTPException(404, "Baseline not found")
    requirement_ids = list(
        db.scalars(
            select(BaselineItem.requirement_version_id).where(
                BaselineItem.project_id == project_id, BaselineItem.baseline_id == body.baseline_id
            )
        )
    )
    links = list(
        db.execute(
            select(ArtifactLink, DeliveryArtifact)
            .join(DeliveryArtifact, DeliveryArtifact.id == ArtifactLink.artifact_id)
            .where(
                ArtifactLink.project_id == project_id,
                ArtifactLink.requirement_version_id.in_(requirement_ids),
                ArtifactLink.review_status == "accepted",
                ArtifactLink.artifact_revision == DeliveryArtifact.revision,
                current_artifact_clause(),
            )
        )
    )
    risks: list[ProjectRisk] = []
    for link, artifact in links:
        if artifact.kind == "test" and artifact.status.lower() in {
            "failed",
            "fail",
            "failure",
            "blocked",
        }:
            risks.append(
                _risk(
                    project_id,
                    body.baseline_id,
                    "failed_acceptance_test",
                    "high",
                    "Accepted delivery evidence contains a failed test",
                    f"Requirement {link.requirement_version_id} is linked to test "
                    f"{artifact.external_id} with status {artifact.status}.",
                    [link.requirement_version_id, artifact.id],
                    "Review the failed test, confirm the implementation state, and "
                    "record a remediation decision.",
                )
            )
    linked_requirements = {link.requirement_version_id for link, _ in links}
    for requirement_id in requirement_ids:
        if requirement_id not in linked_requirements:
            risks.append(
                _risk(
                    project_id,
                    body.baseline_id,
                    "unverified_requirement",
                    "medium",
                    "Approved requirement has no accepted delivery evidence",
                    f"Requirement {requirement_id} has no accepted task, test, pull request, "
                    "deployment, or manual evidence link in this baseline.",
                    [requirement_id],
                    "Add or review delivery evidence. This is an evidence gap, not proof "
                    "that implementation is missing.",
                )
            )
    for finding in db.scalars(
        select(DeliveryFinding).where(
            DeliveryFinding.project_id == project_id,
            DeliveryFinding.baseline_id == body.baseline_id,
            DeliveryFinding.review_status == "pending",
        )
    ):
        if finding.assessment in {"contradictory_evidence", "partial_evidence"}:
            risks.append(
                _risk(
                    project_id,
                    body.baseline_id,
                    "delivery_finding_requires_review",
                    "high" if finding.assessment == "contradictory_evidence" else "medium",
                    "Delivery Intelligence finding is awaiting review",
                    finding.explanation,
                    [finding.id, finding.requirement_version_id],
                    finding.next_action
                    or "Review the finding and request more evidence where needed.",
                )
            )
    # Scope-change risk: confirmed scope additions without a commercial assessment
    from app.analysis_models import Finding as ChangeFinding
    from app.planning_models import CommercialAssessment

    unassessed_additions = list(
        db.execute(
            select(ChangeFinding)
            .outerjoin(
                CommercialAssessment,
                CommercialAssessment.finding_id == ChangeFinding.id,
            )
            .where(
                ChangeFinding.project_id == project_id,
                ChangeFinding.classification == "POTENTIAL_SCOPE_ADDITION",
                ChangeFinding.review_status == "confirmed",
                CommercialAssessment.id.is_(None),
            )
            .limit(10)
        )
    )
    for (row,) in unassessed_additions:
        risks.append(
            _risk(
                project_id,
                body.baseline_id,
                "scope_addition_uncosted",
                "medium",
                "Confirmed scope addition has no commercial assessment",
                f"Finding {row.id} was confirmed as a potential scope addition but has no "
                "recorded hours estimate or approved change fee.",
                [row.id],
                "Record an estimated hours and fee in the commercial impact panel before "
                "billing the client.",
            )
        )
    # Stale evidence risk: accepted links whose artifact was revised after acceptance
    stale_links = list(
        db.execute(
            select(ArtifactLink, DeliveryArtifact)
            .join(DeliveryArtifact, DeliveryArtifact.id == ArtifactLink.artifact_id)
            .where(
                ArtifactLink.project_id == project_id,
                ArtifactLink.requirement_version_id.in_(requirement_ids),
                ArtifactLink.review_status == "accepted",
                ArtifactLink.artifact_revision != DeliveryArtifact.revision,
                current_artifact_clause(),
            )
            .limit(10)
        )
    )
    for stale_link, stale_artifact in stale_links:
        risks.append(
            _risk(
                project_id,
                body.baseline_id,
                "stale_evidence_link",
                "medium",
                "Accepted evidence link is stale",
                f"Artifact {stale_artifact.external_id} ({stale_artifact.title}) was revised "
                f"after it was accepted as evidence for requirement "
                f"{stale_link.requirement_version_id}. The link now points to an older revision.",
                [stale_link.requirement_version_id, stale_artifact.id],
                "Re-review the evidence link to confirm the current revision still supports "
                "the requirement. Accept or reject the updated artifact.",
            )
        )
    seen = {_fingerprint(row.kind, row.record_ids) for row in risks}
    existing = {
        row.fingerprint: row
        for row in db.scalars(select(ProjectRisk).where(ProjectRisk.project_id == project_id))
    }
    output: list[ProjectRisk] = []
    for row in risks:
        current = existing.get(row.fingerprint)
        if current:
            if current.status in {"resolved", "dismissed"}:
                continue
            current.title = row.title
            current.explanation = row.explanation
            current.record_ids = row.record_ids
            current.suggested_action = row.suggested_action
            current.ai_explanation = None
            current.ai_explanation_status = "not_requested"
            current.ai_generation_warning = None
            current.ai_operation_id = None
            current.updated_at = now()
            output.append(current)
        else:
            db.add(row)
            output.append(row)
    for current in existing.values():
        if current.baseline_id == body.baseline_id and current.fingerprint not in seen:
            if current.status == "open":
                current.status = "resolved"
                current.updated_at = now()
            output.append(current)
    db.flush()
    audit(db, auth.user, "risk.refreshed", body.baseline_id, project_id, count=len(risks))
    db.commit()
    return sorted(output, key=lambda row: (row.status != "open", row.severity, row.title))


def list_risks(
    project_id: str, auth: Principal, db: Session, baseline_id: str | None = None
) -> list[ProjectRisk]:
    project_access(db, auth, project_id)
    statement = select(ProjectRisk).where(ProjectRisk.project_id == project_id)
    if baseline_id:
        statement = statement.where(ProjectRisk.baseline_id == baseline_id)
    return list(db.scalars(statement.order_by(ProjectRisk.updated_at.desc(), ProjectRisk.id)))


def decide(
    project_id: str, risk_id: str, body: RiskDecisionIn, auth: Principal, db: Session
) -> ProjectRisk:
    lock_write(db, auth, project_id, lead=True)
    row = db.scalar(
        select(ProjectRisk)
        .where(ProjectRisk.project_id == project_id, ProjectRisk.id == risk_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Risk not found")
    if row.revision != body.expected_revision:
        raise HTTPException(409, "Risk changed; refresh before deciding")
    row.status = "open" if body.decision == "reopen" else body.decision
    row.revision += 1
    row.reviewed_by = auth.user.id
    row.reviewed_at = datetime.now(UTC)
    row.updated_at = now()
    audit(db, auth.user, "risk.decided", row.id, project_id, decision=row.status)
    db.commit()
    return row
