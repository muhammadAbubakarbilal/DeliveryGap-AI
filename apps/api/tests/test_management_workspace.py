from uuid import uuid4

import pytest
from app.config import get_settings
from app.models import Project
from app.planning_models import Client, ProjectPlan


@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def create_project(client, name):
    response = client.post(
        "/api/v1/projects",
        json={"name": name, "description": ""},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_portfolio_dashboard_is_admin_scoped_and_filters_project_lifecycle(
    client, login, database, monkeypatch
):
    monkeypatch.setenv("PORTFOLIO_ADMIN_EMAILS", "admin@example.com")
    get_settings.cache_clear()
    login()
    active = create_project(client, "Dashboard active")
    completed = create_project(client, "Dashboard completed")
    client_id = str(uuid4())
    with database() as db:
        db.get_one(Project, completed["id"]).status = "completed"
        db.add(
            Client(
                id=client_id,
                name="Dashboard client",
                created_by="admin",
                request_key=str(uuid4()),
                request_hash="a" * 64,
            )
        )
        db.add(ProjectPlan(project_id=completed["id"], client_id=client_id))
        db.commit()

    all_projects = client.get("/api/v1/management/dashboard")
    assert all_projects.status_code == 200, all_projects.text
    assert all_projects.json()["total_projects"] == 2
    assert all_projects.json()["metrics"]["active_projects"] == 1
    assert {row["id"] for row in all_projects.json()["projects"]} == {
        active["id"],
        completed["id"],
    }

    completed_only = client.get("/api/v1/management/dashboard?status=completed")
    assert completed_only.status_code == 200, completed_only.text
    assert completed_only.json()["total_projects"] == 1
    assert completed_only.json()["metrics"]["active_projects"] == 0
    assert completed_only.json()["projects"][0]["id"] == completed["id"]

    selected = client.get(f"/api/v1/management/dashboard?project_id={active['id']}&page_size=1")
    assert selected.status_code == 200, selected.text
    assert selected.json()["total_projects"] == 1
    assert selected.json()["projects"][0]["id"] == active["id"]

    page_one = client.get("/api/v1/management/dashboard?page=1&page_size=1")
    page_two = client.get("/api/v1/management/dashboard?page=2&page_size=1")
    assert page_one.status_code == page_two.status_code == 200
    options = page_one.json()["filter_options"]
    assert options == page_two.json()["filter_options"]
    assert {row["id"] for row in options["projects"]} == {active["id"], completed["id"]}
    assert options["leads"] == [{"id": "admin", "name": "Admin"}]
    assert options["members"] == [{"id": "admin", "name": "Admin"}]
    assert options["clients"] == [{"id": client_id, "name": "Dashboard client"}]


def test_portfolio_dashboard_denies_non_allowlisted_administrators(client, login, monkeypatch):
    monkeypatch.setenv("PORTFOLIO_ADMIN_EMAILS", "")
    get_settings.cache_clear()
    login()
    assert client.get("/api/v1/management/dashboard").status_code == 403
