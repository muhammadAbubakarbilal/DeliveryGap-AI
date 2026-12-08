import json
from decimal import Decimal

import pytest
from app.ai_gateway import GatewayUnavailable
from app.analysis_models import AnalysisRun, Finding, FindingDecision
from app.domains.delivery.delivery_intelligence_models import (
    DeliveryFinding,
    DeliveryFindingDecision,
    DeliveryIntelligenceRun,
)
from app.domains.recovery.recovery_models import RecoveryPlan
from app.requirement_models import BaselineItem
from app.domains.risk.risk_models import ProjectRisk
from app.jobs.operation_jobs import execute_with
from app.planning_models import CommercialAssessment, ImpactReview
from app.scenario_models import ScenarioRun
from sqlalchemy import select
from test_grounded_analysis import authorized_baseline
from test_operations import post


@pytest.mark.parametrize("event", ["cancel", "revoke_consent"])
def test_report_rechecks_terminal_state_and_consent_after_provider(
    client, login, database, monkeypatch, event
):
    from app.models import Project
    from app.operation_models import ReportSnapshot

    base, baseline = authorized_baseline(client, login, database)
    operation = post(client, base + "/reports", {"baseline_id": baseline["id"]}).json()

    class Provider:
        observations = []

        def complete(self, prompt, **kwargs):
            if event == "cancel":
                assert (
                    client.post(base + f"/operations/{operation['id']}/cancel").status_code == 200
                )
            else:
                with database() as db:
                    db.get(Project, base.rsplit("/", 1)[-1]).external_ai_consent = False
                    db.commit()
            records = json.loads(prompt.split("FROZEN PROJECT RECORDS:\n", 1)[1])
            record = next(row for row in records if row["record_type"] == "approved_requirement")
            return json.dumps(
                {
                    "factual_project_status": [
                        {
                            "text": "Approved requirement recorded.",
                            "citations": [
                                {"record_id": record["record_id"], "quote": record["text"][:80]}
                            ],
                        }
                    ],
                    "ai_recommendations": [],
                }
            )

    monkeypatch.setattr(
        "app.domains.reporting.executive_report.get_ai_provider", lambda _: Provider()
    )
    execute_with(database, operation["id"])
    saved = client.get(base + f"/operations/{operation['id']}").json()
    assert saved["status"] == ("cancelled" if event == "cancel" else "failed")
    with database() as db:
        assert (
            db.scalar(select(ReportSnapshot).where(ReportSnapshot.operation_id == operation["id"]))
            is None
        )


@pytest.mark.parametrize("mode", ["valid", "hallucinated_reference", "provider_error"])
def test_executive_report_ai_citations_fallback_history_and_download(
    client, login, database, monkeypatch, mode
):
    base, baseline = authorized_baseline(client, login, database)
    with database() as db:
        requirement_version_id = db.scalar(
            select(BaselineItem.requirement_version_id).where(
                BaselineItem.baseline_id == baseline["id"],
            )
        )
        analysis = AnalysisRun(
            project_id=base.rsplit("/", 1)[-1],
            baseline_id=baseline["id"],
            actor_id="admin",
            input_text="Add refund support.",
            provider="fixture",
        )
        db.add(analysis)
        db.flush()
        finding = Finding(
            project_id=analysis.project_id,
            run_id=analysis.id,
            classification="POTENTIAL_SCOPE_ADDITION",
            summary="Refund support is a proposed scope change.",
            requirement_version_id=requirement_version_id,
            evidence_quote="Checkout accepts USD payments only.",
            input_quote="Add refund support.",
        )
        db.add(finding)
        db.flush()
        risk = ProjectRisk(
            project_id=analysis.project_id,
            baseline_id=baseline["id"],
            fingerprint="a" * 64,
            kind="delivery",
            severity="medium",
            title="Refund coverage risk",
            explanation="No test evidence is recorded for the refund flow.",
            record_ids=[finding.id],
            suggested_action="Add and review a refund test.",
            provenance="deterministic",
        )
        db.add(risk)
        db.flush()
        delivery_run = DeliveryIntelligenceRun(
            project_id=analysis.project_id,
            baseline_id=baseline["id"],
            actor_id="admin",
        )
        db.add(delivery_run)
        db.flush()
        delivery_finding = DeliveryFinding(
            project_id=analysis.project_id,
            run_id=delivery_run.id,
            baseline_id=baseline["id"],
            requirement_version_id=requirement_version_id,
            assessment="MISSING_EVIDENCE",
            explanation="No accepted refund test is linked.",
            missing_evidence="Refund test",
            next_action="Link a reviewed refund test.",
        )
        db.add(delivery_finding)
        db.flush()
        db.add_all(
            [
                FindingDecision(
                    project_id=analysis.project_id,
                    finding_id=finding.id,
                    actor_id="admin",
                    decision="clarification_requested",
                    expected_status="pending",
                ),
                DeliveryFindingDecision(
                    project_id=analysis.project_id,
                    finding_id=delivery_finding.id,
                    actor_id="admin",
                    decision="needs_clarification",
                    expected_revision=1,
                ),
                CommercialAssessment(
                    project_id=analysis.project_id,
                    finding_id=finding.id,
                    estimated_hours=Decimal("3.50"),
                    approved_change_fee=Decimal("525.00"),
                    assumptions="Recorded estimate; approval is not inferred.",
                    actor_id="admin",
                ),
                ScenarioRun(
                    project_id=analysis.project_id,
                    actor_id="admin",
                    scenario_type="schedule",
                    inputs={"change_days": 3},
                    result={"projected_days": 3},
                    provenance="deterministic_simulation",
                    explanation="Assumption-based deterministic scenario.",
                ),
                RecoveryPlan(
                    project_id=analysis.project_id,
                    risk_id=risk.id,
                    title="Refund test recovery",
                    rationale="Investigate and close the evidence gap.",
                    actions=[{"action": "Add refund test"}],
                    status="draft",
                    provenance="deterministic_recommendation",
                    created_by="admin",
                ),
                ImpactReview(
                    project_id=analysis.project_id,
                    finding_id=finding.id,
                    revision=1,
                    notes="Human review requested clarification.",
                    actor_id="admin",
                ),
            ]
        )
        db.commit()

    calls: list[str] = []

    class FakeProvider:
        observations = [{"attempt": 1, "model": "fake-report-model", "status": 200, "usage": None}]
        should_continue = None

        def complete(self, prompt, **kwargs):
            calls.append(prompt)
            assert kwargs["response_schema"]["properties"]["factual_project_status"]
            if mode == "provider_error":
                raise GatewayUnavailable("Synthetic provider unavailable")
            records = json.loads(prompt.split("FROZEN PROJECT RECORDS:\n", 1)[1])
            types = {row["record_type"] for row in records}
            assert {
                "approved_requirement",
                "change_finding",
                "delivery_finding",
                "project_risk",
                "commercial_assessment",
                "scenario_result",
                "recovery_plan",
                "human_review_decision",
            }.issubset(types)
            requirement = next(
                row for row in records if row["record_type"] == "approved_requirement"
            )
            risk_record = next(row for row in records if row["record_type"] == "project_risk")
            return json.dumps(
                {
                    "factual_project_status": [
                        {
                            "text": "The approved scope contains the cited requirement.",
                            "citations": [
                                {
                                    "record_id": (
                                        "hallucinated-id"
                                        if mode == "hallucinated_reference"
                                        else requirement["record_id"]
                                    ),
                                    "quote": requirement["text"][:80],
                                }
                            ],
                        }
                    ],
                    "ai_recommendations": [
                        {
                            "text": "Review the recorded risk and its proposed next action.",
                            "citations": [
                                {
                                    "record_id": risk_record["record_id"],
                                    "quote": risk_record["text"][:80],
                                }
                            ],
                        }
                    ],
                }
            )

    monkeypatch.setattr(
        "app.domains.reporting.executive_report.get_ai_provider",
        lambda _provider: FakeProvider(),
    )
    queued = post(client, base + "/reports", {"baseline_id": baseline["id"]})
    assert queued.status_code == 202, queued.text
    execute_with(database, queued.json()["id"])
    execute_with(database, queued.json()["id"])
    operation = client.get(base + f"/operations/{queued.json()['id']}").json()
    assert operation["status"] == "succeeded"
    expected_mode = "llm" if mode == "valid" else "deterministic_fallback"
    assert operation["result"]["generation_mode"] == expected_mode
    assert len(calls) == 1

    report_id = operation["result"]["report_id"]
    snapshot = client.get(base + f"/reports/{report_id}").json()
    summary = snapshot["executive_summary"]
    assert summary["generation_mode"] == expected_mode
    assert bool(summary.get("warning")) is (mode != "valid")
    assert snapshot["risks"][0]["title"] == "Refund coverage risk"
    assert snapshot["commercial_assessments"][0]["approved_change_fee"] == "525.00"
    assert snapshot["scenarios"][0]["result"]["projected_days"] == 3
    assert snapshot["recovery_plans"][0]["status"] == "draft"
    assert snapshot["human_review_decisions"]
    provenance = summary["generation_provenance"]
    assert provenance["prompt_version"] == "executive-report-v1"
    assert provenance["prompt_sha256"] and provenance["input_sha256"]
    if mode == "valid":
        assert provenance["citations_validated"] is True
        assert summary["factual_project_status"][0]["citations"][0]["record_id"]
        assert summary["ai_recommendations"][0]["text"].startswith("Review")
    else:
        assert provenance["citations_validated"] is False
        assert summary["ai_recommendations"] == []
        assert (
            "deterministic fallback"
            in client.get(base + f"/reports/{report_id}/download?format=md").text
        )
    markdown = client.get(base + f"/reports/{report_id}/download?format=md").text
    assert "## Executive summary" in markdown
    assert "## Project risks" in markdown
    assert "## Commercial assessments" in markdown
    assert "## Scenario results" in markdown
    assert "## Recovery plans" in markdown
    csv_report = client.get(base + f"/reports/{report_id}/download?format=csv").text
    assert "executive_status" in csv_report
    assert ("ai_recommendation" in csv_report) is (mode == "valid")

    history = client.get(base + "/reports").json()
    assert history[0]["id"] == report_id
    assert history[0]["revision"] == 1
    assert history[0]["generation_mode"] == expected_mode
    second = post(client, base + "/reports", {"baseline_id": baseline["id"]}).json()
    execute_with(database, second["id"])
    assert client.get(base + "/reports").json()[0]["revision"] == 2
    assert client.get(base + f"/reports/{report_id}").json() == snapshot
    login("outsider")
    assert client.get(base + "/reports").status_code == 404
    assert client.get(base + f"/reports/{report_id}").status_code == 404
