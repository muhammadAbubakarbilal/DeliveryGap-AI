"""CLI transport fixtures verify orchestration only, never real model success."""

import json
import sys

import httpx

from scripts import verify_live_workflow


def test_extract_command_preserves_evidence_and_stops_for_human(tmp_path, monkeypatch):
    requests = []

    def respond(request):
        requests.append(request.url.path)
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(200, json={"csrf_token": "fixture-csrf"})
        if request.url.path.endswith("/documents"):
            return httpx.Response(201, json={"version_id": "v1", "job_id": "parse1"})
        if request.url.path.endswith("/spans"):
            return httpx.Response(200, json={"items": [{"id": "span1"}]})
        if request.url.path.endswith("/extract"):
            return httpx.Response(202, json={"id": "extract1"})
        return httpx.Response(200, json={"status": "succeeded", "result": {"drafts_created": 2}})

    real_client = httpx.Client
    monkeypatch.setattr(
        verify_live_workflow.httpx,
        "Client",
        lambda **kwargs: real_client(**kwargs, transport=httpx.MockTransport(respond)),
    )
    monkeypatch.setattr(verify_live_workflow.getpass, "getpass", lambda _: "fixture-password")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "verify",
            "--stage",
            "extract",
            "--project-id",
            "p",
            "--email",
            "reviewer@example.com",
            "--send-synthetic-data",
        ],
    )
    monkeypatch.chdir(tmp_path)
    assert verify_live_workflow.main() == 0
    assert verify_live_workflow.main() == 0
    artifacts = list((tmp_path / "artifacts/evaluation").glob("workflow-*.json"))
    assert len(artifacts) == 2
    assert not any("approve" in path or "decision" in path for path in requests)
    for path in artifacts:
        report = json.loads(path.read_text())
        assert report["human_review"] == "not_performed_by_this_command"
        assert "fixture-password" not in path.read_text()
