import pytest
from app.domains.integrations.integration_providers import IntegrationFailure
from app.jobs.operation_jobs import execute_with
from app.operation_models import Operation
from test_foundation import create_project


@pytest.mark.parametrize(
    "new_status,attempts",
    [
        ("cancelled", 0),
        ("running", 0),
        ("succeeded", 0),
        ("queued", 0),
        ("queued", 1),
    ],
)
def test_failed_remote_precheck_preserves_newer_operation_state(
    client, login, database, monkeypatch, new_status, attempts
):
    login()
    project = create_project(client)
    with database() as db:
        db.add(
            Operation(
                id="precheck-operation",
                project_id=project["id"],
                actor_id="admin",
                kind="assistant",
                status="queued",
                payload={},
            )
        )
        db.commit()

    def precheck(*args):
        # Another delivery or cancellation commits while this worker waits on network I/O.
        with database() as db:
            operation = db.get_one(Operation, "precheck-operation")
            operation.status = new_status
            operation.attempts = attempts
            operation.fence = "new-worker-fence" if new_status == "running" else None
            operation.result = {"retained": True}
            db.commit()
        raise IntegrationFailure("Synthetic remote access failure")

    monkeypatch.setattr(
        "app.domains.integrations.integration_access.verify_remote_access", precheck
    )
    execute_with(database, "precheck-operation")
    with database() as db:
        operation = db.get_one(Operation, "precheck-operation")
        assert operation.status == (
            "failed" if new_status == "queued" and attempts == 0 else new_status
        )
        assert operation.result == {"retained": True}
        if new_status == "running":
            assert operation.fence == "new-worker-fence"
        if new_status != "queued":
            assert operation.error is None
