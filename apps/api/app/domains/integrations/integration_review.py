"""Compose existing analysis and evidence-discovery jobs; never create a second RAG pipeline."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import grounded_analysis
from app.domains.evidence import evidence_discovery
from app.commands import lock_write, remember, replay
from app.domains.integrations.integration_access import require_retrieval, retrieval_available
from app.domains.integrations.integration_models import IntegrationConnection, IntegrationRecord
from app.domains.integrations.integration_schemas import EvidenceReviewInput
from app.requirement_models import Baseline, BaselineItem
from app.evidence_models import DeliveryArtifact
from app.models import Project, User
from app.operation_models import Operation
from app.operation_schemas import OperationOut
from app.security import Principal, audit


def enqueue(
    db: Session, auth: Principal, project_id: str, body: EvidenceReviewInput, key: str
) -> OperationOut:
    lock_write(db, auth, project_id, lead=True)
    require_retrieval(db, project_id)
    if not db.get_one(Project, project_id).external_ai_consent:
        raise HTTPException(409, "Enable external AI processing in project settings first")
    baseline = db.scalar(
        select(Baseline).where(Baseline.id == body.baseline_id, Baseline.project_id == project_id)
    )
    if baseline is None:
        raise HTTPException(409, "Review and publish an approved requirement baseline first")
    previous = replay(db, auth, project_id, "integration.review", key, body)
    if previous:
        return OperationOut.model_validate(previous)
    records = list(
        db.scalars(
            select(IntegrationRecord)
            .join(IntegrationConnection)
            .where(
                IntegrationRecord.project_id == project_id,
                IntegrationConnection.provider == "jira",
                IntegrationConnection.status == "connected",
                IntegrationRecord.binding_generation == IntegrationConnection.binding_generation,
                IntegrationRecord.status == "synced",
                IntegrationRecord.artifact_id.is_not(None),
            )
            .order_by(IntegrationRecord.id)
            .limit(26)
        )
    )
    requirements = list(
        db.scalars(
            select(BaselineItem.requirement_version_id)
            .where(BaselineItem.project_id == project_id, BaselineItem.baseline_id == baseline.id)
            .order_by(BaselineItem.requirement_version_id)
            .limit(26)
        )
    )
    if not records:
        raise HTTPException(409, "Synchronize the mapped Jira project before reviewing evidence")
    if len(records) > 25 or len(requirements) > 25:
        raise HTTPException(
            422,
            "This review supports 25 Jira issues and 25 baseline requirements; use individual "
            "analysis and evidence-discovery controls for larger projects",
        )
    # Freeze IDs and text; worker idempotency keys bind children to this row.
    issues: list[dict[str, object]] = []
    for record in records:
        artifact = db.get_one(DeliveryArtifact, record.artifact_id)
        issues.append(
            {
                "record_id": record.id,
                "artifact_id": artifact.id,
                "revision": artifact.revision,
                "source_url": record.source_url,
                "issue_key": record.details.get("issue_key"),
                "input_text": (artifact.title + "\n" + artifact.description)[:4000],
                "input_truncated": len(artifact.title + "\n" + artifact.description) > 4000,
            }
        )
    operation = Operation(
        project_id=project_id,
        actor_id=auth.user.id,
        kind="integration_review",
        status="queued",
        payload={
            "baseline_id": baseline.id,
            "issues": issues,
            "requirement_ids": requirements,
            "session_id": auth.session.id,
        },
    )
    db.add(operation)
    db.flush()
    result = OperationOut.model_validate(operation)
    remember(db, auth, project_id, "integration.review", key, body, result)
    audit(db, auth.user, "integration.review_queued", operation.id, project_id)
    db.commit()
    return result


def run_review(factory: sessionmaker[Session], operation_id: str) -> None:
    from datetime import timedelta

    from app.models import LoginSession, Member, new_id, now
    from app.security import aware

    with factory() as db:
        initial = db.get(Operation, operation_id)
        if initial is None or initial.kind != "integration_review" or not initial.project_id:
            return
        db.scalar(select(Project).where(Project.id == initial.project_id).with_for_update())
        operation = db.scalar(
            select(Operation)
            .where(Operation.id == operation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if operation is None or operation.status != "queued":
            return
        user = db.get(User, operation.actor_id)
        session = db.get(LoginSession, str(operation.payload["session_id"]))
        member = db.get(Member, (operation.project_id, operation.actor_id))
        project = db.get_one(Project, operation.project_id)
        if (
            not user
            or not user.is_active
            or not session
            or session.revoked_at
            or aware(session.expires_at) <= now()
            or not (user.is_admin or member and member.role == "lead")
            or project.status != "active"
            or not project.external_ai_consent
            or not retrieval_available(db, project.id)
        ):
            operation.status, operation.error = (
                "failed",
                "Project, source, session or AI consent access changed",
            )
            db.commit()
            return
        auth = Principal(user, session)
        payload = operation.payload
        project_id = project.id
        operation.status, operation.fence = "running", new_id()
        operation.attempts += 1
        operation.lease_until = now() + timedelta(minutes=6)
        fence = operation.fence
        db.commit()

        def check_lease(row: Operation | None = operation) -> None:
            # Child enqueue commands commit independently; reacquire the parent fence each time.
            if row is None:
                raise HTTPException(409, "Review is unavailable")
            db.refresh(user)
            lock_write(db, auth, project_id, lead=True)
            db.refresh(row, with_for_update=True)
            db.refresh(session)
            if (
                row.status != "running"
                or row.fence != fence
                or not row.lease_until
                or aware(row.lease_until) <= now()
                or session.revoked_at
                or aware(session.expires_at) <= now()
                or not user.is_active
                or not db.get_one(Project, project_id).external_ai_consent
            ):
                raise HTTPException(409, "Review lease or session changed")
            require_retrieval(db, project_id)
            row.lease_until = now() + timedelta(minutes=6)

        child_ids: list[str] = []
        try:
            issues = payload["issues"]
            requirement_ids = payload["requirement_ids"]
            if not isinstance(issues, list) or not isinstance(requirement_ids, list):
                raise ValueError("Invalid frozen review inputs")
            for issue in issues:
                check_lease()
                if not isinstance(issue, dict):
                    raise ValueError("Invalid frozen issue")
                artifact = db.get(DeliveryArtifact, str(issue["artifact_id"]))
                if artifact is None or artifact.revision != issue["revision"]:
                    raise HTTPException(409, "Jira evidence changed; queue a new review")
                child = grounded_analysis.enqueue(
                    db,
                    auth,
                    project_id,
                    grounded_analysis.GroundedCreate(
                        baseline_id=str(payload["baseline_id"]), input_text=str(issue["input_text"])
                    ),
                    f"review:{operation_id}:issue:{issue['record_id']}",
                )
                child_ids.append(child.id)
            for requirement in requirement_ids:
                check_lease()
                child = evidence_discovery.enqueue(
                    db,
                    auth,
                    project_id,
                    evidence_discovery.DiscoveryCreate(
                        baseline_id=str(payload["baseline_id"]),
                        requirement_version_id=str(requirement),
                    ),
                    f"review:{operation_id}:requirement:{requirement}",
                )
                child_ids.append(child.id)
            # Existing jobs preserve citations, proposed matches and human review independently.
            children = list(db.scalars(select(Operation).where(Operation.id.in_(child_ids))))
            pending = any(child.status in {"queued", "running"} for child in children)
            delivery_run_id = None
            if not pending:
                from app.domains.delivery.delivery_intelligence_schemas import (
                    DeliveryAnalyzeCreate,
                )
                from app.domains.delivery.delivery_intelligence_service import create_run

                check_lease()
                delivery = create_run(
                    project_id,
                    DeliveryAnalyzeCreate(baseline_id=str(payload["baseline_id"])),
                    auth,
                    db,
                    f"integration-review:{operation_id}",
                    external_access_verified=True,
                )
                delivery_run_id = delivery.id
            check_lease()
            operation.result = {
                "delivery_run_id": delivery_run_id,
                "baseline_id": payload["baseline_id"],
                "child_operation_ids": child_ids,
                "jira_sources": payload["issues"],
                "outcome": "processing" if pending else "needs_human_review",
                "limitations": "Source snapshots may be incomplete. Missing evidence is not proof "
                "of missing implementation. Jira work is not a recorded change approval. "
                "Inputs over 4,000 characters are marked truncated.",
            }
            failed = any(
                child.status not in {"queued", "running", "succeeded"} for child in children
            )
            operation.status = "queued" if pending else "failed" if failed else "succeeded"
            operation.dispatched_at = now()
            operation.error = (
                "Some review jobs failed; inspect their diagnostics before deciding"
                if failed
                else None
            )
            db.commit()
        except (HTTPException, ValueError, TypeError):
            db.rollback()
            operation = db.get_one(Operation, operation_id)
            if operation.fence != fence or operation.status != "running":
                return
            operation.status, operation.error = (
                "failed",
                "Review inputs changed or could not be scheduled; "
                "inspect existing child jobs and queue a new review",
            )
            db.commit()
