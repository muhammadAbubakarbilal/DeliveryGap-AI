import json
from uuid import uuid4

from app.domains.sources.extraction import run_extraction
from app.domains.sources.source_storage import FilesystemStorage, get_storage
from app.grounded_analysis import run_analysis
from app.main import app
from app.operation_models import Operation
from test_foundation import create_project
from test_grounded_analysis import fixed_embeddings, provider_output

from scripts import local_worker


def test_upload_parse_extract_review_publish_and_analyze_persisted_scope(
    client, login, database, monkeypatch, tmp_path
):
    login()
    project = create_project(client, name="Synthetic document-to-scope regression")
    base = f"/api/v1/projects/{project['id']}"
    storage = FilesystemStorage(tmp_path / "objects")
    monkeypatch.setitem(app.dependency_overrides, get_storage, lambda: storage)
    monkeypatch.setattr(local_worker, "enqueue_due_jira_syncs", lambda *_args, **_kwargs: None)

    content = b"Checkout supports USD payments only.\n"
    uploaded_response = client.post(
        base + "/documents?filename=scope.md&title=Approved%20scope&kind=scope",
        content=content,
        headers={
            "Idempotency-Key": str(uuid4()),
            "content-type": "text/markdown",
        },
    )
    assert uploaded_response.status_code == 201, uploaded_response.text
    uploaded = uploaded_response.json()
    queued_job = client.get(f"{base}/versions/{uploaded['version_id']}/job")
    assert queued_job.status_code == 200
    assert queued_job.json()["status"] == "queued"

    assert (
        local_worker.process_once(database, lambda: storage, project_id=project["id"]) == 1
    )
    completed_job = client.get(f"{base}/versions/{uploaded['version_id']}/job")
    assert completed_job.json()["status"] == "succeeded"
    document = client.get(f"{base}/documents/{uploaded['document_id']}").json()
    version = next(item for item in document["versions"] if item["id"] == uploaded["version_id"])
    assert version["status"] == "ready"
    spans = client.get(f"{base}/versions/{uploaded['version_id']}/spans").json()["items"]
    assert len(spans) == 1
    span = spans[0]
    assert span["text"] == content.decode()

    consent = client.patch(base + "/ai-consent", json={"enabled": True})
    assert consent.status_code == 200, consent.text
    extraction = client.post(
        base + "/requirements/extract",
        json={"source_version_id": uploaded["version_id"]},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert extraction.status_code == 202, extraction.text

    def extraction_provider(prompt: str) -> str:
        passages = json.loads(prompt.split("SOURCE PASSAGES:\n", 1)[1])
        assert passages == [{"id": span["id"], "text": span["text"]}]
        return json.dumps(
            {
                "requirements": [
                    {
                        "title": "Checkout currency",
                        "content": "Checkout supports USD payments only.",
                        "span_id": span["id"],
                        "quote": "Checkout supports USD payments only.",
                        "kind": "functional",
                        "acceptance_criteria": "Checkout supports USD payments only.",
                    }
                ]
            }
        )

    def execute_test_operation(factory, operation_id: str) -> None:
        with factory() as db:
            kind = db.get_one(Operation, operation_id).kind
        if kind == "extraction":
            run_extraction(factory, operation_id, extraction_provider)
        elif kind == "analysis":
            run_analysis(factory, operation_id, provider_output, fixed_embeddings)
        else:
            raise AssertionError(f"Unexpected operation kind: {kind}")

    monkeypatch.setattr(local_worker, "execute_with", execute_test_operation)
    assert (
        local_worker.process_once(database, lambda: storage, project_id=project["id"]) == 1
    )
    extraction_result = client.get(
        f"{base}/operations/{extraction.json()['id']}"
    ).json()
    assert extraction_result["status"] == "succeeded"
    assert extraction_result["result"]["drafts_created"] == 1
    requirements = client.get(base + "/requirements").json()
    assert requirements["total"] == 1
    requirement = requirements["items"][0]
    draft = requirement["versions"][0]
    assert draft["status"] == "draft"
    assert draft["source_version_id"] == uploaded["version_id"]
    assert draft["source_span_id"] == span["id"]
    assert draft["source_quote"] == "Checkout supports USD payments only."

    approval = client.post(
        f"{base}/requirements/{requirement['id']}/approve",
        json={"expected_version": draft["version_number"]},
    )
    assert approval.status_code == 200, approval.text
    approved = approval.json()["versions"][0]
    assert approved["status"] == "approved"
    assert approved["source_version_id"] == uploaded["version_id"]
    assert approved["source_span_id"] == span["id"]

    baseline_response = client.post(
        base + "/baselines",
        json={"requirement_version_ids": [approved["id"]]},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert baseline_response.status_code == 201, baseline_response.text
    baseline = baseline_response.json()
    reopened_baseline = client.get(f"{base}/baselines/{baseline['id']}")
    assert reopened_baseline.status_code == 200
    assert reopened_baseline.json()["items"][0]["requirement_version_id"] == approved["id"]

    citations = client.get(f"{base}/baselines/{baseline['id']}/citations")
    assert citations.status_code == 200
    assert [citation["requirement_version_id"] for citation in citations.json()] == [approved["id"]]

    analysis = client.post(
        base + "/analysis-jobs",
        json={"baseline_id": baseline["id"], "input_text": "Add EUR and GBP checkout."},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert analysis.status_code == 202, analysis.text
    assert (
        local_worker.process_once(database, lambda: storage, project_id=project["id"]) == 1
    )
    analysis_result = client.get(f"{base}/operations/{analysis.json()['id']}").json()
    assert analysis_result["status"] == "succeeded"
    saved_run = client.get(f"{base}/analysis/{analysis_result['result']['run_id']}")
    assert saved_run.status_code == 200
    finding = saved_run.json()["findings"][0]
    assert saved_run.json()["baseline_id"] == baseline["id"]
    assert finding["requirement_version_id"] == approved["id"]
    assert finding["evidence_quote"] == "Checkout supports USD payments only."
    assert finding["review_status"] == "pending"
    decision = client.post(
        f"{base}/findings/{finding['id']}/decision",
        json={
            "decision": "confirmed",
            "expected_status": finding["review_status"],
            "expected_revision": finding["revision"],
        },
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["review_status"] == "confirmed"
