import json

import httpx
import pytest
from app.ai_gateway import GeminiGateway
from app.config import Settings
from app.domains.recovery.recovery_service import run_recommendation
from test_grounded_analysis import authorized_baseline


@pytest.mark.parametrize("response_kind", ["partial", "missing_content", "invalid_plan"])
def test_recovery_distinguishes_gateway_and_plan_validation_without_live_calls(
    client, login, database, monkeypatch, response_kind
):
    base, baseline = authorized_baseline(client, login, database)
    risk = client.post(base + "/risks/refresh", json={"baseline_id": baseline["id"]}).json()[0]
    calls = []

    def respond(request):
        payload = json.loads(request.content)
        config = payload["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert config["maxOutputTokens"] == 4000
        assert config["responseJsonSchema"]["type"] == "object"
        calls.append(request.url.path)
        candidate: dict[str, object] = {
            "finishReason": "MAX_TOKENS" if response_kind == "partial" else "STOP"
        }
        if response_kind != "missing_content":
            candidate["content"] = {"parts": [{"text": '{"suggested_tasks":"invalid"}'}]}
        return httpx.Response(200, json={"candidates": [candidate]})

    gateway = GeminiGateway(
        Settings(gemini_api_key="isolated-test-key"), httpx.MockTransport(respond)
    )
    monkeypatch.setattr("app.domains.recovery.recovery_service.get_ai_provider", lambda _: gateway)
    plan = client.post(
        base + "/recovery",
        json={"risk_id": risk["id"]},
        headers={"Idempotency-Key": "offline-diagnostic"},
    ).json()
    run_recommendation(database, plan["generation_operation_id"])
    saved = client.get(base + "/recovery").json()[0]
    assert len(calls) == 1
    assert saved["generation_status"] == "fallback"
    assert saved["provenance"] == "deterministic_fallback"
    expected = (
        "AI recommendations failed output validation; deterministic fallback used."
        if response_kind == "invalid_plan"
        else "AI recommendations unavailable (validation_failed); deterministic fallback used."
    )
    assert saved["generation_warning"] == expected
    assert (
        client.post(
            base + f"/recovery/{plan['id']}/execute",
            headers={"Idempotency-Key": "offline-no-approval"},
        ).status_code
        == 409
    )
    assert client.get(base + "/tasks").json() == []


def test_recovery_requires_approval_and_executes_internal_task(
    client, login, database, monkeypatch
):
    base, baseline = authorized_baseline(client, login, database)
    risks = client.post(base + "/risks/refresh", json={"baseline_id": baseline["id"]})
    assert risks.status_code == 200, risks.text
    risk = next(row for row in risks.json() if row["status"] == "open")

    class Provider:
        observations = []

        def complete(self, prompt, **kwargs):
            assert "approved_requirements" in prompt
            assert kwargs["response_schema"]["type"] == "object"
            return json.dumps(
                {
                    "corrective_actions": ["Confirm the checkout acceptance criteria."],
                    "suggested_tasks": [
                        {
                            "title": "Verify checkout currency handling",
                            "description": "Review the supported currency behavior.",
                            "acceptance_criteria": (
                                "Approved behavior is covered by a passing test."
                            ),
                            "requirement_ids": [baseline["items"][0]["requirement_version_id"]],
                            "evidence_ids": [],
                        }
                    ],
                    "clarification_questions": ["Should guest checkout be supported?"],
                    "draft_client_update": "Draft only: we are validating the requirement.",
                    "missing_information": ["Client confirmation of guest checkout."],
                }
            )

    monkeypatch.setattr(
        "app.domains.recovery.recovery_service.get_ai_provider", lambda _: Provider()
    )
    plan = client.post(
        base + "/recovery",
        json={"risk_id": risk["id"]},
        headers={"Idempotency-Key": "recovery-plan"},
    )
    assert plan.status_code == 201, plan.text
    operation_id = plan.json()["generation_operation_id"]
    assert plan.json()["generation_status"] == "queued"
    run_recommendation(database, operation_id)
    completed = client.get(base + f"/operations/{operation_id}").json()
    assert completed["status"] == "succeeded"
    assert completed["result"]["inference"] == "ai_generated"
    plan = client.get(base + "/recovery").json()[0]
    assert plan["provenance"] == "ai_generated"
    assert plan["recommendations"]["clarification_questions"] == [
        "Should guest checkout be supported?"
    ]
    assert plan["recommendations"]["draft_client_update"].startswith("Draft only")
    plan_id = plan["id"]
    blocked = client.post(
        base + f"/recovery/{plan_id}/execute",
        headers={"Idempotency-Key": "recovery-execute-before-approval"},
    )
    assert blocked.status_code == 409
    approved = client.post(base + f"/recovery/{plan_id}/decision", json={"decision": "approve"})
    assert approved.status_code == 200, approved.text
    executed = client.post(
        base + f"/recovery/{plan_id}/execute",
        headers={"Idempotency-Key": "recovery-execute"},
    )
    assert executed.status_code == 200, executed.text
    assert executed.json()[0]["action_type"] == "create_draft_task"
    assert client.get(base + "/tasks").json()[0]["status"] == "todo"
    replayed = client.post(
        base + f"/recovery/{plan_id}/execute", headers={"Idempotency-Key": "recovery-execute"}
    )
    assert replayed.status_code == 200, replayed.text
    assert replayed.json() == executed.json()
    assert len(client.get(base + "/tasks").json()) == 1
    assert client.get(base + "/recovery").json()[0]["status"] == "executed"
    login("outsider")
    assert client.get(base + "/recovery").status_code == 404


def test_recovery_rejects_untrusted_model_record_references_and_shows_fallback(
    client, login, database, monkeypatch
):
    base, baseline = authorized_baseline(client, login, database)
    risks = client.post(base + "/risks/refresh", json={"baseline_id": baseline["id"]})
    risk = next(row for row in risks.json() if row["status"] == "open")

    class Provider:
        observations = []

        def complete(self, prompt, **kwargs):
            return json.dumps(
                {
                    "corrective_actions": ["Review the risk."],
                    "suggested_tasks": [
                        {
                            "title": "Untrusted suggestion",
                            "description": "Task",
                            "acceptance_criteria": "Verify",
                            "requirement_ids": ["foreign-or-invented-id"],
                            "evidence_ids": [],
                        }
                    ],
                    "clarification_questions": [],
                    "draft_client_update": None,
                    "missing_information": [],
                }
            )

    monkeypatch.setattr(
        "app.domains.recovery.recovery_service.get_ai_provider", lambda _: Provider()
    )
    plan = client.post(
        base + "/recovery",
        json={"risk_id": risk["id"]},
        headers={"Idempotency-Key": "recovery-invalid-reference"},
    )
    assert plan.status_code == 201, plan.text
    operation_id = plan.json()["generation_operation_id"]
    run_recommendation(database, operation_id)
    plan = client.get(base + "/recovery").json()[0]
    assert plan["provenance"] == "deterministic_fallback"
    assert "validation" in plan["generation_warning"]
    assert plan["actions"][0]["title"].startswith("Recovery:")
