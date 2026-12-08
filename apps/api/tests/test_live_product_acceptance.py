"""Opt-in bounded synthetic inference, never human approval or production data."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from app import grounded_analysis
from app.assistant_service import run_assistant
from app.grounded_analysis import run_analysis
from app.domains.recovery.recovery_service import run_recommendation
from test_grounded_analysis import authorized_baseline
from test_operations import post


@pytest.mark.skipif(os.environ.get("RUN_LIVE_AI") != "1", reason="Synthetic live opt-in")
def test_live_product_inference(client, login, database, monkeypatch):
    base, baseline = authorized_baseline(client, login, database)
    report = {
        "timestamp": datetime.now(UTC).isoformat(),
        "mode": "isolated synthetic API/worker harness; fixture baseline, no human reviews",
        "stages": {},
    }
    stages = report["stages"]
    original_decompose = grounded_analysis.decompose_request

    def diagnostic_decompose(text, provider, guard, structured_provider=None, diagnostics=None):
        def observed(prompt, schema):
            raw = (
                structured_provider(prompt, schema)
                if structured_provider is not None
                else provider(prompt)
            )
            parsed = grounded_analysis.RequestDecomposition.model_validate_json(raw)
            report["decomposition_diagnostic"] = {
                "source_length": len(text),
                "spans": [
                    {
                        "start": span.start,
                        "end": span.end,
                        "quote_length": len(span.text),
                        "exact_slice": text[span.start : span.end] == span.text,
                        "quote_occurrences": text.count(span.text),
                    }
                    for span in parsed.requests
                ],
            }
            return raw

        spans = original_decompose(
            text,
            provider,
            guard,
            observed if structured_provider is not None else None,
            diagnostics,
        )
        report["validated_decomposition"] = diagnostics or []
        return spans

    monkeypatch.setattr(grounded_analysis, "decompose_request", diagnostic_decompose)
    for kind, route, body, worker in [
        (
            "analysis",
            "/analysis-jobs",
            {"baseline_id": baseline["id"], "input_text": "Add EUR and GBP checkout."},
            run_analysis,
        ),
        (
            "assistant",
            "/assistant",
            {"baseline_id": baseline["id"], "question": "What checkout currency was approved?"},
            run_assistant,
        ),
    ]:
        queued = post(client, base + route, body)
        assert queued.status_code == 202, queued.text
        worker(database, queued.json()["id"])
        saved = client.get(base + "/operations/" + queued.json()["id"]).json()
        stages[kind] = saved
    delivery = post(
        client, base + "/delivery-intelligence/analyze", {"baseline_id": baseline["id"]}
    )
    stages["delivery"] = delivery.json()
    risks = client.post(base + "/risks/refresh", json={"baseline_id": baseline["id"]})
    assert risks.status_code == 200, risks.text
    risk = next((row for row in risks.json() if row["status"] == "open"), None)
    if risk is not None:
        plan_response = post(client, base + "/recovery", {"risk_id": risk["id"]})
        assert plan_response.status_code == 201, plan_response.text
        generation_id = plan_response.json()["generation_operation_id"]
        run_recommendation(database, generation_id)
        stages["recovery"] = {
            "operation": client.get(base + "/operations/" + generation_id).json(),
            "plan": client.get(base + "/recovery").json()[0],
        }
    destination = Path("artifacts/evaluation") / f"live-product-{uuid4().hex}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    assert stages["analysis"]["status"] == "succeeded", str(destination)
    assert stages["assistant"]["status"] == "succeeded", str(destination)
    assert delivery.status_code == 201, delivery.text
    assert stages["delivery"]["provider"] == "ai-assisted", str(destination)
    assert stages.get("recovery", {}).get("plan", {}).get("provenance") == "ai_generated", str(
        destination
    )
