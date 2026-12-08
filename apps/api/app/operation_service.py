"""Authorized, idempotent retries for failed provider operations."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.commands import lock_write, remember, replay
from app.models import Project, now
from app.operation_models import Operation
from app.operation_schemas import OperationOut, RetryOperation
from app.security import Principal, audit


def reconcile_stopped_target(db: Session, operation: Operation) -> None:
    """Reconcile active mirrors under the caller's operation lock, without business decisions."""
    if operation.status not in {"failed", "cancelled"}:
        return
    warning = (
        "Generation cancelled; no further work will run for this request."
        if operation.status == "cancelled"
        else operation.error or "Operation failed before completing generation."
    )
    if operation.kind == "recovery_recommendation":
        from app.domains.recovery.recovery_models import RecoveryPlan

        plan = db.scalar(
            select(RecoveryPlan)
            .where(
                RecoveryPlan.project_id == operation.project_id,
                RecoveryPlan.generation_operation_id == operation.id,
                RecoveryPlan.generation_status.in_(["queued", "running"]),
            )
            .with_for_update()
        )
        if plan:
            plan.generation_status, plan.generation_warning = "failed", warning
    elif operation.kind == "requirement_quality":
        from app.domains.requirements.requirement_quality_models import RequirementQualityRun

        run = db.scalar(
            select(RequirementQualityRun)
            .where(
                RequirementQualityRun.project_id == operation.project_id,
                RequirementQualityRun.operation_id == operation.id,
                RequirementQualityRun.status.in_(["queued", "running"]),
            )
            .with_for_update()
        )
        if run:
            run.status, run.error, run.completed_at = "failed", warning, now()
    elif operation.kind == "workflow_explanation" and operation.project_id:
        from app.workflow_explanations import _set_target_state, _target

        kind = str(operation.payload.get("kind"))
        if kind not in {"scenario", "commercial", "risk", "impact"}:
            return
        target = _target(
            db, operation.project_id, kind, str(operation.payload.get("target_id")), lock=True
        )
        prefix = "ai_impact_" if kind == "impact" else "ai_"
        if (
            target is not None
            and getattr(target, prefix + "operation_id") == operation.id
            and getattr(target, prefix + "explanation_status") in {"queued", "running"}
        ):
            _set_target_state(target, kind, "failed", operation_id=operation.id, warning=warning)


def retry_operation(
    db: Session,
    auth: Principal,
    project_id: str,
    operation_id: str,
    body: RetryOperation,
    key: str,
) -> OperationOut:
    lock_write(db, auth, project_id)
    command = "operation.retry:" + operation_id
    previous = replay(db, auth, project_id, command, key, body)
    if previous is not None:
        return OperationOut.model_validate(previous)

    operation = db.scalar(
        select(Operation)
        .where(Operation.id == operation_id, Operation.project_id == project_id)
        .with_for_update()
    )
    if operation is None:
        raise HTTPException(404, "Operation not found")
    retryable_kinds = {
        "analysis",
        "extraction",
        "assistant",
        "requirement_quality",
        "evidence_discovery",
    }
    if operation.kind not in retryable_kinds:
        raise HTTPException(409, "This operation type does not support explicit retry")
    if operation.status != "failed":
        raise HTTPException(409, "Only failed operations can be retried")
    failure = (operation.result or {}).get("failure")
    if isinstance(failure, dict) and failure.get("category") in {
        "quota_exhausted",
        "configuration_failed",
    }:
        raise HTTPException(
            409,
            "Resolve the quota or configuration failure before submitting a new operation",
        )
    if operation.attempts >= 3:
        raise HTTPException(409, "Operation attempt limit reached; submit a new request")
    if not db.get_one(Project, project_id).external_ai_consent:
        raise HTTPException(409, "A project lead must enable external AI processing first")

    operation.actor_id = auth.user.id
    operation.status = "queued"
    operation.error = None
    operation.fence = None
    operation.lease_until = None
    operation.dispatched_at = None
    if operation.kind in {"analysis", "requirement_quality", "evidence_discovery"}:
        operation.result = None
    if operation.kind == "requirement_quality":
        from app.domains.requirements.requirement_quality_models import RequirementQualityRun

        run = db.scalar(
            select(RequirementQualityRun).where(
                RequirementQualityRun.project_id == project_id,
                RequirementQualityRun.operation_id == operation.id,
            )
        )
        if run is None:
            raise HTTPException(409, "Quality analysis record is unavailable")
        run.status, run.error, run.completed_at = "queued", None, None

    result = OperationOut.model_validate(operation)
    remember(db, auth, project_id, command, key, body, result)
    audit(db, auth.user, "operation.retry_queued", operation.id, project_id)
    db.commit()
    return result
