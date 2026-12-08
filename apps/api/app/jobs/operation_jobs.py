"""DB-only bounded jobs: a project transaction is the fence and queued rows are the outbox.

No network/provider calls run under these locks. A killed worker rolls back all output and
leaves the command queued; redelivery observes the terminal state and becomes a no-op.
"""

from datetime import timedelta

from fastapi import HTTPException
from redis import Redis
from rq import Queue
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.db.session import SessionLocal
from app.domains.delivery.import_service import apply_import
from app.models import Member, Project, User, now
from app.operation_models import Operation
from app.operation_service import reconcile_stopped_target
from app.domains.reporting.report_service import create_snapshot
from app.security import audit


def execute_with(factory: sessionmaker[Session], operation_id: str) -> None:
    with factory() as db:
        initial = db.get(Operation, operation_id)
        if initial is None:
            return
        if initial.project_id and initial.kind in {
            "integration_review",
            "analysis",
            "evaluation",
            "extraction",
            "assistant",
            "evidence_discovery",
            "recovery_recommendation",
            "workflow_explanation",
            "requirement_quality",
            "report",
        }:
            from app.domains.integrations.integration_access import verify_remote_access
            from app.domains.integrations.integration_providers import IntegrationFailure

            if initial.status != "queued":
                return
            precheck_attempts = initial.attempts

            def actor_guard() -> bool:
                with factory() as check:
                    row = check.get(Operation, operation_id)
                    if row is None or row.status != "queued":
                        return False
                    user = check.get(User, row.actor_id)
                    project = check.get(Project, row.project_id)
                    member = check.get(Member, (row.project_id, row.actor_id))
                    return bool(
                        user
                        and user.is_active
                        and project
                        and project.status == "active"
                        and (user.is_admin or member)
                    )

            try:
                verify_remote_access(factory, initial.project_id, actor_guard)
            except (IntegrationFailure, HTTPException):
                db.scalar(select(Project).where(Project.id == initial.project_id).with_for_update())
                current = db.scalar(
                    select(Operation)
                    .where(Operation.id == operation_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                if (
                    current is None
                    or current.status != "queued"
                    or current.attempts != precheck_attempts
                ):
                    return
                current.status = "failed"
                current.error = "External source access is unavailable; reconnect and synchronize"
                reconcile_stopped_target(db, current)
                db.commit()
                return
        if initial.kind == "integration_review":
            db.close()
            from app.domains.integrations.integration_review import run_review

            run_review(factory, operation_id)
            return
        if initial.kind == "integration_sync":
            db.close()
            from app.jobs.integration_jobs import run_sync

            run_sync(factory, operation_id)
            return
        if initial.kind == "management_assistant":
            db.close()
            from app.domains.management_assistant.management_assistant_service import (
                run_management_assistant,
            )

            run_management_assistant(factory, operation_id)
            return
        if initial.kind == "analysis":
            db.close()
            from app.grounded_analysis import run_analysis

            run_analysis(factory, operation_id)
            return
        if initial.kind == "extraction":
            db.close()
            from app.domains.sources.extraction import run_extraction

            run_extraction(factory, operation_id)
            return
        if initial.kind == "evaluation":
            db.close()
            from app.domains.evaluation.evaluation_service import run_evaluation

            run_evaluation(factory, operation_id)
            return
        if initial.kind == "assistant":
            db.close()
            from app.assistant_service import run_assistant

            run_assistant(factory, operation_id)
            return
        if initial.kind == "evidence_discovery":
            db.close()
            from app.domains.evidence.evidence_discovery import run_discovery

            run_discovery(factory, operation_id)
            return
        if initial.kind == "recovery_recommendation":
            db.close()
            from app.domains.recovery.recovery_service import run_recommendation

            run_recommendation(factory, operation_id)
            return
        if initial.kind == "workflow_explanation":
            db.close()
            from app.workflow_explanations import run_explanation

            run_explanation(factory, operation_id)
            return
        if initial.kind == "requirement_quality":
            db.close()
            from app.domains.requirements.requirement_quality_service import run_quality_analysis

            run_quality_analysis(factory, operation_id)
            return
        if initial.kind == "report":
            db.close()
            from app.domains.reporting.executive_report import run_report

            run_report(factory, operation_id)
            return
        project_id = initial.project_id
        if project_id is None:
            operation = db.scalar(
                select(Operation)
                .where(Operation.id == operation_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if operation is not None and operation.status == "queued":
                operation.status = "failed"
                operation.error = "Project-scoped operation has no project"
                user = db.get(User, operation.actor_id)
                if user:
                    audit(db, user, "operation.failed", operation.id)
                db.commit()
            return
        db.scalar(select(Project).where(Project.id == project_id).with_for_update())
        operation = db.scalar(
            select(Operation)
            .where(Operation.id == operation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if operation is None or operation.status != "queued":
            return
        operation.attempts += 1
        user = db.get(User, operation.actor_id)
        project = db.get_one(Project, project_id)
        member = db.get(Member, (project_id, operation.actor_id))
        if (
            not user
            or not user.is_active
            or project.status != "active"
            or (not user.is_admin and (not member or member.role == "reviewer"))
        ):
            operation.status, operation.error = "failed", "Actor no longer has contributor access"
            db.commit()
            return
        try:
            with db.begin_nested():
                result = (
                    apply_import(db, operation)
                    if operation.kind == "import"
                    else create_snapshot(db, operation)
                )
            operation.result, operation.status = result, "succeeded"
            audit(db, user, operation.kind + ".completed", operation.id, project_id)
        except HTTPException as exc:
            operation.status, operation.error = "failed", str(exc.detail)
        except Exception:
            # The nested transaction rolls back every output; never log CSV/provider contents.
            operation.status, operation.error = (
                "failed",
                "Processing failed; create a new preview or report",
            )
        if operation.status == "failed" and operation.kind == "import":
            audit(db, user, "operation.failed", operation.id, project_id, kind="import")
        db.commit()


def execute(operation_id: str) -> None:
    execute_with(SessionLocal, operation_id)


def dispatch_operations() -> None:
    from app.jobs.integration_jobs import enqueue_due_jira_syncs

    enqueue_due_jira_syncs(SessionLocal)
    connection = Redis.from_url(
        get_settings().redis_url, socket_connect_timeout=3, socket_timeout=3
    )
    queue = Queue("sources", connection=connection)
    with SessionLocal() as db:
        operations = list(
            db.scalars(
                select(Operation)
                .where(
                    or_(
                        and_(
                            Operation.status == "queued",
                            or_(
                                Operation.dispatched_at.is_(None),
                                Operation.dispatched_at <= now() - timedelta(seconds=180),
                            ),
                        ),
                        and_(
                            Operation.status == "running",
                            or_(Operation.lease_until.is_(None), Operation.lease_until <= now()),
                        ),
                    )
                )
                .order_by(Operation.created_at)
                .limit(25)
                .with_for_update(skip_locked=True)
            )
        )
        for operation in operations:
            from app.security import aware

            if operation.status == "running":
                if operation.lease_until and aware(operation.lease_until) > now():
                    continue
                operation.status = "queued" if operation.attempts < 3 else "failed"
                operation.fence, operation.lease_until, operation.dispatched_at = None, None, None
                operation.error = "Worker stopped before completing provider work"
                if operation.status == "failed":
                    reconcile_stopped_target(db, operation)
                    continue

            if operation.dispatched_at and aware(operation.dispatched_at) > now() - timedelta(
                seconds=180
            ):
                continue
            timeout = (
                2700
                if operation.kind == "evaluation"
                else 1500
                if operation.kind in {"analysis", "evidence_discovery", "integration_sync"}
                else 300
                if operation.kind == "management_assistant"
                else 180
                if operation.kind in {"recovery_recommendation", "workflow_explanation"}
                else 120
            )
            queue.enqueue(
                execute,
                operation.id,
                job_timeout=timeout,
                result_ttl=300,
                failure_ttl=3600,
            )
            operation.dispatched_at = now()
        db.commit()
