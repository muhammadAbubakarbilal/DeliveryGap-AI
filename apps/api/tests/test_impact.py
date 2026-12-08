from app.jobs.operation_jobs import execute_with
from test_operations import baseline, post


def test_impact_is_advisory_versioned_and_reports_freeze_tasks(client, login, database):
    base, saved = baseline(client, login, database)
    run = post(
        client,
        base + "/analysis",
        {"baseline_id": saved["id"], "input_text": "Add EUR and GBP checkout."},
    ).json()
    finding = run["findings"][0]
    task = post(
        client,
        base + "/tasks",
        {"title": "Checkout", "status": "todo", "acceptance_criteria": "USD checkout"},
    ).json()
    linked = post(
        client,
        base + "/traceability/links",
        {
            "artifact_id": task["id"],
            "requirement_version_id": finding["requirement_version_id"],
            "accept": True,
            "expected_artifact_revision": 1,
        },
    )
    assert linked.status_code == 201, linked.text
    path = base + f"/findings/{finding['id']}/impact"
    impact = client.get(path)
    assert impact.status_code == 200, impact.text
    assert impact.json()["tasks"][0]["id"] == task["id"]
    plan = client.put(
        base + "/plan",
        json={
            "budget_amount": "10000.00",
            "internal_hourly_cost": "40.00",
            "billing_hourly_rate": "100.00",
            "approved_change_fees": "0.00",
            "revision": 0,
        },
    )
    assert plan.status_code == 200, plan.text
    commercial_path = base + f"/findings/{finding['id']}/commercial-impact"
    missing = client.get(commercial_path)
    assert missing.status_code == 200
    assert "estimated_hours" in missing.json()["missing_inputs"]
    commercial = post(
        client,
        commercial_path,
        {
            "estimated_hours": "10.00",
            "approved_change_fee": "1500.00",
            "assumptions": "Team estimate recorded during review.",
            "expected_revision": 0,
        },
        "commercial-review",
    )
    assert commercial.status_code == 201, commercial.text
    assert float(commercial.json()["cost_exposure"]) == 400
    assert float(commercial.json()["billable_exposure"]) == 1000
    assert float(commercial.json()["margin_impact"]) == 1100
    first = post(
        client,
        path,
        {"notes": "Synthetic manager estimate: discuss scope first.", "expected_revision": 0},
        "review",
    )
    assert first.status_code == 201, first.text
    assert (
        post(
            client,
            path,
            {"notes": "Synthetic manager estimate: discuss scope first.", "expected_revision": 0},
            "review",
        ).json()["id"]
        == first.json()["id"]
    )
    assert post(client, path, {"notes": "Stale", "expected_revision": 0}).status_code == 409
    assert len(client.get(path).json()["history"]) == 1
    report = post(client, base + "/reports", {"baseline_id": saved["id"]}).json()
    execute_with(database, report["id"])
    from app.operation_models import ReportSnapshot
    from sqlalchemy import select

    with database() as db:
        snapshot = db.scalar(
            select(ReportSnapshot).where(ReportSnapshot.operation_id == report["id"])
        )
        assert snapshot.payload["tasks"][0]["status"] == "todo"
    client.put(
        base + f"/tasks/{task['id']}",
        json={"title": "Checkout", "status": "done", "revision": 1},
        headers={"Idempotency-Key": "update"},
    )
    assert (
        client.get(path).json()["tasks"] == []
    )  # The accepted link now references an older revision.
    with database() as db:
        snapshot = db.scalar(
            select(ReportSnapshot).where(ReportSnapshot.operation_id == report["id"])
        )
        assert snapshot.payload["tasks"][0]["status"] == "todo"
    login("outsider")
    assert client.get(path).status_code == 404
