"""Run persisted DeliveryGap jobs locally without Redis/RQ."""

from __future__ import annotations

import logging
import os
import signal
import time
from collections.abc import Callable

from app.db.session import SessionLocal
from app.domains.sources.source_storage import Storage, get_storage
from app.jobs.integration_jobs import enqueue_due_jira_syncs
from app.jobs.operation_jobs import execute_with
from app.jobs.source_jobs import dispatch as dispatch_sources
from app.jobs.source_jobs import run_parse
from app.models import now
from app.operation_models import Operation
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

LOGGER = logging.getLogger("deliverygap.local_worker")
POLL_SECONDS = 0.5
Factory = sessionmaker[Session]


def recover_expired_operations(factory: Factory, project_id: str) -> list[str]:
    with factory() as db:
        operations = list(
            db.scalars(
                select(Operation)
                .where(
                    Operation.project_id == project_id,
                    Operation.status == "running",
                    or_(Operation.lease_until.is_(None), Operation.lease_until <= now()),
                )
                .order_by(Operation.created_at)
                .limit(25)
            )
        )
        recovered: list[str] = []
        for operation in operations:
            operation.fence = None
            operation.lease_until = None
            operation.dispatched_at = None
            if operation.attempts >= 3:
                operation.status = "failed"
                operation.error = "Worker stopped before completing provider work"
            else:
                operation.status = "queued"
                operation.error = "Previous local worker lease expired; retrying"
                recovered.append(operation.id)
        db.commit()
        return recovered


def process_once(
    factory: Factory = SessionLocal,
    storage_factory: Callable[[], Storage] = get_storage,
    *,
    project_id: str,
) -> int:
    if not project_id.strip():
        raise ValueError("A project ID is required to scope local worker processing")
    source_ids: list[str] = []
    dispatch_sources(
        factory,
        lambda job_id, _delivery_id: source_ids.append(job_id),
        project_id=project_id,
    )
    enqueue_due_jira_syncs(factory, project_id=project_id)
    storage = storage_factory()
    for job_id in dict.fromkeys(source_ids):
        run_parse(factory, storage, job_id)

    expired = recover_expired_operations(factory, project_id)
    with factory() as db:
        operation_ids = list(
            db.scalars(
                select(Operation.id)
                .where(Operation.project_id == project_id, Operation.status == "queued")
                .order_by(Operation.created_at)
                .limit(25)
            )
        )
    for operation_id in dict.fromkeys([*expired, *operation_ids]):
        execute_with(factory, operation_id)
    return len(source_ids) + len(operation_ids)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    project_id = os.environ.get("LOCAL_WORKER_PROJECT_ID", "").strip()
    if not project_id:
        raise SystemExit(
            "LOCAL_WORKER_PROJECT_ID is required; the local worker will not process all projects."
        )
    LOGGER.info("local_worker_project_scope_enabled")
    stopping = False

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while not stopping:
        try:
            worked = process_once(project_id=project_id)
        except Exception:
            LOGGER.error("local_worker_iteration_failed")
            worked = 0
        time.sleep(0.05 if worked else POLL_SECONDS)


if __name__ == "__main__":
    main()
