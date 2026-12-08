"""Opt-in single-run real-provider acceptance for synthetic scope analysis."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from app.requirement_models import RequirementVersion
from app.grounded_analysis import run_analysis
from app.domains.recovery.recovery_service import run_recommendation
from test_grounded_analysis import authorized_baseline
from test_operations import post


@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_SCOPE_AI") != "1",
    reason="Requires explicit synthetic live-provider opt-in",
)
def test_live_scope_analysis_is_grounded_and_review_ready(client, login, database):
    base, baseline = authorized_baseline(client, login, database)
    operation_response = post(
        client,
        base + "/analysis-jobs",
        {
            "baseline_id": baseline["id"],
            "input_text": "Add EUR and GBP checkout.",
        },
        "live-scope-acceptance-" + uuid4().hex,
    )
    assert operation_response.status_code == 202, operation_response.text
    operation_id = operation_response.json()["id"]
    run_analysis(database, operation_id)
    operation = client.get(base + f"/operations/{operation_id}").json()
    result = operation["result"] or {}
    report: dict[str, object] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "mode": "single bounded real-provider scope run; synthetic fixture baseline",
        "provider": result.get("provider")
        or (
            result.get("model_metadata", {}).get("provider")
            if isinstance(result.get("model_metadata"), dict)
            else None
        ),
        "operation_id": operation_id,
        "status": operation["status"],
        "failure": result.get("failure"),
        "provider_observations": result.get("provider_observations", []),
        "decomposition": result.get("decomposition", {"segments": []}),
        "stage_timings_ms": result.get("stage_timings_ms", {}),
        "segment_summary": [
            {
                "request_index": item.get("request_index"),
                "status": item.get("status"),
                "candidate_count": item.get("candidate_count"),
                "classification": item.get("classification"),
                "citation_valid": item.get("citation_valid"),
                "validation": item.get("validation"),
            }
            for item in result.get("request_segments", [])
            if isinstance(item, dict)
        ],
        "retrieved_candidate_ids": [
            item.get("id")
            for item in result.get("retrieval_candidates", [])
            if isinstance(item, dict)
        ],
    }

    run: dict[str, object] = {}
    run_id = result.get("run_id")
    if isinstance(run_id, str):
        run_response = client.get(base + f"/analysis/{run_id}")
        if run_response.status_code == 200:
            run = run_response.json()
    findings = run.get("findings", [])
    citation_diagnostics = {
        item.get("request_index"): item
        for item in result.get("diagnostics", [])
        if isinstance(item, dict)
    }
    report["findings"] = [
        {
            "id": finding.get("id"),
            "revision": finding.get("revision"),
            "classification": finding.get("classification"),
            "requirement_version_id": finding.get("requirement_version_id"),
            "citation_valid": citation_diagnostics.get(finding.get("request_index"), {}).get(
                "citation_valid"
            ),
            "review_status": finding.get("review_status"),
            "has_exact_input_quote": bool(finding.get("input_quote")),
            "has_exact_evidence_quote": bool(finding.get("evidence_quote")),
        }
        for finding in findings
        if isinstance(finding, dict)
    ]
    report["run_outcome"] = run.get("outcome")

    artifact = Path("artifacts/evaluation") / f"live-scope-{uuid4().hex}.json"
    artifact.parent.mkdir(parents=True, exist_ok=True)

    def save_report() -> None:
        artifact.write_text(json.dumps(report, indent=2), encoding="utf-8")

    save_report()
    assert operation["status"] == "succeeded", str(artifact)
    assert result.get("outcome") == "completed", str(artifact)
    assert len(findings) == 1, str(artifact)
    finding = findings[0]
    requirement_id = baseline["items"][0]["requirement_version_id"]
    assert requirement_id in report["retrieved_candidate_ids"], str(artifact)
    assert finding["requirement_version_id"] == requirement_id, str(artifact)
    assert citation_diagnostics[finding["request_index"]]["citation_valid"] is True, str(artifact)
    assert finding["review_status"] == "pending", str(artifact)
    assert finding["input_quote"] == "Add EUR and GBP checkout.", str(artifact)
    with database() as db:
        source_quote = db.get_one(RequirementVersion, requirement_id).source_quote
    assert finding["evidence_quote"] == source_quote, str(artifact)
    finding_decision = client.post(
        base + f"/findings/{finding['id']}/decision",
        json={
            "decision": "confirmed",
            "expected_status": "pending",
            "expected_revision": finding["revision"],
        },
    )
    assert finding_decision.status_code == 200, finding_decision.text
    assert finding_decision.json()["review_status"] == "confirmed", str(artifact)
    report["human_finding_approval"] = {
        "decision": "confirmed",
        "review_status": finding_decision.json()["review_status"],
        "revision": finding_decision.json()["revision"],
    }
    save_report()

    risks = client.post(base + "/risks/refresh", json={"baseline_id": baseline["id"]})
    assert risks.status_code == 200, risks.text
    risk = next((item for item in risks.json() if item["status"] == "open"), None)
    assert risk is not None, str(artifact)
    plan_response = post(
        client,
        base + "/recovery",
        {"risk_id": risk["id"]},
        "live-recovery-" + uuid4().hex,
    )
    assert plan_response.status_code == 201, plan_response.text
    generation_id = plan_response.json()["generation_operation_id"]
    run_recommendation(database, generation_id)
    recovery_operation = client.get(base + f"/operations/{generation_id}").json()
    plan = next(
        item
        for item in client.get(base + "/recovery").json()
        if item["id"] == plan_response.json()["id"]
    )
    recovery_report: dict[str, object] = {
        "status": recovery_operation["status"],
        "inference": (recovery_operation.get("result") or {}).get("inference"),
        "provider": (recovery_operation.get("result") or {}).get("provider"),
        "model": (recovery_operation.get("result") or {}).get("model"),
        "provider_observations": (recovery_operation.get("result") or {}).get(
            "provider_observations", []
        ),
        "warning": plan["generation_warning"],
        "generation_status": plan["generation_status"],
        "provenance": plan["provenance"],
        "corrective_action_count": len(
            (plan.get("recommendations") or {}).get("corrective_actions", [])
        ),
        "suggested_task_count": len((plan.get("recommendations") or {}).get("suggested_tasks", [])),
        "clarification_question_count": len(
            (plan.get("recommendations") or {}).get("clarification_questions", [])
        ),
        "draft_client_update_present": bool(
            (plan.get("recommendations") or {}).get("draft_client_update")
        ),
        "missing_information_count": len(
            (plan.get("recommendations") or {}).get("missing_information", [])
        ),
        "approval_status": plan["status"],
    }
    execute = client.post(
        base + f"/recovery/{plan['id']}/execute",
        headers={"Idempotency-Key": "live-recovery-execute-before-approval"},
    )
    recovery_report["execute_before_approval_status"] = execute.status_code
    report["recovery"] = recovery_report
    save_report()
    assert recovery_operation["status"] == "succeeded", str(artifact)
    assert plan["provenance"] == "ai_generated", str(artifact)
    assert plan["generation_status"] == "completed", str(artifact)
    assert execute.status_code == 409, str(artifact)
    approval = client.post(
        base + f"/recovery/{plan['id']}/decision",
        json={"decision": "approve"},
    )
    assert approval.status_code == 200, approval.text
    assert approval.json()["status"] == "approved", str(artifact)
    executions = client.post(
        base + f"/recovery/{plan['id']}/execute",
        headers={"Idempotency-Key": "live-recovery-execute-after-approval"},
    )
    assert executions.status_code == 200, executions.text
    assert len(executions.json()) > 0, str(artifact)
    recovery_report["human_approval"] = approval.json()["status"]
    recovery_report["execution_count"] = len(executions.json())
    recovery_report["post_approval_execute_status"] = executions.status_code
    save_report()
