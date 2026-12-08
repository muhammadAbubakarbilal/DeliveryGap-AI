"""Opt-in real provider probe through API/worker code; never part of offline CI."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import pytest
from app.ai_gateway import GatewayUnavailable, get_ai_provider
from app.config import get_settings
from app.domains.sources.extraction import run_extraction
from app.domains.sources.source_storage import FilesystemStorage, get_storage
from app.jobs.source_jobs import run_parse
from app.main import app
from test_foundation import create_project


@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_AI") != "1", reason="Explicit synthetic external inference opt-in"
)
def test_live_upload_parse_extract(client, login, database, tmp_path):
    settings = get_settings()
    report = {
        "timestamp": datetime.now(UTC).isoformat(),
        "mode": "live_provider_isolated_api_worker_harness",
        "infrastructure": "SQLite test database, real filesystem originals, in-process worker",
        "provider": settings.ai_provider,
        "completion_model": settings.ai_completion_model,
        "embedding_model": settings.ai_embedding_model,
        "human_review": "pending; approval and publication not automated",
        "steps": {},
    }
    steps = report["steps"]
    storage = FilesystemStorage(tmp_path / "originals")
    app.dependency_overrides[get_storage] = lambda: storage
    try:
        login()
        project = create_project(client, "Synthetic inference verification")
        base = f"/api/v1/projects/{project['id']}"
        assert client.patch(base + "/ai-consent", json={"enabled": True}).status_code == 200
        started = perf_counter()
        upload = client.post(
            base + "/documents?filename=scope.md&title=Synthetic%20scope",
            content=b"Checkout supports USD and EUR.\nEvery refund requires manager approval.\n",
            headers={"Idempotency-Key": str(uuid4()), "content-type": "text/markdown"},
        )
        assert upload.status_code == 201
        source = upload.json()
        run_parse(database, storage, source["job_id"])
        spans = client.get(base + f"/versions/{source['version_id']}/spans").json()["items"]
        steps["upload_parse"] = {
            "span_count": len(spans),
            "elapsed_ms": (perf_counter() - started) * 1000,
        }
        assert spans
        job = client.post(
            base + "/requirements/extract",
            json={"source_version_id": source["version_id"]},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert job.status_code == 202
        started = perf_counter()
        run_extraction(database, job.json()["id"])
        operation = client.get(base + f"/operations/{job.json()['id']}").json()
        steps["extraction"] = {
            "status": operation["status"],
            "error": operation.get("error"),
            "elapsed_ms": (perf_counter() - started) * 1000,
            "result": operation.get("result"),
        }
        report["proposals"] = client.get(base + "/requirements").json()["items"]
        started = perf_counter()
        try:
            vectors = get_ai_provider().embed_many(
                ["Checkout supports USD and EUR."],
                model=settings.ai_embedding_model,
                dimensions=1024,
            )
            steps["embedding_probe"] = {
                "status": "completed",
                "count": len(vectors),
                "dimensions": len(vectors[0]),
            }
        except GatewayUnavailable as exc:
            steps["embedding_probe"] = {"status": "failed", "error": str(exc)}
        steps["embedding_probe"]["elapsed_ms"] = (perf_counter() - started) * 1000
    finally:
        app.dependency_overrides.pop(get_storage, None)
        destination = Path("artifacts/evaluation") / f"live-inference-{uuid4().hex}.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    assert steps["extraction"]["status"] == "succeeded", "See sanitized live verification artifact"
    assert steps["embedding_probe"]["status"] == "completed", (
        "See sanitized live verification artifact"
    )
