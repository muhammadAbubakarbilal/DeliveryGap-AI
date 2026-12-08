from app.models import AuditEvent, Member, Project
from sqlalchemy import select


def setup(database):
    with database() as db:
        db.add_all(
            [
                Project(id="p", name="Visible", owner_id="admin"),
                Project(id="q", name="Other", owner_id="admin"),
            ]
        )
        db.flush()
        db.add_all(
            [
                Member(project_id="p", user_id="lead", role="lead"),
                Member(project_id="p", user_id="member", role="member"),
                Member(project_id="p", user_id="reviewer", role="reviewer"),
            ]
        )
        db.commit()


def test_clients_and_project_plan_persist_and_enforce_scope(client, login, database):
    setup(database)
    login()
    owner = client.patch("/api/v1/projects/p/owner", json={"owner_id": "lead", "revision": 1})
    assert owner.status_code == 200, owner.text
    assert client.get("/api/v1/projects/p").json()["owner_id"] == "lead"
    assert (
        client.patch(
            "/api/v1/projects/p/owner", json={"owner_id": "outsider", "revision": 2}
        ).status_code
        == 422
    )
    body = {"name": "Synthetic agency client", "contact_email": "client@example.com"}
    response = client.post("/api/v1/clients", json=body, headers={"Idempotency-Key": "client-1"})
    assert response.status_code == 201, response.text
    customer = response.json()
    assert (
        client.post("/api/v1/clients", json=body, headers={"Idempotency-Key": "client-1"}).json()[
            "id"
        ]
        == customer["id"]
    )
    plan = {
        "client_id": customer["id"],
        "start_date": "2026-10-01",
        "target_date": "2026-11-01",
        "revision": 0,
    }
    assert client.put("/api/v1/projects/p/plan", json=plan).status_code == 200
    assert client.put("/api/v1/projects/p/plan", json=plan).status_code == 409
    login("member")
    assert (
        client.patch(
            "/api/v1/projects/p/owner", json={"owner_id": "member", "revision": 2}
        ).status_code
        == 403
    )
    assert client.get("/api/v1/clients").json()[0]["id"] == customer["id"]
    assert client.get("/api/v1/projects/p/plan").json()["target_date"] == "2026-11-01"
    assert client.put("/api/v1/projects/p/plan", json={**plan, "revision": 1}).status_code == 403
    login("outsider")
    assert client.get("/api/v1/clients").json() == []
    assert client.get("/api/v1/projects/p/plan").status_code == 404


def test_tasks_history_concurrency_dependencies_and_authorization(client, login, database):
    setup(database)
    login()
    milestone = client.post(
        "/api/v1/projects/p/milestones", json={"title": "Launch"}, headers={"Idempotency-Key": "m"}
    ).json()
    login("member")
    body = {
        "title": "Implement checkout",
        "assigned_to": "member",
        "milestone_id": milestone["id"],
        "acceptance_criteria": "USD and EUR checkout",
    }
    task = client.post("/api/v1/projects/p/tasks", json=body, headers={"Idempotency-Key": "t"})
    assert task.status_code == 201, task.text
    row = task.json()
    assert (
        client.post("/api/v1/projects/p/tasks", json=body, headers={"Idempotency-Key": "t"}).json()[
            "id"
        ]
        == row["id"]
    )
    changed = client.put(
        f"/api/v1/projects/p/tasks/{row['id']}",
        json={**body, "revision": 1, "status": "done"},
        headers={"Idempotency-Key": "t2"},
    )
    assert changed.status_code == 200, changed.text
    assert client.get("/api/v1/projects/p/tasks").json()[0]["status"] == "done"
    assert len(client.get(f"/api/v1/projects/p/artifacts/{row['id']}/history").json()) == 2
    assert (
        client.put(
            f"/api/v1/projects/p/tasks/{row['id']}",
            json={**body, "revision": 1},
            headers={"Idempotency-Key": "stale"},
        ).status_code
        == 409
    )
    assert (
        client.put(
            f"/api/v1/projects/p/tasks/{row['id']}",
            json={**body, "revision": 2, "depends_on_id": row["id"]},
            headers={"Idempotency-Key": "cycle"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/projects/p/tasks",
            json={"title": "Bad", "assigned_to": "outsider"},
            headers={"Idempotency-Key": "bad"},
        ).status_code
        == 422
    )
    login("reviewer")
    assert (
        client.post(
            "/api/v1/projects/p/tasks", json={"title": "Bad"}, headers={"Idempotency-Key": "r"}
        ).status_code
        == 403
    )
    login("outsider")
    assert client.get("/api/v1/projects/p/tasks").status_code == 404


def test_only_admin_can_clear_client_assignment(client, login, database):
    setup(database)
    login()
    customer = client.post(
        "/api/v1/clients",
        json={"name": "Protected client"},
        headers={"Idempotency-Key": "protected-client"},
    ).json()
    plan = {"client_id": customer["id"], "budget_amount": "1250.25", "revision": 0}
    assert client.put("/api/v1/projects/p/plan", json=plan).status_code == 200
    login("lead")
    # A lead may edit finances while retaining the administrator's association.
    assert (
        client.put(
            "/api/v1/projects/p/plan", json={**plan, "budget_amount": "1400.50", "revision": 1}
        ).status_code
        == 200
    )
    clear = {"client_id": None, "budget_amount": "1400.50", "revision": 2}
    assert client.put("/api/v1/projects/p/plan", json=clear).status_code == 403
    saved = client.get("/api/v1/projects/p/plan").json()
    assert saved["client_id"] == customer["id"]
    assert saved["revision"] == 2
    login()
    assert client.put("/api/v1/projects/p/plan", json=clear).status_code == 200
    assert client.get("/api/v1/projects/p/plan").json()["client_id"] is None


def test_client_archive_restore_retains_project_associations(client, login, database):
    setup(database)
    login()
    customer = client.post(
        "/api/v1/clients",
        json={"name": "Lifecycle client"},
        headers={"Idempotency-Key": "lifecycle-client"},
    ).json()
    plan = {"client_id": customer["id"], "revision": 0}
    assert client.put("/api/v1/projects/p/plan", json=plan).status_code == 200

    archived = client.post(
        f"/api/v1/clients/{customer['id']}/archive",
        json={"archived": True, "revision": customer["revision"]},
        headers={"Idempotency-Key": "archive-lifecycle-client"},
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["archived"] is True
    assert archived.json()["revision"] == 2
    assert (
        client.post(
            f"/api/v1/clients/{customer['id']}/archive",
            json={"archived": True, "revision": customer["revision"]},
            headers={"Idempotency-Key": "archive-lifecycle-client"},
        ).json()
        == archived.json()
    )
    assert (
        client.post(
            f"/api/v1/clients/{customer['id']}/archive",
            json={"archived": False, "revision": customer["revision"]},
            headers={"Idempotency-Key": "archive-lifecycle-client"},
        ).status_code
        == 409
    )
    assert client.get("/api/v1/clients").json() == []
    assert client.get("/api/v1/clients?status=archived").json()[0]["id"] == customer["id"]
    assert client.get("/api/v1/projects/p/plan").json()["client_id"] == customer["id"]
    assert (
        client.put(
            "/api/v1/projects/p/plan",
            json={"client_id": customer["id"], "revision": 1},
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/v1/projects/q/plan",
            json={"client_id": customer["id"], "revision": 0},
        ).status_code
        == 409
    )

    login("lead")
    assert client.get("/api/v1/clients?status=archived").status_code == 403
    assert (
        client.post(
            f"/api/v1/clients/{customer['id']}/archive",
            json={"archived": False, "revision": 2},
            headers={"Idempotency-Key": "restore-lifecycle-client-forbidden"},
        ).status_code
        == 403
    )
    login()
    restored = client.post(
        f"/api/v1/clients/{customer['id']}/archive",
        json={"archived": False, "revision": 2},
        headers={"Idempotency-Key": "restore-lifecycle-client"},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["archived"] is False
    assert client.get("/api/v1/clients").json()[0]["id"] == customer["id"]
    with database() as db:
        lifecycle_events = set(
            db.scalars(select(AuditEvent.event_type).where(AuditEvent.target_id == customer["id"]))
        )
    assert {"client.archived", "client.restored"} <= lifecycle_events
    second = client.post(
        "/api/v1/clients",
        json={"name": "Lifecycle second client"},
        headers={"Idempotency-Key": "lifecycle-second-client"},
    ).json()
    second_archived = client.post(
        f"/api/v1/clients/{second['id']}/archive",
        json={"archived": True, "revision": second["revision"]},
        headers={"Idempotency-Key": "archive-lifecycle-client"},
    )
    assert second_archived.status_code == 200, second_archived.text
    assert second_archived.json()["id"] == second["id"]


def test_task_and_milestone_archive_restore_is_audited_and_versioned(client, login, database):
    setup(database)
    login()
    base = "/api/v1/projects/p"
    milestone = client.post(
        f"{base}/milestones",
        json={"title": "Lifecycle checkpoint"},
        headers={"Idempotency-Key": "lifecycle-milestone"},
    ).json()
    task = client.post(
        f"{base}/tasks",
        json={"title": "Lifecycle task", "milestone_id": milestone["id"]},
        headers={"Idempotency-Key": "lifecycle-task"},
    ).json()

    archived_task = client.post(
        f"{base}/tasks/{task['id']}/archive",
        json={"archived": True, "revision": task["revision"]},
        headers={"Idempotency-Key": "archive-task"},
    )
    assert archived_task.status_code == 200, archived_task.text
    assert archived_task.json()["archived"] is True
    assert client.get(f"{base}/tasks?view=active").json() == []
    assert client.get(f"{base}/tasks?view=archived").json()[0]["id"] == task["id"]
    assert len(client.get(f"{base}/artifacts/{task['id']}/history").json()) == 2
    assert (
        client.put(
            f"{base}/tasks/{task['id']}",
            json={"title": "Edited archived", "revision": 2},
            headers={"Idempotency-Key": "edit-archived-task"},
        ).status_code
        == 409
    )
    restored_task = client.post(
        f"{base}/tasks/{task['id']}/archive",
        json={"archived": False, "revision": 2},
        headers={"Idempotency-Key": "restore-task"},
    )
    assert restored_task.status_code == 200, restored_task.text
    assert restored_task.json()["revision"] == 3
    assert client.get(f"{base}/tasks?view=active").json()[0]["id"] == task["id"]
    login("reviewer")
    assert (
        client.post(
            f"{base}/tasks/{task['id']}/archive",
            json={"archived": True, "revision": 3},
            headers={"Idempotency-Key": "reviewer-cannot-archive-task"},
        ).status_code
        == 403
    )
    login("outsider")
    assert (
        client.post(
            f"{base}/tasks/{task['id']}/archive",
            json={"archived": True, "revision": 3},
            headers={"Idempotency-Key": "outsider-cannot-archive-task"},
        ).status_code
        == 404
    )

    login()
    archived_milestone = client.post(
        f"{base}/milestones/{milestone['id']}/archive",
        json={"archived": True, "revision": milestone["revision"]},
        headers={"Idempotency-Key": "archive-milestone"},
    )
    assert archived_milestone.status_code == 200, archived_milestone.text
    assert archived_milestone.json()["archived"] is True
    assert client.get(f"{base}/milestones?view=active").json() == []
    assert client.get(f"{base}/milestones?view=archived").json()[0]["id"] == milestone["id"]
    assert (
        client.put(
            f"{base}/milestones/{milestone['id']}",
            json={"title": "Edit archived", "revision": 2},
            headers={"Idempotency-Key": "edit-archived-milestone"},
        ).status_code
        == 409
    )
    restored_milestone = client.post(
        f"{base}/milestones/{milestone['id']}/archive",
        json={"archived": False, "revision": 2},
        headers={"Idempotency-Key": "restore-milestone"},
    )
    assert restored_milestone.status_code == 200, restored_milestone.text
    assert client.get(f"{base}/milestones?view=active").json()[0]["id"] == milestone["id"]
    with database() as db:
        lifecycle_events = set(
            db.scalars(select(AuditEvent.event_type).where(AuditEvent.project_id == "p"))
        )
    assert {
        "task.archived",
        "task.restored",
        "milestone.archived",
        "milestone.restored",
    } <= lifecycle_events


def test_task_names_returns_slim_projection_and_enforces_project_scope(client, login, database):
    """GET /tasks/names returns only id/title/archived/depends_on_id and is project-scoped."""
    setup(database)
    login("lead")

    # Create two tasks
    t1 = client.post(
        "/api/v1/projects/p/tasks",
        json={
            "title": "First task",
            "description": "",
            "status": "todo",
            "priority": "medium",
            "assigned_to": None,
            "milestone_id": None,
            "depends_on_id": None,
            "due_date": None,
            "acceptance_criteria": "",
            "estimated_days": 1,
            "revision": 0,
        },
        headers={"Idempotency-Key": "task-names-t1"},
    )
    assert t1.status_code == 201, t1.text
    t1_id = t1.json()["id"]

    t2 = client.post(
        "/api/v1/projects/p/tasks",
        json={
            "title": "Second task depends on first",
            "description": "",
            "status": "todo",
            "priority": "high",
            "assigned_to": None,
            "milestone_id": None,
            "depends_on_id": t1_id,
            "due_date": None,
            "acceptance_criteria": "",
            "estimated_days": 2,
            "revision": 0,
        },
        headers={"Idempotency-Key": "task-names-t2"},
    )
    assert t2.status_code == 201, t2.text
    t2_id = t2.json()["id"]

    # names endpoint returns only the slim fields
    response = client.get("/api/v1/projects/p/tasks/names")
    assert response.status_code == 200, response.text
    names = response.json()
    ids = {item["id"] for item in names}
    assert t1_id in ids
    assert t2_id in ids

    t1_name = next(item for item in names if item["id"] == t1_id)
    t2_name = next(item for item in names if item["id"] == t2_id)

    # Only the four slim fields should be present
    assert set(t1_name.keys()) == {"id", "title", "archived", "depends_on_id"}
    assert t1_name["title"] == "First task"
    assert t1_name["archived"] is False
    assert t1_name["depends_on_id"] is None

    assert t2_name["depends_on_id"] == t1_id

    # Project isolation: other project returns 404
    assert client.get("/api/v1/projects/q/tasks/names").status_code == 404

    # Reviewer can read names
    login("reviewer")
    assert client.get("/api/v1/projects/p/tasks/names").status_code == 200


def test_readiness_workspace_embed_skips_count_queries(client, login, database):
    """The workspace embed inside ProjectReadiness only contains attention + activity.

    pending_requirements, pending_findings, pending_evidence, project_count,
    projects, assigned_tasks, clients, and upcoming_milestones must all be
    zeroed/empty — the readiness view skips those expensive queries entirely.
    """
    setup(database)
    login("member")
    response = client.get("/api/v1/projects/p/readiness")
    assert response.status_code == 200, response.text
    ws = response.json()["workspace"]
    assert ws["project_count"] == 0
    assert ws["active_projects"] == 0
    assert ws["projects"] == []
    assert ws["assigned_tasks"] == []
    assert ws["clients"] == 0
    assert ws["upcoming_milestones"] == []
    assert ws["pending_requirements"] == 0
    assert ws["pending_findings"] == 0
    assert ws["pending_evidence"] == 0
    # attention and activity lists are present (may be empty for a fresh project)
    assert isinstance(ws["attention"], list)
    assert isinstance(ws["activity"], list)
