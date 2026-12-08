import json
from uuid import uuid4

import app.domains.evaluation.evaluation_datasets as evaluation_datasets
from app.jobs.operation_jobs import execute_with
from app.operation_models import Operation
from test_operations import baseline, post


def test_evaluation_dataset_catalog_discovers_available_files(tmp_path, monkeypatch):
    (tmp_path / "custom-suite.json").write_text("{}", encoding="utf-8")
    (tmp_path / "another-suite.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(evaluation_datasets, "_DATASET_ROOT", tmp_path)

    assert [path.stem for path in evaluation_datasets.evaluation_datasets()] == [
        "another-suite",
        "custom-suite",
    ]
    assert evaluation_datasets.evaluation_dataset_path("custom-suite") == (
        tmp_path / "custom-suite.json"
    )
    assert evaluation_datasets.evaluation_dataset_path("../outside") is None
    assert evaluation_datasets.evaluation_dataset_path("missing-suite") is None


def test_catalog_selection_and_configured_model_boundary(client, login, database):
    base, _ = baseline(client, login, database)
    catalog = client.get(base + "/evaluation-catalog").json()
    assert len(catalog["datasets"]) == 4
    assert all(len(row["sha256"]) == 64 for row in catalog["datasets"])
    client.patch(base + "/ai-consent", json={"enabled": True})
    body = {
        "fixture_id": "clinic-v1",
        "classification_method": "lexical",
        "retrieval_only": True,
        "confirm_synthetic_provider_send": True,
    }
    queued = post(client, base + "/evaluation-jobs", body)
    assert queued.status_code == 202
    with database() as db:
        operation = db.get(Operation, queued.json()["id"])
        assert operation.payload["config"]["classification_retrieval_method"] == "lexical"
        assert operation.payload["config"]["retrieval_only"] is True
    assert (
        post(
            client, base + "/evaluation-jobs", {**body, "completion_model": "unconfigured"}
        ).status_code
        == 422
    )
    login("outsider")
    assert client.get(base + "/evaluation-catalog").status_code == 404


def test_inspection_redacts_prompt_for_project_reviewer(client, login, database):
    base, _ = baseline(client, login, database)
    client.post(base + "/members", json={"email": "reviewer@example.com", "role": "reviewer"})
    with database() as db:
        operation = Operation(
            project_id=base.rsplit("/", 1)[1],
            actor_id="admin",
            kind="evaluation",
            status="succeeded",
            payload={},
            result={
                "config": {"executed_prompt_template": "private prompt", "prompt_sha256": "hash"}
            },
        )
        db.add(operation)
        db.commit()
        identifier = operation.id
    assert (
        client.get(base + f"/operations/{identifier}").json()["result"]["config"][
            "executed_prompt_template"
        ]
        == "private prompt"
    )
    login("reviewer")
    result = client.get(base + f"/operations/{identifier}").json()["result"]
    assert "executed_prompt_template" not in result["config"]
    assert result["config"]["prompt_sha256"] == "hash"


def test_evaluation_requires_synthetic_ack_and_project_consent(client, login, database):
    base, _ = baseline(client, login, database)
    path = base + "/evaluation-jobs"

    missing_ack = post(client, path, {"fixture_id": "shopflow-v1"})
    assert missing_ack.status_code == 422
    missing_dataset = post(
        client,
        path,
        {"confirm_synthetic_provider_send": True},
    )
    assert missing_dataset.status_code == 422
    no_consent = post(
        client,
        path,
        {"fixture_id": "shopflow-v1", "confirm_synthetic_provider_send": True},
    )
    assert no_consent.status_code == 409

    assert client.patch(base + "/ai-consent", json={"enabled": True}).status_code == 200
    unknown_dataset = post(
        client,
        path,
        {"fixture_id": "not-published", "confirm_synthetic_provider_send": True},
    )
    assert unknown_dataset.status_code == 422
    body = {"fixture_id": "shopflow-v1", "confirm_synthetic_provider_send": True}
    key = str(uuid4())
    queued = post(client, path, body, key)
    assert queued.status_code == 202, queued.text
    assert queued.json()["kind"] == "evaluation"
    assert queued.json()["status"] == "queued"
    assert post(client, path, body, key).json() == queued.json()
    with database() as db:
        operation = db.get(Operation, queued.json()["id"])
        assert operation.payload["config"]["external_data"] == "synthetic_fixture_only"
        assert operation.payload["confirmed_synthetic_provider_send"] is True
        assert operation.payload["config_sha256"]

    client.post(base + "/members", json={"email": "member@example.com", "role": "member"})
    login("member")
    assert post(client, path, body).status_code == 403


def test_evaluation_worker_runs_with_synthetic_fixture_and_persists_summary(
    client, login, database, monkeypatch
):
    from app.domains.evaluation import evaluation_service

    base, _ = baseline(client, login, database)
    assert client.patch(base + "/ai-consent", json={"enabled": True}).status_code == 200
    queued = post(
        client,
        base + "/evaluation-jobs",
        {"fixture_id": "shopflow-v1", "confirm_synthetic_provider_send": True},
    ).json()
    provider = object()
    monkeypatch.setattr(evaluation_service, "get_ai_provider", lambda _name: provider)
    observed = {}

    def fake_evaluate(
        path,
        embedder,
        completion,
        embedding_model,
        completion_model,
        provider_name,
        should_continue,
        **options,
    ):
        assert should_continue() is True
        assert options.get("fixture_data") is None
        observed["should_continue"] = should_continue
        observed["path"] = path.name
        observed["models"] = (embedding_model, completion_model, provider_name)
        observed["embedder"] = embedder
        observed["completion"] = completion
        return {
            "dataset": {"version": "shopflow-v1", "review_status": "pending_human_review"},
            "classification_quality": None,
            "retrieval_quality_by_method_at_5": None,
            "label_agreement_status": "withheld_pending_human_review_or_held_out_split",
        }

    monkeypatch.setattr(evaluation_service, "evaluate_fixture", fake_evaluate)
    execute_with(database, queued["id"])

    completed = client.get(base + f"/operations/{queued['id']}").json()
    assert completed["status"] == "succeeded"
    assert completed["result"]["dataset"]["review_status"] == "pending_human_review"
    assert completed["result"]["classification_quality"] is None
    assert completed["result"]["retrieval_quality_by_method_at_5"] is None
    assert completed["result"]["operation_config_sha256"]
    assert completed["result"]["processing_time_ms"] >= 0
    assert observed["path"] == "shopflow-v1.json"
    assert observed["models"][2] in {"neon", "gemini"}
    assert observed["should_continue"]() is False


def test_evaluation_worker_rechecks_consent_before_provider_call(
    client, login, database, monkeypatch
):
    from app.domains.evaluation import evaluation_service

    base, _ = baseline(client, login, database)
    assert client.patch(base + "/ai-consent", json={"enabled": True}).status_code == 200
    queued = post(
        client,
        base + "/evaluation-jobs",
        {"fixture_id": "shopflow-v1", "confirm_synthetic_provider_send": True},
    ).json()
    project_id = base.rsplit("/", 1)[1]
    with database() as db:
        project = db.get_one(evaluation_service.Project, project_id)
        project.external_ai_consent = False
        db.commit()
    monkeypatch.setattr(
        evaluation_service,
        "get_ai_provider",
        lambda _name: (_ for _ in ()).throw(AssertionError("Provider must not be called")),
    )
    execute_with(database, queued["id"])
    result = client.get(base + f"/operations/{queued['id']}").json()
    assert result["status"] == "failed"
    assert "consent" in result["error"].lower()


def test_evaluation_stops_after_cancellation_before_next_case(client, login, database, monkeypatch):
    from app.domains.evaluation import evaluation_service

    base, _ = baseline(client, login, database)
    assert client.patch(base + "/ai-consent", json={"enabled": True}).status_code == 200
    queued = post(
        client,
        base + "/evaluation-jobs",
        {"fixture_id": "shopflow-v1", "confirm_synthetic_provider_send": True},
    ).json()

    class FakeProvider:
        def embed_many(self, inputs, *, model, dimensions):
            return [[1.0, *([0.0] * (dimensions - 1))] for _ in inputs]

        def complete(self, prompt, *, model, max_tokens):
            data = json.loads(prompt[prompt.index('{"request":') :])
            cancelled = client.post(base + f"/operations/{queued['id']}/cancel")
            assert cancelled.status_code == 200
            return json.dumps(
                {
                    "findings": [
                        {
                            "classification": "AMBIGUOUS",
                            "summary": "The synthetic request needs clarification.",
                            "input_quote": data["request"],
                            "requirement_version_id": None,
                            "evidence_quote": None,
                        }
                    ]
                }
            )

    monkeypatch.setattr(evaluation_service, "get_ai_provider", lambda _name: FakeProvider())
    execute_with(database, queued["id"])
    result = client.get(base + f"/operations/{queued['id']}").json()
    assert result["status"] == "cancelled"
    assert result["result"] is None
