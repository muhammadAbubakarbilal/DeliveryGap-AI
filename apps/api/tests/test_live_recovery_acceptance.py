"""Independent synthetic probe so scope-provider outages cannot hide recovery diagnostics."""

import json
import os
from pathlib import Path
from uuid import uuid4

import pytest
from app.domains.recovery.recovery_service import run_recommendation
from test_grounded_analysis import authorized_baseline
from test_operations import post


@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_RECOVERY_AI") != "1",
    reason="Explicit synthetic recovery inference opt-in",
)
def test_live_recovery_preserves_validation_and_approval(client, login, database):
    base, baseline = authorized_baseline(client, login, database)
    response = client.post(base + "/risks/refresh", json={"baseline_id": baseline["id"]})
    assert response.status_code == 200
    plan = post(client, base + "/recovery", {"risk_id": response.json()[0]["id"]}).json()
    run_recommendation(database, plan["generation_operation_id"])
    operation = client.get(base + "/operations/" + plan["generation_operation_id"]).json()
    saved = client.get(base + "/recovery").json()[0]
    execute = post(client, base + f"/recovery/{plan['id']}/execute", {})
    report = {
        "mode": "isolated SQLite synthetic recovery; no external communication",
        "status": operation["status"],
        "metadata": operation["result"],
        "generation_status": saved["generation_status"],
        "provenance": saved["provenance"],
        "approval_status": saved["status"],
        "execute_before_approval_status": execute.status_code,
        "task_count": len(client.get(base + "/tasks").json()),
    }
    target = Path("artifacts/evaluation") / f"live-recovery-{uuid4().hex}.json"
    target.write_text(json.dumps(report, indent=2), encoding="utf-8")
    assert execute.status_code == 409, str(target)
    assert report["task_count"] == 0, str(target)
    assert saved["provenance"] == "ai_generated", str(target)
    assert saved["generation_status"] == "completed", str(target)
