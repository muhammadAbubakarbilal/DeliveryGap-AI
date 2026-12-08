import json

import pytest
from app.jobs.operation_jobs import execute_with
from app.models import Project
from app.workflow_explanations import run_explanation
from test_grounded_analysis import authorized_baseline
from test_operations import baseline, post


def test_scenario_explanation_is_queued_grounded_and_idempotent(
    client, login, database, monkeypatch
):
    base, _ = baseline(client, login, database)
    task = post(
        client,
        base + "/tasks",
        {"title": "Verify checkout", "estimated_days": 2, "status": "todo"},
    ).json()
    scenario = client.post(
        base + "/scenarios",
        json={"scenario_type": "delay_task", "task_id": task["id"], "days": 1},
    ).json()
    with database() as db:
        db.get(Project, base.split("/")[-1]).external_ai_consent = True
        db.commit()

    class Provider:
        observations = [{"latency_ms": 8, "input_tokens": 40, "output_tokens": 20}]

        def complete(self, prompt, **kwargs):
            assert "deterministic_result" in prompt
            assert "scenario_type" in prompt
            assert kwargs["response_schema"]["type"] == "object"
            return json.dumps(
                {"explanation": "A one-day delay extends the simulated path by one day."}
            )

    monkeypatch.setattr("app.workflow_explanations.get_ai_provider", lambda _: Provider())
    request_path = base + f"/scenarios/{scenario['id']}/explanation"
    queued = client.post(request_path, headers={"Idempotency-Key": "scenario-ai"})
    assert queued.status_code == 202, queued.text
    replayed = client.post(request_path, headers={"Idempotency-Key": "scenario-ai"})
    assert replayed.status_code == 202
    assert replayed.json()["id"] == queued.json()["id"]

    other = client.post(
        base + "/scenarios",
        json={"scenario_type": "delay_task", "task_id": task["id"], "days": 2},
    ).json()
    mismatched_replay = client.post(
        base + f"/scenarios/{other['id']}/explanation",
        headers={"Idempotency-Key": "scenario-ai"},
    )
    assert mismatched_replay.status_code == 409

    run_explanation(database, queued.json()["id"])
    result = client.get(base + "/scenarios").json()
    completed = next(row for row in result if row["id"] == scenario["id"])
    assert completed["ai_explanation_status"] == "completed"
    assert completed["ai_explanation"].startswith("A one-day delay")
    assert completed["result"] == scenario["result"]


def test_commercial_explanation_uses_latest_assessment_and_preserves_calculation(
    client, login, database, monkeypatch
):
    base, saved = baseline(client, login, database)
    consent = client.patch(base + "/ai-consent", json={"enabled": True})
    assert consent.status_code == 200
    run = client.post(
        base + "/analysis",
        json={"baseline_id": saved["id"], "input_text": "Add EUR and GBP checkout."},
        headers={"Idempotency-Key": "commercial-analysis"},
    ).json()
    finding = run["findings"][0]
    saved_plan = client.put(
        base + "/plan",
        json={
            "budget_amount": "10000.00",
            "internal_hourly_cost": "40.00",
            "billing_hourly_rate": "100.00",
            "approved_change_fees": "0.00",
            "revision": 0,
        },
    )
    assert saved_plan.status_code == 200, saved_plan.text
    saved_assessment = client.post(
        base + f"/findings/{finding['id']}/commercial-impact",
        json={
            "estimated_hours": "4.00",
            "approved_change_fee": "500.00",
            "assumptions": "Four engineering hours from team estimate.",
            "expected_revision": 0,
        },
        headers={"Idempotency-Key": "commercial-assessment"},
    )
    assert saved_assessment.status_code == 201, saved_assessment.text
    deterministic = saved_assessment.json()["cost_exposure"]

    class Provider:
        observations = []

        def complete(self, prompt, **kwargs):
            assert "deterministic_calculations" in prompt
            assert "recorded_assumptions" in prompt
            return json.dumps(
                {"explanation": "The recorded four hours yield the displayed deterministic cost."}
            )

    monkeypatch.setattr("app.workflow_explanations.get_ai_provider", lambda _: Provider())
    request_path = base + f"/findings/{finding['id']}/commercial-impact/explanation"
    queued_operation = client.post(request_path, headers={"Idempotency-Key": "commercial-ai"})
    assert queued_operation.status_code == 202, queued_operation.text
    run_explanation(database, queued_operation.json()["id"])
    result = client.get(base + f"/findings/{finding['id']}/commercial-impact").json()
    assert result["ai_explanation_status"] == "completed"
    assert result["ai_explanation"].startswith("The recorded four hours")
    assert result["cost_exposure"] == deterministic


@pytest.mark.parametrize("valid_output", [True, False])
def test_risk_interpretation_is_provider_backed_persisted_and_does_not_change_signal(
    client, login, database, monkeypatch, valid_output
):
    base, published = authorized_baseline(client, login, database)
    refreshed = client.post(base + "/risks/refresh", json={"baseline_id": published["id"]})
    assert refreshed.status_code == 200, refreshed.text
    risk = next(row for row in refreshed.json() if row["kind"] == "unverified_requirement")

    class Provider:
        observations = [{"model": "fake-risk-interpreter", "status": 200}]

        def complete(self, prompt, **kwargs):
            assert "deterministic_project_risk" in prompt
            assert risk["id"] in prompt
            assert kwargs["response_schema"]["properties"]["explanation"]["type"] == "string"
            if not valid_output:
                return json.dumps({"explanation": "", "severity": "critical"})
            return json.dumps(
                {"explanation": "The signal reflects an evidence gap, not proof of missing work."}
            )

    monkeypatch.setattr("app.workflow_explanations.get_ai_provider", lambda _: Provider())
    queued = client.post(
        base + f"/risks/{risk['id']}/explanation",
        headers={"Idempotency-Key": f"risk-ai-{valid_output}"},
    )
    assert queued.status_code == 202, queued.text
    run_explanation(database, queued.json()["id"])
    persisted = client.get(base + f"/risks?baseline_id={published['id']}").json()
    result = next(row for row in persisted if row["id"] == risk["id"])
    assert result["explanation"] == risk["explanation"]
    assert result["severity"] == risk["severity"]
    assert result["provenance"] == "deterministic"
    if valid_output:
        assert result["ai_explanation_status"] == "completed"
        assert "not proof" in result["ai_explanation"]
    else:
        assert result["ai_explanation_status"] == "failed"
        assert result["ai_generation_warning"]

    login("outsider")
    denied = client.post(
        base + f"/risks/{risk['id']}/explanation",
        headers={"Idempotency-Key": "outsider-risk-ai"},
    )
    assert denied.status_code == 404


def test_impact_interpretation_uses_recorded_dependency_context_and_persists(
    client, login, database, monkeypatch
):
    base, published = baseline(client, login, database)
    consent = client.patch(base + "/ai-consent", json={"enabled": True})
    assert consent.status_code == 200
    run = client.post(
        base + "/analysis",
        json={"baseline_id": published["id"], "input_text": "Add EUR and GBP checkout."},
        headers={"Idempotency-Key": "impact-ai-analysis"},
    )
    assert run.status_code == 201, run.text
    finding = run.json()["findings"][0]

    class Provider:
        observations = [{"model": "fake-impact-interpreter", "status": 200}]

        def complete(self, prompt, **kwargs):
            assert "change_impact_and_dependencies" in prompt
            assert finding["id"] in prompt
            assert kwargs["response_schema"]["required"] == ["explanation"]
            return json.dumps(
                {"explanation": "No linked task dependencies are present in the frozen context."}
            )

    monkeypatch.setattr("app.workflow_explanations.get_ai_provider", lambda _: Provider())
    queued = client.post(
        base + f"/findings/{finding['id']}/impact/explanation",
        headers={"Idempotency-Key": "impact-ai-explanation"},
    )
    assert queued.status_code == 202, queued.text
    execute_with(database, queued.json()["id"])
    result = client.get(base + f"/findings/{finding['id']}/impact").json()
    assert result["ai_explanation_status"] == "completed"
    assert "No linked task dependencies" in result["ai_explanation"]
    assert result["tasks"] == []
    assert result["history"] == []

    login("outsider")
    denied = client.post(
        base + f"/findings/{finding['id']}/impact/explanation",
        headers={"Idempotency-Key": "outsider-impact-ai"},
    )
    assert denied.status_code == 404
