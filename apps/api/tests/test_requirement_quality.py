import json
from uuid import uuid4

import pytest
from app.ai_gateway import GatewayUnavailable
from app.domains.requirements.requirement_quality_models import (
    RequirementQualityFinding,
    RequirementQualityReviewEvent,
    RequirementQualityRun,
)
from app.jobs.operation_jobs import execute_with
from sqlalchemy import select
from test_foundation import create_project


def post(client, path, body, key=None):
    return client.post(path, json=body, headers={"Idempotency-Key": key or str(uuid4())})


@pytest.mark.parametrize("mode", ["valid", "invalid_reference", "invalid_quote", "provider_error"])
def test_requirement_quality_api_provider_validation_persistence_and_review(
    client, login, database, monkeypatch, mode
):
    login()
    project = create_project(client)
    base = f"/api/v1/projects/{project['id']}"
    assert client.patch(base + "/ai-consent", json={"enabled": True}).status_code == 200
    requirement = post(
        client,
        base + "/requirements",
        {
            "title": "Fast checkout",
            "content": "The system should process refunds quickly.",
        },
    ).json()
    requirement_id = requirement["id"]
    response = post(client, base + "/requirement-quality/analyze", {})
    assert response.status_code == 202, response.text
    operation_id = response.json()["id"]
    calls: list[dict[str, object]] = []

    class FakeProvider:
        observations = [{"attempt": 1, "model": "fake-model", "status": 200, "usage": None}]
        should_continue = None

        def complete(self, prompt, **kwargs):
            calls.append({"prompt": prompt, **kwargs})
            assert kwargs["model"]
            assert kwargs["response_schema"]["properties"]["findings"]
            if mode == "provider_error":
                raise GatewayUnavailable("Synthetic provider unavailable")
            snapshot = json.loads(prompt.split("REQUIREMENT RECORDS:\n", 1)[1])
            row = snapshot[0]
            return json.dumps(
                {
                    "findings": [
                        {
                            "category": "non_testable",
                            "severity": "medium",
                            "requirement_ids": [
                                "hallucinated-id"
                                if mode == "invalid_reference"
                                else row["requirement_id"]
                            ],
                            "citations": [
                                {
                                    "requirement_id": row["requirement_id"],
                                    "quote": (
                                        "invented phrase"
                                        if mode == "invalid_quote"
                                        else "process refunds quickly"
                                    ),
                                }
                            ],
                            "summary": "The timing term is not measurable.",
                            "recommendation": "Define a measurable refund-processing target.",
                        }
                    ]
                }
            )

    monkeypatch.setattr(
        "app.domains.requirements.requirement_quality_service.get_ai_provider",
        lambda _provider: FakeProvider(),
    )
    execute_with(database, operation_id)
    execute_with(database, operation_id)
    operation = client.get(base + f"/operations/{operation_id}").json()
    assert len(calls) == 1, operation.get("error")
    assert operation["status"] == ("succeeded" if mode == "valid" else "failed")
    history = client.get(base + "/requirement-quality").json()
    assert len(history) == 1
    detail_path = base + f"/requirement-quality/{history[0]['id']}"
    saved = client.get(detail_path)
    assert saved.status_code == 200
    result = saved.json()
    assert result["provider"] in {"neon", "gemini"}
    assert result["model"] != ""
    assert result["prompt_sha256"] and result["input_sha256"]
    if mode == "valid":
        assert result["status"] == "succeeded"
        finding = result["findings"][0]
        assert finding["citations"][0]["requirement_id"] == requirement_id
        assert finding["citations"][0]["requirement_version_id"] == requirement["versions"][0]["id"]
        assert finding["review_status"] == "pending"
        revision = requirement["current_version"]
        reviewed = client.post(
            detail_path + f"/findings/{finding['id']}/review",
            json={"decision": "accepted", "expected_revision": 1},
        )
        assert reviewed.status_code == 200, reviewed.text
        assert reviewed.json()["review_status"] == "accepted"
        assert (
            client.post(
                detail_path + f"/findings/{finding['id']}/review",
                json={"decision": "dismissed", "expected_revision": 1},
            ).status_code
            == 409
        )
        with database() as db:
            assert len(list(db.scalars(select(RequirementQualityReviewEvent)))) == 1
            assert len(list(db.scalars(select(RequirementQualityFinding)))) == 1
            run = db.get(RequirementQualityRun, result["id"])
            assert run and run.status == "succeeded"
        unchanged = client.get(base + f"/requirements/{requirement_id}").json()
        assert unchanged["current_version"] == revision
        assert unchanged["versions"][0]["status"] == "draft"
    else:
        assert result["status"] == "failed"
        assert result["findings"] == []

    login("outsider")
    assert client.get(detail_path).status_code == 404


def test_requirement_quality_requires_consent_and_project_scoped_requirement_ids(client, login):
    login()
    project = create_project(client)
    base = f"/api/v1/projects/{project['id']}"
    response = post(client, base + "/requirement-quality/analyze", {})
    assert response.status_code == 409
    client.patch(base + "/ai-consent", json={"enabled": True})
    response = post(client, base + "/requirement-quality/analyze", {"requirement_ids": ["unknown"]})
    assert response.status_code == 422
