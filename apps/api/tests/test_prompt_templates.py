from test_grounded_analysis import authorized_baseline


def test_prompt_template_history_is_seeded_and_lead_managed(client, login, database):
    base, _ = authorized_baseline(client, login, database)
    listed = client.get(base + "/prompt-templates")
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert {"analysis", "request-decomposition", "extraction"} <= {row["name"] for row in rows}
    assert all(len(row["template_sha256"]) == 64 for row in rows)

    created = client.post(
        base + "/prompt-templates",
        json={
            "name": "analysis",
            "version": "analysis-v2-test",
            "purpose": "Test prompt history",
            "template": "Compare evidence exactly.",
            "model_compatibility": ["test-model"],
            "active": True,
            "change_description": "Test-only controlled prompt.",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["active"] is True

    activated = client.post(
        base + f"/prompt-templates/{created.json()['id']}/activate",
    )
    assert activated.status_code == 200, activated.text

    member = client.post(
        base + "/members",
        json={"email": "reviewer@example.com", "role": "reviewer"},
    )
    assert member.status_code == 201, member.text
    login("reviewer")
    assert client.get(base + "/prompt-templates").status_code == 200
    denied = client.post(
        base + "/prompt-templates",
        json={
            "name": "reviewer",
            "version": "v1",
            "purpose": "Denied",
            "template": "Not allowed",
        },
    )
    assert denied.status_code == 403


def test_prompt_template_history_is_isolated_by_project(client, login, database):
    login("admin")
    first = client.post(
        "/api/v1/projects",
        json={"name": "Prompt project A", "description": "A"},
        headers={"Idempotency-Key": "prompt-project-a"},
    )
    assert first.status_code == 201, first.text
    second = client.post(
        "/api/v1/projects",
        json={"name": "Prompt project B", "description": "B"},
        headers={"Idempotency-Key": "prompt-project-b"},
    )
    assert second.status_code == 201, second.text
    first_base = f"/api/v1/projects/{first.json()['id']}"
    second_base = f"/api/v1/projects/{second.json()['id']}"

    created = client.post(
        first_base + "/prompt-templates",
        json={
            "name": "analysis",
            "version": "analysis-project-a-only",
            "purpose": "Project A prompt",
            "template": "Project A evidence only.",
            "model_compatibility": ["test-model"],
        },
    )
    assert created.status_code == 201, created.text

    second_rows = client.get(second_base + "/prompt-templates")
    assert second_rows.status_code == 200, second_rows.text
    assert created.json()["id"] not in {row["id"] for row in second_rows.json()}
    assert all(row["version"] != "analysis-project-a-only" for row in second_rows.json())

    cross_project_activate = client.post(
        second_base + f"/prompt-templates/{created.json()['id']}/activate"
    )
    assert cross_project_activate.status_code == 404
