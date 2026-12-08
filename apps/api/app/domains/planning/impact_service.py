"""Advisory dependency inspection; no invented estimates or automatic decisions."""

from datetime import datetime
from decimal import Decimal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis_models import Finding
from app.commands import lock_write, remember, replay
from app.domains.integrations.integration_access import current_artifact_clause
from app.evidence_models import ArtifactLink, DeliveryArtifact
from app.planning_models import (
    CommercialAssessment,
    ImpactReview,
    Milestone,
    ProjectPlan,
    TaskPlan,
)
from app.domains.planning.planning_schemas import (
    CommercialAssessmentOut,
    CommercialImpactOut,
    CommercialInput,
    TaskOut,
)
from app.domains.planning.planning_service import task_output
from app.security import Principal, audit, project_access


class ImpactInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    notes: str = Field(min_length=1, max_length=4000)
    expected_revision: int = Field(ge=0)


class ImpactReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    revision: int
    notes: str
    actor_id: str
    created_at: datetime


class ImpactOut(BaseModel):
    finding_id: str
    requirement_version_id: str | None
    ai_explanation: str | None
    ai_explanation_status: str
    ai_generation_warning: str | None
    ai_operation_id: str | None
    tasks: list[TaskOut]
    milestones: list[str]
    advisory: str
    history: list[ImpactReviewOut]
    latest_revision: int


def calculate_commercial_exposure(
    plan: ProjectPlan | None,
    estimated_hours: Decimal | None,
    approved_fee: Decimal | None,
) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    cost = (
        estimated_hours * plan.internal_hourly_cost
        if estimated_hours is not None and plan and plan.internal_hourly_cost is not None
        else None
    )
    billable = (
        estimated_hours * plan.billing_hourly_rate
        if estimated_hours is not None and plan and plan.billing_hourly_rate is not None
        else None
    )
    margin = approved_fee - cost if approved_fee is not None and cost is not None else None
    return cost, billable, margin


def commercial(
    db: Session, auth: Principal, project_id: str, finding_id: str
) -> CommercialImpactOut:
    project_access(db, auth, project_id)
    finding = db.scalar(
        select(Finding).where(Finding.id == finding_id, Finding.project_id == project_id)
    )
    if finding is None:
        raise HTTPException(404, "Finding not found")
    plan = db.get(ProjectPlan, project_id)
    history = [
        CommercialAssessmentOut.model_validate(row)
        for row in db.scalars(
            select(CommercialAssessment)
            .where(
                CommercialAssessment.project_id == project_id,
                CommercialAssessment.finding_id == finding_id,
            )
            .order_by(CommercialAssessment.revision.desc())
            .limit(50)
        )
    ]
    latest = history[0] if history else None
    estimated_hours = latest.estimated_hours if latest else None
    approved_fee = latest.approved_change_fee if latest else None
    missing: list[str] = []
    if not plan or plan.internal_hourly_cost is None:
        missing.append("internal_hourly_cost")
    if not plan or plan.billing_hourly_rate is None:
        missing.append("billing_hourly_rate")
    if estimated_hours is None:
        missing.append("estimated_hours")
    cost, billable, margin = calculate_commercial_exposure(plan, estimated_hours, approved_fee)
    return CommercialImpactOut(
        finding_id=finding_id,
        budget_amount=plan.budget_amount if plan else None,
        internal_hourly_cost=plan.internal_hourly_cost if plan else None,
        billing_hourly_rate=plan.billing_hourly_rate if plan else None,
        estimated_hours=estimated_hours,
        approved_change_fee=approved_fee,
        cost_exposure=cost,
        billable_exposure=billable,
        margin_impact=margin,
        missing_inputs=missing,
        explanation=(
            "Deterministic calculation from recorded project assumptions and the latest reviewed "
            "assessment. Values are provisional and do not approve commercial changes."
        ),
        ai_explanation=latest.ai_explanation if latest else None,
        ai_explanation_status=latest.ai_explanation_status if latest else "not_requested",
        ai_generation_warning=latest.ai_generation_warning if latest else None,
        latest_revision=latest.revision if latest else 0,
        history=history,
    )


def record_commercial(
    db: Session,
    auth: Principal,
    project_id: str,
    finding_id: str,
    body: CommercialInput,
    key: str,
) -> CommercialImpactOut:
    lock_write(db, auth, project_id, lead=True)
    command = "commercial.assessment:" + finding_id
    previous = replay(db, auth, project_id, command, key, body)
    if previous:
        return CommercialImpactOut.model_validate(previous)
    current = commercial(db, auth, project_id, finding_id)
    if current.latest_revision != body.expected_revision:
        raise HTTPException(409, "Commercial assessment changed. Refresh before saving.")
    finding = db.scalar(
        select(Finding).where(Finding.id == finding_id, Finding.project_id == project_id)
    )
    if finding is None:
        raise HTTPException(404, "Finding not found")
    row = CommercialAssessment(
        project_id=project_id,
        finding_id=finding_id,
        estimated_hours=body.estimated_hours,
        approved_change_fee=body.approved_change_fee,
        assumptions=body.assumptions,
        revision=body.expected_revision + 1,
        actor_id=auth.user.id,
    )
    db.add(row)
    db.flush()
    output = commercial(db, auth, project_id, finding_id)
    remember(db, auth, project_id, command, key, body, output)
    audit(db, auth.user, "commercial.assessment_recorded", row.id, project_id)
    db.commit()
    return output


def inspect(db: Session, auth: Principal, project_id: str, finding_id: str) -> ImpactOut:
    project_access(db, auth, project_id)
    finding = db.scalar(
        select(Finding).where(Finding.id == finding_id, Finding.project_id == project_id)
    )
    if finding is None:
        raise HTTPException(404, "Finding not found")
    rows = (
        list(
            db.execute(
                select(DeliveryArtifact, TaskPlan)
                .join(ArtifactLink, ArtifactLink.artifact_id == DeliveryArtifact.id)
                .outerjoin(TaskPlan, TaskPlan.artifact_id == DeliveryArtifact.id)
                .where(
                    ArtifactLink.project_id == project_id,
                    ArtifactLink.requirement_version_id == finding.requirement_version_id,
                    ArtifactLink.review_status == "accepted",
                    DeliveryArtifact.project_id == project_id,
                    DeliveryArtifact.kind == "task",
                    ArtifactLink.artifact_revision == DeliveryArtifact.revision,
                    current_artifact_clause(),
                )
                .limit(100)
            )
        )
        if finding.requirement_version_id
        else []
    )
    milestones = list(
        db.scalars(
            select(Milestone.title).where(
                Milestone.project_id == project_id,
                Milestone.id.in_(
                    [plan.milestone_id for _, plan in rows if plan and plan.milestone_id]
                ),
            )
        )
    )
    history = [
        ImpactReviewOut.model_validate(row)
        for row in db.scalars(
            select(ImpactReview)
            .where(ImpactReview.project_id == project_id, ImpactReview.finding_id == finding_id)
            .order_by(ImpactReview.revision.desc())
            .limit(50)
        )
    ]
    return ImpactOut(
        finding_id=finding_id,
        requirement_version_id=finding.requirement_version_id,
        ai_explanation=finding.ai_impact_explanation,
        ai_explanation_status=finding.ai_impact_explanation_status,
        ai_generation_warning=finding.ai_impact_generation_warning,
        ai_operation_id=finding.ai_impact_operation_id,
        tasks=[task_output(artifact, plan) for artifact, plan in rows],
        milestones=milestones,
        advisory=(
            "Advisory link analysis, not an AI effort estimate. These tasks have accepted, "
            "current evidence links to the cited requirement. Review dependencies and milestones "
            "before changing the delivery plan. Effort, price and timeline impact are unknown "
            "without team estimates. No links does not prove no implementation or no impact."
        ),
        history=history,
        latest_revision=history[0].revision if history else 0,
    )


def record_review(
    db: Session, auth: Principal, project_id: str, finding_id: str, body: ImpactInput, key: str
) -> ImpactReviewOut:
    lock_write(db, auth, project_id, lead=True)
    command = "impact.review:" + finding_id
    previous = replay(db, auth, project_id, command, key, body)
    if previous:
        return ImpactReviewOut.model_validate(previous)
    current = inspect(db, auth, project_id, finding_id)
    if current.latest_revision != body.expected_revision:
        raise HTTPException(409, "Impact review changed. Refresh before saving.")
    row = ImpactReview(
        project_id=project_id,
        finding_id=finding_id,
        revision=body.expected_revision + 1,
        notes=body.notes,
        actor_id=auth.user.id,
    )
    db.add(row)
    db.flush()
    result = ImpactReviewOut.model_validate(row)
    remember(db, auth, project_id, command, key, body, result)
    audit(db, auth.user, "impact.reviewed", row.id, project_id)
    db.commit()
    return result
