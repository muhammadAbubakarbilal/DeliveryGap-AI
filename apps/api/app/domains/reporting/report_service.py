"""Freeze reviewed scope/evidence in one project-locked transaction; render only the snapshot."""

import csv
import io
import json
import re

from fastapi import HTTPException
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.analysis_models import AnalysisRun, Finding, FindingDecision
from app.domains.delivery.delivery_intelligence_models import (
    DeliveryFinding,
    DeliveryFindingDecision,
    DeliveryIntelligenceRun,
)
from app.domains.integrations.integration_access import current_artifact_clause
from app.domains.recovery.recovery_models import RecoveryExecution, RecoveryPlan
from app.requirement_models import (
    Baseline,
    BaselineItem,
    RequirementReviewEvent,
    RequirementVersion,
)
from app.domains.risk.risk_models import ProjectRisk
from app.evidence_models import ArtifactLink, ArtifactRevision, DeliveryArtifact
from app.models import Project, now
from app.operation_models import Operation, ReportSnapshot
from app.operation_schemas import OverviewOut, ReportCreate
from app.planning_models import (
    Client,
    CommercialAssessment,
    ImpactReview,
    Milestone,
    ProjectPlan,
    TaskPlan,
)
from app.domains.planning.planning_schemas import MilestoneOut, ProjectPlanOut
from app.domains.planning.planning_service import task_output
from app.scenario_models import ScenarioRun


def freeze(
    db: Session,
    project_id: str,
    baseline_id: str,
    filters: ReportCreate | None = None,
) -> dict[str, object]:
    baseline = db.scalar(
        select(Baseline).where(Baseline.id == baseline_id, Baseline.project_id == project_id)
    )
    if baseline is None:
        raise HTTPException(404, "Baseline not found")
    requirements: list[dict[str, object]] = []
    items = list(
        db.execute(
            select(BaselineItem, RequirementVersion)
            .join(RequirementVersion, RequirementVersion.id == BaselineItem.requirement_version_id)
            .where(BaselineItem.baseline_id == baseline_id)
            .order_by(BaselineItem.requirement_code)
        )
    )
    if len(items) > 1000:
        raise HTTPException(413, "Baseline exceeds the report limit of 1000 requirements")
    links_by_requirement: dict[str, list[dict[str, object]]] = {}
    link_rows = list(
        db.execute(
            select(ArtifactLink, DeliveryArtifact, ArtifactRevision)
            .join(DeliveryArtifact, DeliveryArtifact.id == ArtifactLink.artifact_id)
            .outerjoin(
                ArtifactRevision,
                and_(
                    ArtifactRevision.artifact_id == ArtifactLink.artifact_id,
                    ArtifactRevision.revision == ArtifactLink.artifact_revision,
                ),
            )
            .where(
                ArtifactLink.project_id == project_id,
                ArtifactLink.requirement_version_id.in_([v.id for _, v in items]),
                current_artifact_clause(),
            )
            .limit(10001)
        )
    )
    if len(link_rows) > 10000:
        raise HTTPException(413, "Report exceeds 10000 evidence links")
    for link, artifact, inspected in link_rows:
        links_by_requirement.setdefault(link.requirement_version_id, []).append(
            {
                "id": link.id,
                "review_status": link.review_status,
                "reviewed_by": link.reviewed_by,
                "revision": link.revision,
                "artifact_revision": link.artifact_revision,
                "current_artifact_revision": artifact.revision,
                "stale": link.artifact_revision != artifact.revision,
                "artifact": inspected.snapshot if inspected else None,
            }
        )
    for item, version in items:
        requirements.append(
            {
                "code": item.requirement_code,
                "version_id": version.id,
                "title": version.title,
                "content": version.content,
                "source_version_id": version.source_version_id,
                "source_span_id": version.source_span_id,
                "source_quote": version.source_quote,
                "links": links_by_requirement.get(version.id, []),
            }
        )
    requirement_decisions = [
        {
            "id": event.id,
            "record_type": "requirement_review",
            "requirement_version_id": event.requirement_version_id,
            "decision": event.action,
            "expected_version": event.expected_version,
            "actor_id": event.actor_id,
            "created_at": event.created_at.isoformat(),
        }
        for event in db.scalars(
            select(RequirementReviewEvent)
            .join(
                BaselineItem,
                BaselineItem.requirement_version_id
                == RequirementReviewEvent.requirement_version_id,
            )
            .where(
                BaselineItem.project_id == project_id,
                BaselineItem.baseline_id == baseline_id,
                RequirementReviewEvent.project_id == project_id,
            )
            .order_by(RequirementReviewEvent.created_at, RequirementReviewEvent.id)
            .limit(10001)
        )
    ]
    if len(requirement_decisions) > 10000:
        raise HTTPException(413, "Report exceeds 10000 requirement review decisions")
    finding_query = (
        select(Finding, AnalysisRun)
        .join(AnalysisRun, Finding.run_id == AnalysisRun.id)
        .where(Finding.project_id == project_id, AnalysisRun.baseline_id == baseline_id)
    )
    if filters is not None and filters.run_ids is not None:
        finding_query = finding_query.where(AnalysisRun.id.in_(filters.run_ids))
    if filters is not None and filters.classifications:
        finding_query = finding_query.where(Finding.classification.in_(filters.classifications))
    if filters is not None and filters.review_statuses:
        finding_query = finding_query.where(Finding.review_status.in_(filters.review_statuses))
    findings = [
        {
            "id": finding.id,
            "run_id": run.id,
            "provider": run.provider,
            "classification": finding.classification,
            "summary": finding.summary,
            "requirement_version_id": finding.requirement_version_id,
            "evidence_quote": finding.evidence_quote,
            "input_quote": finding.input_quote,
            "request_index": finding.request_index,
            "input_span_start": finding.input_span_start,
            "input_span_end": finding.input_span_end,
            "review_status": finding.review_status,
            "revision": finding.revision,
        }
        for finding, run in db.execute(finding_query.order_by(Finding.id).limit(10001))
    ]
    if len(findings) > 10000:
        raise HTTPException(413, "Report exceeds 10000 findings")
    finding_ids = [
        finding.id
        for finding in db.scalars(
            select(Finding)
            .join(AnalysisRun, Finding.run_id == AnalysisRun.id)
            .where(Finding.project_id == project_id, AnalysisRun.baseline_id == baseline_id)
        )
    ]
    finding_decisions = (
        [
            {
                "id": event.id,
                "record_type": "change_finding_review",
                "finding_id": event.finding_id,
                "decision": event.decision,
                "expected_status": event.expected_status,
                "actor_id": event.actor_id,
                "created_at": event.created_at.isoformat(),
            }
            for event in db.scalars(
                select(FindingDecision)
                .where(
                    FindingDecision.project_id == project_id,
                    FindingDecision.finding_id.in_(finding_ids),
                )
                .order_by(FindingDecision.created_at, FindingDecision.id)
                .limit(10001)
            )
        ]
        if finding_ids
        else []
    )
    if len(finding_decisions) > 10000:
        raise HTTPException(413, "Report exceeds 10000 change-finding decisions")
    delivery_findings = [
        {
            "id": row.id,
            "run_id": row.run_id,
            "baseline_id": row.baseline_id,
            "requirement_version_id": row.requirement_version_id,
            "assessment": row.assessment,
            "explanation": row.explanation,
            "supporting_evidence_ids": row.supporting_evidence_ids,
            "contradictory_evidence_ids": row.contradictory_evidence_ids,
            "missing_evidence": row.missing_evidence,
            "next_action": row.next_action,
            "review_status": row.review_status,
            "reviewed_by": row.reviewed_by,
            "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
            "provider": (lambda r: r.provider if r else None)(
                db.get(DeliveryIntelligenceRun, row.run_id)
            ),
        }
        for row in db.scalars(
            select(DeliveryFinding)
            .where(
                DeliveryFinding.project_id == project_id,
                DeliveryFinding.baseline_id == baseline_id,
            )
            .order_by(DeliveryFinding.id)
            .limit(1001)
        )
    ]
    if len(delivery_findings) > 1000:
        raise HTTPException(413, "Report exceeds 1000 delivery findings")
    delivery_finding_ids = [str(row["id"]) for row in delivery_findings]
    delivery_decisions = (
        [
            {
                "id": event.id,
                "record_type": "delivery_finding_review",
                "finding_id": event.finding_id,
                "decision": event.decision,
                "notes": event.notes,
                "expected_revision": event.expected_revision,
                "actor_id": event.actor_id,
                "created_at": event.created_at.isoformat(),
            }
            for event in db.scalars(
                select(DeliveryFindingDecision)
                .where(
                    DeliveryFindingDecision.project_id == project_id,
                    DeliveryFindingDecision.finding_id.in_(delivery_finding_ids),
                )
                .order_by(DeliveryFindingDecision.created_at, DeliveryFindingDecision.id)
                .limit(1001)
            )
        ]
        if delivery_finding_ids
        else []
    )
    if len(delivery_decisions) > 1000:
        raise HTTPException(413, "Report exceeds 1000 delivery-finding decisions")
    risks = [
        {
            "id": risk.id,
            "kind": risk.kind,
            "severity": risk.severity,
            "title": risk.title,
            "explanation": risk.explanation,
            "record_ids": risk.record_ids,
            "suggested_action": risk.suggested_action,
            "provenance": risk.provenance,
            "status": risk.status,
            "revision": risk.revision,
            "reviewed_by": risk.reviewed_by,
            "reviewed_at": risk.reviewed_at.isoformat() if risk.reviewed_at else None,
            "detected_at": risk.detected_at.isoformat(),
        }
        for risk in db.scalars(
            select(ProjectRisk)
            .where(
                ProjectRisk.project_id == project_id,
                (ProjectRisk.baseline_id == baseline_id) | (ProjectRisk.baseline_id.is_(None)),
            )
            .order_by(ProjectRisk.detected_at.desc(), ProjectRisk.id)
            .limit(1001)
        )
    ]
    if len(risks) > 1000:
        raise HTTPException(413, "Report exceeds 1000 project risks")
    commercial_assessments = [
        {
            "id": row.id,
            "finding_id": row.finding_id,
            "estimated_hours": str(row.estimated_hours)
            if row.estimated_hours is not None
            else None,
            "approved_change_fee": (
                str(row.approved_change_fee) if row.approved_change_fee is not None else None
            ),
            "assumptions": row.assumptions,
            "revision": row.revision,
            "actor_id": row.actor_id,
            "created_at": row.created_at.isoformat(),
        }
        for row in db.scalars(
            select(CommercialAssessment)
            .join(Finding, Finding.id == CommercialAssessment.finding_id)
            .join(AnalysisRun, AnalysisRun.id == Finding.run_id)
            .where(
                CommercialAssessment.project_id == project_id,
                AnalysisRun.project_id == project_id,
                AnalysisRun.baseline_id == baseline_id,
            )
            .order_by(CommercialAssessment.created_at, CommercialAssessment.id)
            .limit(1001)
        )
    ]
    if len(commercial_assessments) > 1000:
        raise HTTPException(413, "Report exceeds 1000 commercial assessments")
    scenarios = [
        {
            "id": scenario.id,
            "scenario_type": scenario.scenario_type,
            "inputs": scenario.inputs,
            "result": scenario.result,
            "provenance": scenario.provenance,
            "explanation": scenario.explanation,
            "ai_explanation": scenario.ai_explanation,
            "ai_explanation_status": scenario.ai_explanation_status,
            "ai_generation_warning": scenario.ai_generation_warning,
            "created_at": scenario.created_at.isoformat(),
        }
        for scenario in db.scalars(
            select(ScenarioRun)
            .where(ScenarioRun.project_id == project_id)
            .order_by(ScenarioRun.created_at.desc(), ScenarioRun.id)
            .limit(101)
        )
    ]
    if len(scenarios) > 100:
        raise HTTPException(413, "Report exceeds 100 scenario results")
    recovery_plans = [
        {
            "id": plan.id,
            "risk_id": plan.risk_id,
            "title": plan.title,
            "rationale": plan.rationale,
            "actions": plan.actions,
            "recommendations": plan.recommendations,
            "generation_status": plan.generation_status,
            "generation_warning": plan.generation_warning,
            "provenance": plan.provenance,
            "status": plan.status,
            "created_by": plan.created_by,
            "approved_by": plan.approved_by,
            "approved_at": plan.approved_at.isoformat() if plan.approved_at else None,
            "executed_at": plan.executed_at.isoformat() if plan.executed_at else None,
            "created_at": plan.created_at.isoformat(),
        }
        for plan in db.scalars(
            select(RecoveryPlan)
            .where(RecoveryPlan.project_id == project_id)
            .order_by(RecoveryPlan.created_at.desc(), RecoveryPlan.id)
            .limit(101)
        )
    ]
    if len(recovery_plans) > 100:
        raise HTTPException(413, "Report exceeds 100 recovery plans")
    recovery_executions = [
        {
            "id": execution.id,
            "plan_id": execution.plan_id,
            "action_index": execution.action_index,
            "action_type": execution.action_type,
            "status": execution.status,
            "result": execution.result,
            "actor_id": execution.actor_id,
            "created_at": execution.created_at.isoformat(),
        }
        for execution in db.scalars(
            select(RecoveryExecution)
            .where(RecoveryExecution.project_id == project_id)
            .order_by(RecoveryExecution.created_at, RecoveryExecution.id)
            .limit(1001)
        )
    ]
    if len(recovery_executions) > 1000:
        raise HTTPException(413, "Report exceeds 1000 recovery executions")
    impact_reviews = (
        [
            {
                "id": review.id,
                "record_type": "impact_review",
                "finding_id": review.finding_id,
                "decision": "reviewed",
                "revision": review.revision,
                "notes": review.notes,
                "actor_id": review.actor_id,
                "created_at": review.created_at.isoformat(),
            }
            for review in db.scalars(
                select(ImpactReview)
                .where(
                    ImpactReview.project_id == project_id,
                    ImpactReview.finding_id.in_(finding_ids),
                )
                .order_by(ImpactReview.created_at, ImpactReview.id)
                .limit(1001)
            )
        ]
        if finding_ids
        else []
    )
    if len(impact_reviews) > 1000:
        raise HTTPException(413, "Report exceeds 1000 impact reviews")
    task_rows = list(
        db.execute(
            select(DeliveryArtifact, TaskPlan)
            .outerjoin(TaskPlan, TaskPlan.artifact_id == DeliveryArtifact.id)
            .where(
                DeliveryArtifact.project_id == project_id,
                DeliveryArtifact.kind == "task",
                current_artifact_clause(),
            )
            .order_by(DeliveryArtifact.id)
            .limit(1001)
        )
    )
    if len(task_rows) > 1000:
        raise HTTPException(413, "Report exceeds 1000 tasks")
    plan = db.get(ProjectPlan, project_id)
    client = db.get(Client, plan.client_id) if plan and plan.client_id else None
    return {
        "schema_version": 1,
        "project_id": project_id,
        "project_name": db.get_one(Project, project_id).name,
        "baseline_id": baseline_id,
        "baseline_number": baseline.number,
        "generated_at": now().isoformat(),
        "filters": (
            {
                "run_ids": filters.run_ids,
                "classifications": filters.classifications,
                "review_statuses": filters.review_statuses,
            }
            if filters is not None
            else {"run_ids": None, "classifications": [], "review_statuses": []}
        ),
        "requirements": requirements,
        "findings": findings,
        "delivery_findings": delivery_findings,
        "risks": risks,
        "commercial_assessments": commercial_assessments,
        "scenarios": scenarios,
        "recovery_plans": recovery_plans,
        "recovery_executions": recovery_executions,
        "human_review_decisions": (
            requirement_decisions + finding_decisions + delivery_decisions + impact_reviews
        ),
        "project_plan": ProjectPlanOut.model_validate(plan).model_dump(mode="json")
        if plan
        else None,
        "client_name": client.name if client else None,
        "tasks": [
            task_output(artifact, task_plan).model_dump(mode="json")
            for artifact, task_plan in task_rows
        ],
        "milestones": [
            MilestoneOut.model_validate(row).model_dump(mode="json")
            for row in db.scalars(
                select(Milestone)
                .where(Milestone.project_id == project_id)
                .order_by(Milestone.id)
                .limit(200)
            )
        ],
        "limitations": "Findings are proposals. "
        "Missing evidence is not proof of missing implementation. "
        "Repeated analysis runs are listed separately, not counted as distinct approved changes.",
    }


def overview(payload: dict[str, object]) -> OverviewOut:
    # Snapshot structure is internally generated; the public API never accepts it as input.
    rows = payload["requirements"]
    assert isinstance(rows, list)
    covered = sum(
        any(link["review_status"] == "accepted" and not link["stale"] for link in r["links"])
        for r in rows
    )
    findings = payload["findings"]
    assert isinstance(findings, list)
    return OverviewOut(
        baseline_id=str(payload["baseline_id"]),
        requirements=len(rows),
        accepted_current_evidence=covered,
        missing_current_evidence=len(rows) - covered,
        stale_links=sum(link["stale"] for r in rows for link in r["links"]),
        pending_findings=sum(f["review_status"] == "pending" for f in findings),
    )


def overview_for_project(db: Session, project_id: str, baseline_id: str) -> OverviewOut:
    baseline_exists = exists(
        select(Baseline.id).where(
            Baseline.id == baseline_id, Baseline.project_id == project_id
        )
    )

    baseline_versions = select(BaselineItem.requirement_version_id).where(
        BaselineItem.project_id == project_id,
        BaselineItem.baseline_id == baseline_id,
    )
    link_scope = (
        ArtifactLink.project_id == project_id,
        ArtifactLink.requirement_version_id.in_(baseline_versions),
        current_artifact_clause(),
    )
    requirements_count = (
        select(func.count())
        .select_from(BaselineItem)
        .where(
            BaselineItem.project_id == project_id,
            BaselineItem.baseline_id == baseline_id,
        )
        .scalar_subquery()
    )
    covered_count = (
        select(func.count(func.distinct(ArtifactLink.requirement_version_id)))
        .select_from(ArtifactLink)
        .join(
            DeliveryArtifact,
            and_(
                DeliveryArtifact.id == ArtifactLink.artifact_id,
                DeliveryArtifact.project_id == ArtifactLink.project_id,
            ),
        )
        .where(
            *link_scope,
            ArtifactLink.review_status == "accepted",
            ArtifactLink.artifact_revision == DeliveryArtifact.revision,
        )
        .scalar_subquery()
    )
    stale_count = (
        select(func.count())
        .select_from(ArtifactLink)
        .join(
            DeliveryArtifact,
            and_(
                DeliveryArtifact.id == ArtifactLink.artifact_id,
                DeliveryArtifact.project_id == ArtifactLink.project_id,
            ),
        )
        .where(
            *link_scope,
            or_(
                ArtifactLink.artifact_revision.is_(None),
                ArtifactLink.artifact_revision != DeliveryArtifact.revision,
            ),
        )
        .scalar_subquery()
    )
    pending_count = (
        select(func.count())
        .select_from(Finding)
        .join(AnalysisRun, Finding.run_id == AnalysisRun.id)
        .where(
            Finding.project_id == project_id,
            AnalysisRun.baseline_id == baseline_id,
            Finding.review_status == "pending",
        )
        .scalar_subquery()
    )
    valid_baseline, requirements, covered, stale, pending = db.execute(
        select(
            baseline_exists,
            requirements_count,
            covered_count,
            stale_count,
            pending_count,
        )
    ).one()
    if not valid_baseline:
        raise HTTPException(404, "Baseline not found")
    return OverviewOut(
        baseline_id=baseline_id,
        requirements=requirements,
        accepted_current_evidence=covered,
        missing_current_evidence=requirements - covered,
        stale_links=stale,
        pending_findings=pending,
    )


def create_snapshot(db: Session, operation: Operation) -> dict[str, object]:
    if operation.project_id is None:
        raise ValueError("Project-scoped report operation has no project")
    filters = ReportCreate.model_validate(operation.payload)
    snapshot = ReportSnapshot(
        project_id=operation.project_id,
        operation_id=operation.id,
        payload=freeze(db, operation.project_id, filters.baseline_id, filters),
    )
    db.add(snapshot)
    db.flush()
    return {"report_id": snapshot.id, "overview": overview(snapshot.payload).model_dump()}


def safe_cell(value: object) -> str:
    text = "" if value is None else str(value)
    return (
        "'" + text
        if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n"))
        else text
    )


def markdown(value: object) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+.!|<>~-])", r"\\\1", str(value or ""))


def render(payload: dict[str, object], format: str) -> str:
    rows, findings = payload["requirements"], payload["findings"]
    assert isinstance(rows, list) and isinstance(findings, list)
    tasks, milestones = payload.get("tasks", []), payload.get("milestones", [])
    assert isinstance(tasks, list) and isinstance(milestones, list)
    executive = payload.get("executive_summary", {})
    executive = executive if isinstance(executive, dict) else {}
    factual_status = executive.get("factual_project_status", [])
    recommendations = executive.get("ai_recommendations", [])
    factual_status = factual_status if isinstance(factual_status, list) else []
    recommendations = recommendations if isinstance(recommendations, list) else []
    if format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(
            ["record_type", "baseline_id", "generated_at", "id", "text", "state", "evidence"]
        )
        for row in rows:
            writer.writerow(
                [
                    safe_cell(v)
                    for v in [
                        "requirement",
                        payload["baseline_id"],
                        payload["generated_at"],
                        row["code"],
                        row["content"],
                        "approved",
                        json.dumps(row, ensure_ascii=False),
                    ]
                ]
            )
        for finding in findings:
            writer.writerow(
                [
                    safe_cell(v)
                    for v in [
                        "finding",
                        payload["baseline_id"],
                        payload["generated_at"],
                        finding["id"],
                        finding["summary"],
                        finding["review_status"],
                        json.dumps(finding, ensure_ascii=False),
                    ]
                ]
            )
        for row in tasks:
            writer.writerow(
                [
                    safe_cell(v)
                    for v in [
                        "task",
                        payload["baseline_id"],
                        payload["generated_at"],
                        row["id"],
                        row["title"],
                        row["status"],
                        json.dumps(row, ensure_ascii=False),
                    ]
                ]
            )
        for record_type, collection, text_key, status_key in (
            (
                "delivery_finding",
                payload.get("delivery_findings", []),
                "explanation",
                "review_status",
            ),
            ("risk", payload.get("risks", []), "title", "status"),
            (
                "commercial_assessment",
                payload.get("commercial_assessments", []),
                "assumptions",
                "revision",
            ),
            ("scenario", payload.get("scenarios", []), "explanation", "provenance"),
            ("recovery_plan", payload.get("recovery_plans", []), "rationale", "status"),
            (
                "review_decision",
                payload.get("human_review_decisions", []),
                "decision",
                "record_type",
            ),
        ):
            if not isinstance(collection, list):
                continue
            for record in collection:
                if isinstance(record, dict):
                    writer.writerow(
                        [
                            safe_cell(v)
                            for v in [
                                record_type,
                                payload["baseline_id"],
                                payload["generated_at"],
                                record.get("id"),
                                record.get(text_key),
                                record.get(status_key),
                                json.dumps(record, ensure_ascii=False),
                            ]
                        ]
                    )
        for record_type, collection in (
            ("executive_status", factual_status),
            ("ai_recommendation", recommendations),
        ):
            for index, statement in enumerate(collection):
                if isinstance(statement, dict):
                    writer.writerow(
                        [
                            safe_cell(v)
                            for v in [
                                record_type,
                                payload["baseline_id"],
                                payload["generated_at"],
                                index + 1,
                                statement.get("text"),
                                executive.get("generation_mode"),
                                json.dumps(statement.get("citations", []), ensure_ascii=False),
                            ]
                        ]
                    )
        return output.getvalue()
    lines = [
        "# DeliveryGap review report",
        "",
        markdown(payload["project_name"]),
        f"Baseline: {payload['baseline_id']}",
        f"Generated: {payload['generated_at']}",
        "",
        "Filters: " + json.dumps(payload.get("filters", {}), ensure_ascii=False),
        "",
        str(payload["limitations"]),
    ]
    generation_mode = str(executive.get("generation_mode", "not_generated"))
    lines += [
        "",
        "## Executive summary",
        "Generation: " + markdown(generation_mode.replace("_", " ")),
    ]
    if executive.get("warning"):
        lines += ["", markdown(executive["warning"])]
    lines += ["", "### Factual project status"]
    for statement in factual_status:
        if not isinstance(statement, dict):
            continue
        lines += ["- " + markdown(statement.get("text", ""))]
        citations = statement.get("citations", [])
        if isinstance(citations, list):
            lines += [
                "  Reference: "
                + markdown(citation.get("record_id", ""))
                + " — "
                + markdown(citation.get("quote", ""))
                for citation in citations
                if isinstance(citation, dict)
            ]
    lines += ["", "### AI recommendations"]
    for statement in recommendations:
        if not isinstance(statement, dict):
            continue
        lines += ["- " + markdown(statement.get("text", ""))]
        citations = statement.get("citations", [])
        if isinstance(citations, list):
            lines += [
                "  Reference: "
                + markdown(citation.get("record_id", ""))
                + " — "
                + markdown(citation.get("quote", ""))
                for citation in citations
                if isinstance(citation, dict)
            ]
    lines += ["", "## Approved scope"]
    for row in rows:
        lines += [
            f"### {markdown(row['code'])}: {markdown(row['title'])}",
            markdown(row["content"]),
            "Source excerpt: " + markdown(row["source_quote"]),
        ]
        if row["source_version_id"] and row["source_span_id"]:
            lines += [f"Source version: {row['source_version_id']}; span: {row['source_span_id']}"]
        for link in row["links"]:
            artifact = link["artifact"] or {}
            lines += [
                f"- {markdown(artifact.get('title', 'Unknown inspected revision'))}: "
                f"{link['review_status']}; artifact revision {link['artifact_revision']}; "
                f"stale: {link['stale']}"
            ]
    lines += ["", "## Finding proposals and decisions"]
    for finding in findings:
        lines += [
            f"- {finding['classification']} / {finding['review_status']}: "
            f"{markdown(finding['summary'])}",
            f"  Run: {finding['run_id']}; provider: {markdown(finding['provider'])}",
            "  Request excerpt: " + markdown(finding["input_quote"]),
            (
                f"  Request span: [{finding['input_span_start']},"
                f"{finding['input_span_end']}) Unicode code points"
                if finding["input_span_start"] is not None and finding["input_span_end"] is not None
                else "  Request span: unavailable"
            ),
            "  Citation: " + markdown(finding["evidence_quote"]),
        ]
    delivery_findings = payload.get("delivery_findings", [])
    if isinstance(delivery_findings, list):
        lines += ["", "## Delivery findings"]
        for row in delivery_findings:
            if isinstance(row, dict):
                lines += [
                    f"- {markdown(row.get('assessment'))} / {markdown(row.get('review_status'))}: "
                    f"{markdown(row.get('explanation'))}",
                    "  Next action: " + markdown(row.get("next_action") or "Not supplied"),
                ]
    risks = payload.get("risks", [])
    if isinstance(risks, list):
        lines += ["", "## Project risks"]
        for row in risks:
            if isinstance(row, dict):
                lines += [
                    f"- {markdown(row.get('severity'))} / {markdown(row.get('status'))}: "
                    f"{markdown(row.get('title'))} — {markdown(row.get('explanation'))}",
                    "  Suggested action: " + markdown(row.get("suggested_action")),
                ]
    assessments = payload.get("commercial_assessments", [])
    if isinstance(assessments, list):
        lines += ["", "## Commercial assessments"]
        for row in assessments:
            if isinstance(row, dict):
                lines += [
                    f"- Finding {markdown(row.get('finding_id'))}: "
                    f"{markdown(row.get('estimated_hours'))} hours; "
                    f"recorded change fee {markdown(row.get('approved_change_fee'))}; "
                    f"assumptions: {markdown(row.get('assumptions'))}"
                ]
    scenarios = payload.get("scenarios", [])
    if isinstance(scenarios, list):
        lines += ["", "## Scenario results"]
        for row in scenarios:
            if isinstance(row, dict):
                lines += [
                    f"- {markdown(row.get('scenario_type'))} ({markdown(row.get('provenance'))}): "
                    f"{markdown(json.dumps(row.get('result'), ensure_ascii=False))}"
                ]
    recovery_plans = payload.get("recovery_plans", [])
    if isinstance(recovery_plans, list):
        lines += ["", "## Recovery plans"]
        for row in recovery_plans:
            if isinstance(row, dict):
                lines += [
                    f"- {markdown(row.get('title'))} ({markdown(row.get('status'))}; "
                    f"{markdown(row.get('provenance'))}): {markdown(row.get('rationale'))}",
                    "  Approval: " + markdown(row.get("approved_at") or "Not recorded"),
                    "  Actions: " + markdown(json.dumps(row.get("actions"), ensure_ascii=False)),
                ]
    decisions = payload.get("human_review_decisions", [])
    if isinstance(decisions, list):
        lines += ["", "## Human review decisions"]
        for row in decisions:
            if isinstance(row, dict):
                lines += [
                    f"- {markdown(row.get('record_type'))}: "
                    f"{markdown(row.get('decision'))} by {markdown(row.get('actor_id'))}; "
                    f"record {markdown(row.get('finding_id') or row.get('requirement_version_id'))}"
                ]
    lines += [
        "",
        "## Delivery plan",
        "Client: " + markdown(payload.get("client_name") or "Not assigned"),
    ]
    for task in tasks:
        lines += [
            f"- {markdown(task['title'])}: {markdown(task['status'])}; "
            f"priority {markdown(task['priority'])}; "
            f"due {markdown(task['due_date'] or 'Not set')}",
            "  Acceptance criteria: " + markdown(task["acceptance_criteria"]),
        ]
    for milestone in milestones:
        lines += [
            f"- Milestone {markdown(milestone['title'])}: {markdown(milestone['status'])}; "
            f"due {markdown(milestone['due_date'] or 'Not set')}"
        ]
    return "\n\n".join(lines) + "\n"
