from test_operations import baseline, post


def test_scenario_simulation_uses_task_durations_and_dependencies(client, login, database):
    base, _ = baseline(client, login, database)
    first = post(
        client,
        base + "/tasks",
        {"title": "Build", "estimated_days": 3, "status": "in_progress"},
    ).json()
    second = post(
        client,
        base + "/tasks",
        {
            "title": "Verify",
            "estimated_days": 2,
            "depends_on_id": first["id"],
            "status": "todo",
        },
    ).json()
    response = client.post(
        base + "/scenarios",
        json={"scenario_type": "delay_task", "task_id": first["id"], "days": 2},
    )
    assert response.status_code == 201, response.text
    result = response.json()["result"]
    assert result["base_duration_days"] == 5
    assert result["scenario_duration_days"] == 7
    assert result["delta_days"] == 2
    assert response.json()["provenance"] == "deterministic_simulation"
    assert client.get(base + "/scenarios").json()[0]["id"] == response.json()["id"]
    third = post(
        client,
        base + "/tasks",
        {
            "title": "Release",
            "estimated_days": 4,
            "depends_on_id": second["id"],
        },
    ).json()
    removed = client.post(
        base + "/scenarios",
        json={
            "scenario_type": "remove_task",
            "task_id": second["id"],
            "days": 1,
        },
    )
    assert removed.status_code == 201, removed.text
    assert removed.json()["result"]["scenario_duration_days"] == 7
    assert [item["id"] for item in removed.json()["result"]["scenario_critical_path"]] == [
        first["id"],
        third["id"],
    ]


def test_archived_tasks_are_excluded_from_new_scenarios(client, login, database):
    base, _ = baseline(client, login, database)
    archived = post(
        client,
        base + "/tasks",
        {"title": "Archived task", "estimated_days": 9},
    ).json()
    response = client.post(
        base + f"/tasks/{archived['id']}/archive",
        json={"archived": True, "revision": archived["revision"]},
        headers={"Idempotency-Key": "archive-scenario-task"},
    )
    assert response.status_code == 200, response.text
    active = post(
        client,
        base + "/tasks",
        {"title": "Active task", "estimated_days": 2},
    ).json()
    scenario = client.post(
        base + "/scenarios",
        json={"scenario_type": "add_capacity", "days": 1},
    )
    assert scenario.status_code == 201, scenario.text
    assert scenario.json()["result"]["base_duration_days"] == 2
    assert [row["id"] for row in scenario.json()["result"]["base_critical_path"]] == [active["id"]]
