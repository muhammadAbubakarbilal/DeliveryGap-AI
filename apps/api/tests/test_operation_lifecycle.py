import json

import pytest
from app.jobs.operation_jobs import execute_with
from app.operation_models import Operation
from app.scenario_models import ScenarioRun
from test_grounded_analysis import authorized_baseline
from test_operations import post


def enqueue_target(client, base, baseline, kind):
    if kind == "requirement_quality":
        operation = post(client, base + "/requirement-quality/analyze", {}).json()
        run = client.get(base + "/requirement-quality").json()[0]
        return operation["id"], lambda: client.get(
            base + f"/requirement-quality/{run['id']}"
        ).json()
    if kind == "recovery_recommendation":
        risk = client.post(base + "/risks/refresh", json={"baseline_id": baseline["id"]}).json()[0]
        plan = post(client, base + "/recovery", {"risk_id": risk["id"]}).json()
        return plan["generation_operation_id"], lambda: client.get(base + "/recovery").json()[0]
    task = post(
        client, base + "/tasks", {"title": "Task", "estimated_days": 2, "status": "todo"}
    ).json()
    scenario = client.post(
        base + "/scenarios", json={"scenario_type": "delay_task", "task_id": task["id"], "days": 1}
    ).json()
    operation = post(client, base + f"/scenarios/{scenario['id']}/explanation", {}).json()
    return operation["id"], lambda: client.get(base + "/scenarios").json()[0]


@pytest.mark.parametrize(
    "kind,field,warning",
    [
        ("requirement_quality", "status", "error"),
        ("recovery_recommendation", "generation_status", "generation_warning"),
        ("workflow_explanation", "ai_explanation_status", "ai_generation_warning"),
    ],
)
@pytest.mark.parametrize("running", [False, True])
def test_cancel_reconciles_target_and_rejects_late_worker(
    client, login, database, monkeypatch, kind, field, warning, running
):
    base, baseline = authorized_baseline(client, login, database)
    operation_id, target = enqueue_target(client, base, baseline, kind)
    original = target()
    calls = []

    def cancel():
        response = client.post(base + f"/operations/{operation_id}/cancel")
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "cancelled"

    class Provider:
        observations = []

        def complete(self, *args, **kwargs):
            calls.append(True)
            cancel()
            return json.dumps({"findings": [], "explanation": "Late explanation"})

    module = {
        "requirement_quality": "domains.requirements.requirement_quality_service",
        "recovery_recommendation": "domains.recovery.recovery_service",
        "workflow_explanation": "workflow_explanations",
    }[kind]
    monkeypatch.setattr(f"app.{module}.get_ai_provider", lambda _: Provider())
    if not running:
        cancel()
    execute_with(database, operation_id)
    assert len(calls) == int(running)
    result = target()
    assert result[field] == "failed"
    assert "cancel" in result[warning].lower()
    if kind == "recovery_recommendation":
        assert result["status"] == "draft"
        assert result["actions"] == original["actions"]
        assert client.get(base + "/tasks").json() == []
    with database() as db:
        operation = db.get(Operation, operation_id)
        assert operation.status == "cancelled"
        assert operation.fence is None
    assert post(client, base + f"/operations/{operation_id}/retry", {}).status_code == 409
    cancel()


@pytest.mark.parametrize("during_run", [False, True])
def test_superseded_explanation_does_not_overwrite_new_target(
    client, login, database, monkeypatch, during_run
):
    base, baseline = authorized_baseline(client, login, database)
    old_id, target = enqueue_target(client, base, baseline, "workflow_explanation")
    path = base + f"/scenarios/{target()['id']}/explanation"
    new_ids = []

    def replace():
        new_ids.append(post(client, path, {}).json()["id"])

    class Provider:
        observations = []

        def complete(self, *args, **kwargs):
            if during_run:
                replace()
            return json.dumps({"explanation": "Superseded explanation"})

    monkeypatch.setattr("app.workflow_explanations.get_ai_provider", lambda _: Provider())
    if not during_run:
        replace()
    execute_with(database, old_id)
    saved = target()
    with database() as db:
        assert db.get(ScenarioRun, saved["id"]).ai_operation_id == new_ids[0]
    assert saved["ai_explanation_status"] == "queued"
    assert saved["ai_explanation"] is None
    assert client.post(base + f"/operations/{new_ids[0]}/cancel").status_code == 200


def test_old_cancellation_cannot_clear_new_explanation(client, login, database):
    base, baseline = authorized_baseline(client, login, database)
    old_id, target = enqueue_target(client, base, baseline, "workflow_explanation")
    newer = post(client, base + f"/scenarios/{target()['id']}/explanation", {}).json()
    assert client.post(base + f"/operations/{old_id}/cancel").status_code == 200
    assert target()["ai_explanation_status"] == "queued"
    with database() as db:
        assert db.get(ScenarioRun, target()["id"]).ai_operation_id == newer["id"]


def test_quality_retry_fences_previous_attempt_and_completed_cancel_conflicts(
    client, login, database, monkeypatch
):
    from app.domains.requirements.requirement_quality_models import RequirementQualityRun
    from sqlalchemy import select

    base, baseline = authorized_baseline(client, login, database)
    operation_id, target = enqueue_target(client, base, baseline, "requirement_quality")
    calls = []

    class Provider:
        observations = []

        def complete(self, *args, **kwargs):
            calls.append(True)
            if len(calls) == 1:
                with database() as db:
                    operation = db.get(Operation, operation_id)
                    operation.status, operation.fence, operation.lease_until = "failed", None, None
                    db.scalar(
                        select(RequirementQualityRun).where(
                            RequirementQualityRun.operation_id == operation_id
                        )
                    ).status = "failed"
                    db.commit()
                assert (
                    post(client, base + f"/operations/{operation_id}/retry", {}).status_code == 202
                )
            return json.dumps({"findings": []})

    monkeypatch.setattr(
        "app.domains.requirements.requirement_quality_service.get_ai_provider",
        lambda _: Provider(),
    )
    execute_with(database, operation_id)
    assert target()["status"] == "queued"
    execute_with(database, operation_id)
    assert target()["status"] == "succeeded"
    assert client.post(base + f"/operations/{operation_id}/cancel").status_code == 409
    assert target()["status"] == "succeeded"


def test_cancelled_recovery_retains_reviewable_deterministic_plan(client, login, database):
    base, baseline = authorized_baseline(client, login, database)
    operation_id, target = enqueue_target(client, base, baseline, "recovery_recommendation")
    assert client.post(base + f"/operations/{operation_id}/cancel").status_code == 200
    plan = target()
    path = base + f"/recovery/{plan['id']}"
    assert post(client, path + "/execute", {}).status_code == 409
    assert client.post(path + "/decision", json={"decision": "approve"}).status_code == 200
    first = post(client, path + "/execute", {}, "execution")
    assert first.status_code == 200, first.text
    assert post(client, path + "/execute", {}, "execution").json() == first.json()
    assert post(client, path + "/execute", {}, "another-execution").status_code == 409
    assert len(client.get(base + "/tasks").json()) == len(plan["actions"])


@pytest.mark.parametrize(
    "kind",
    [
        "report",
        "extraction",
        "analysis",
        "assistant",
        "evaluation",
        "evidence_discovery",
        "integration_sync",
        "import",
    ],
)
def test_cancel_queued_operation_does_not_execute(client, login, database, kind):
    base, _ = authorized_baseline(client, login, database)
    with database() as db:
        operation = Operation(
            project_id=base.rsplit("/", 1)[-1],
            actor_id="admin",
            kind=kind,
            status="queued",
            payload={},
        )
        db.add(operation)
        db.commit()
        operation_id = operation.id
    assert client.post(base + f"/operations/{operation_id}/cancel").status_code == 200
    execute_with(database, operation_id)
    with database() as db:
        operation = db.get(Operation, operation_id)
        assert operation.status == "cancelled"
        assert operation.attempts == 0
        assert operation.result is None


@pytest.mark.parametrize(
    "kind,field",
    [
        ("requirement_quality", "status"),
        ("recovery_recommendation", "generation_status"),
        ("workflow_explanation", "ai_explanation_status"),
    ],
)
@pytest.mark.parametrize("failure", ["precheck", "exhausted"])
def test_terminal_dispatch_failure_reconciles_target(
    client, login, database, monkeypatch, kind, field, failure
):
    from app.domains.integrations.integration_providers import IntegrationFailure
    from app.jobs.operation_jobs import dispatch_operations

    base, baseline = authorized_baseline(client, login, database)
    operation_id, target = enqueue_target(client, base, baseline, kind)
    if failure == "precheck":

        def unavailable(*args):
            raise IntegrationFailure("Synthetic access loss")

        monkeypatch.setattr(
            "app.domains.integrations.integration_access.verify_remote_access", unavailable
        )
        execute_with(database, operation_id)
    else:
        with database() as db:
            operation = db.get(Operation, operation_id)
            operation.status, operation.attempts = "running", 3
            operation.lease_until = None
            db.commit()
        monkeypatch.setattr("app.jobs.operation_jobs.SessionLocal", database)
        monkeypatch.setattr("app.jobs.integration_jobs.enqueue_due_jira_syncs", lambda _: None)
        dispatch_operations()
    assert target()[field] == "failed"
    with database() as db:
        assert db.get(Operation, operation_id).status == "failed"
