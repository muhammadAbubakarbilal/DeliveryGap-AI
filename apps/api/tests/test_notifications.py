from app.models import Member, Project, User
from app.security import audit


def setup(database):
    with database() as db:
        db.add(Project(id="notification-project", name="ShopFlow", owner_id="admin"))
        db.flush()
        db.add_all(
            [
                Member(project_id="notification-project", user_id="lead", role="lead"),
                Member(project_id="notification-project", user_id="member", role="member"),
                Member(project_id="notification-project", user_id="reviewer", role="reviewer"),
            ]
        )
        db.commit()


def test_notifications_are_durable_scoped_and_can_be_dismissed(client, login, database):
    setup(database)
    assert client.get("/api/v1/notifications").status_code == 401
    with database() as db:
        audit(db, db.get_one(User, "admin"), "user.signup_requested", "pending-user")
        db.commit()

    session = login()
    inbox = client.get("/api/v1/notifications").json()
    assert inbox["unread_count"] == 1
    assert inbox["items"][0]["category"] == "account_request"
    assert inbox["items"][0]["href"] == "/admin/users"
    notification_id = inbox["items"][0]["id"]

    client.headers["x-csrf-token"] = "invalid"
    assert client.post(f"/api/v1/notifications/{notification_id}/read").status_code == 403
    client.headers["x-csrf-token"] = session.json()["csrf_token"]
    assert client.post(f"/api/v1/notifications/{notification_id}/read").status_code == 200
    assert client.get("/api/v1/notifications").json()["unread_count"] == 0
    assert client.post(f"/api/v1/notifications/{notification_id}/unread").status_code == 200
    assert client.get("/api/v1/notifications").json()["unread_count"] == 1

    dismissed = client.post(f"/api/v1/notifications/{notification_id}/dismiss")
    assert dismissed.status_code == 200
    assert dismissed.json()["read_at"] is not None
    assert client.get("/api/v1/notifications").json()["items"] == []
    assert len(client.get("/api/v1/notifications?folder=dismissed").json()["items"]) == 1
    assert client.post(f"/api/v1/notifications/{notification_id}/restore").status_code == 200
    assert len(client.get("/api/v1/notifications").json()["items"]) == 1

    login("lead")
    assert client.get("/api/v1/notifications").json()["items"] == []
    assert client.post(f"/api/v1/notifications/{notification_id}/read").status_code == 404


def test_project_review_notifications_only_reach_current_reviewers(client, login, database):
    setup(database)
    with database() as db:
        audit(
            db,
            db.get_one(User, "member"),
            "requirement.created",
            "requirement-1",
            "notification-project",
        )
        db.commit()

    login("lead")
    lead_inbox = client.get("/api/v1/notifications").json()
    assert lead_inbox["unread_count"] == 1
    assert lead_inbox["items"][0]["category"] == "project_review"
    assert lead_inbox["items"][0]["project_name"] == "ShopFlow"
    assert lead_inbox["items"][0]["href"] == "/projects/notification-project/requirements"

    login("reviewer")
    assert client.get("/api/v1/notifications").json()["items"] == []
    login("outsider")
    assert client.get("/api/v1/notifications").json()["items"] == []


def test_assignment_and_source_failure_notifications_are_actionable(client, login, database):
    setup(database)
    login("lead")
    task = client.post(
        "/api/v1/projects/notification-project/tasks",
        json={"title": "Verify checkout totals", "assigned_to": "member"},
        headers={"Idempotency-Key": "task-assignment"},
    )
    assert task.status_code == 201, task.text

    login("member")
    assigned = client.get("/api/v1/notifications").json()
    assert assigned["unread_count"] == 1
    assert assigned["items"][0]["category"] == "assigned_task"
    assert assigned["items"][0]["message"] == "Verify checkout totals"
    assert assigned["items"][0]["href"] == "/projects/notification-project/tasks"

    with database() as db:
        audit(
            db,
            db.get_one(User, "member"),
            "source.parse_failed",
            "version-1",
            "notification-project",
        )
        db.commit()
    login("lead")
    source_failure = client.get("/api/v1/notifications").json()
    assert source_failure["unread_count"] == 1
    assert source_failure["items"][0]["category"] == "source_failure"
    assert source_failure["items"][0]["href"] == "/projects/notification-project/documents"
