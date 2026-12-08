from app.analysis_models import AnalysisRun, Finding
from app.domains.integrations.integration_models import IntegrationConnection, IntegrationRecord
from app.requirement_models import (
    Baseline,
    BaselineItem,
    Requirement,
    RequirementVersion,
)
from app.evidence_models import ArtifactLink, DeliveryArtifact
from app.models import AuditEvent, Member, Project
from sqlalchemy import event


def test_workspace_activity_and_approval_views_only_load_requested_data(client, login, database):
    with database() as db:
        db.add_all(
            [
                Project(id="visible", name="Visible", owner_id="admin"),
                Project(id="hidden", name="Hidden", owner_id="admin"),
            ]
        )
        db.flush()
        db.add(Member(project_id="visible", user_id="member", role="lead"))
        for project_id in ("visible", "hidden"):
            db.add(Requirement(id=project_id, project_id=project_id, code="R1"))
            db.add(
                AuditEvent(
                    id=f"event-{project_id}",
                    actor_id="member",
                    project_id=project_id,
                    event_type="requirement.created",
                    target_id=project_id,
                )
            )
        db.flush()
        for project_id in ("visible", "hidden"):
            db.add(
                RequirementVersion(
                    id=f"draft-{project_id}",
                    project_id=project_id,
                    requirement_id=project_id,
                    title=f"{project_id} draft",
                    content="Synthetic",
                    version_number=1,
                    created_by="admin",
                )
            )
        db.commit()

    login("member")
    engine = database.kw["bind"]
    query_counts = []

    def count_query(*_):
        query_counts[-1] += 1

    event.listen(engine, "before_cursor_execute", count_query)
    try:
        query_counts.append(0)
        activity = client.get("/api/v1/workspace/overview?view=activity")
        query_counts.append(0)
        approvals = client.get("/api/v1/workspace/overview?view=approvals")
    finally:
        event.remove(engine, "before_cursor_execute", count_query)

    assert activity.status_code == approvals.status_code == 200
    activity_body = activity.json()
    assert activity_body["projects"] == []
    assert activity_body["attention"] == []
    assert [row["project_id"] for row in activity_body["activity"]] == ["visible"]
    approval_body = approvals.json()
    assert approval_body["activity"] == []
    assert {row["project_id"] for row in approval_body["attention"]} == {"visible"}
    assert query_counts[0] <= 3
    assert query_counts[1] <= 6


def test_project_readiness_query_count_is_bounded_with_two_integrations(client, login, database):
    with database() as db:
        db.add(Project(id="ready", name="Ready", owner_id="admin"))
        db.flush()
        db.add(Member(project_id="ready", user_id="member", role="member"))
        connections = [
            IntegrationConnection(
                id=f"{provider}-connection",
                project_id="ready",
                provider=provider,
                actor_id="admin",
                status="connected",
                generation=f"{provider}-generation",
                binding_generation=f"{provider}-binding",
            )
            for provider in ("jira", "drive")
        ]
        db.add_all(connections)
        db.flush()
        db.add_all(
            [
                IntegrationRecord(
                    id=f"{provider}-record",
                    connection_id=f"{provider}-connection",
                    project_id="ready",
                    external_id=f"{provider}-issue",
                    binding_generation=f"{provider}-binding",
                    source_url=f"https://example.test/{provider}",
                    title=f"{provider} record",
                    status="synced",
                )
                for provider in ("jira", "drive")
            ]
        )
        db.commit()

    login("member")
    engine = database.kw["bind"]
    query_count = [0]

    def count_query(*_):
        query_count[0] += 1

    event.listen(engine, "before_cursor_execute", count_query)
    try:
        response = client.get("/api/v1/projects/ready/readiness")
    finally:
        event.remove(engine, "before_cursor_execute", count_query)

    assert response.status_code == 200
    assert {row["selected_sources"] for row in response.json()["integrations"]} == {1}
    assert query_count[0] <= 16


def test_requirement_page_query_count_does_not_scale_with_row_count(client, login, database):
    with database() as db:
        db.add(Project(id="requirements", name="Requirements", owner_id="admin"))
        db.flush()
        db.add(Member(project_id="requirements", user_id="member", role="member"))
        for index in range(5):
            requirement_id = f"requirement-{index}"
            db.add(
                Requirement(
                    id=requirement_id,
                    project_id="requirements",
                    code=f"R{index}",
                )
            )
            db.flush()
            db.add(
                RequirementVersion(
                    id=f"version-{index}",
                    project_id="requirements",
                    requirement_id=requirement_id,
                    title=f"Requirement {index}",
                    content="Synthetic",
                    version_number=1,
                    created_by="admin",
                )
            )
        db.commit()

    login("member")
    engine = database.kw["bind"]
    query_count = [0]

    def count_query(*_):
        query_count[0] += 1

    event.listen(engine, "before_cursor_execute", count_query)
    try:
        response = client.get("/api/v1/projects/requirements/requirements")
    finally:
        event.remove(engine, "before_cursor_execute", count_query)

    assert response.status_code == 200
    assert len(response.json()["items"]) == 5
    assert query_count[0] <= 8


def test_project_summary_uses_one_authorized_query(client, login, database):
    with database() as db:
        db.add(Project(id="summary", name="Summary", owner_id="admin"))
        db.flush()
        db.add_all(
            [
                Member(project_id="summary", user_id="admin", role="lead"),
                Member(project_id="summary", user_id="member", role="member"),
            ]
        )
        db.commit()

    login("member")
    engine = database.kw["bind"]
    query_count = [0]

    def count_query(*_):
        query_count[0] += 1

    event.listen(engine, "before_cursor_execute", count_query)
    try:
        response = client.get("/api/v1/projects/summary")
    finally:
        event.remove(engine, "before_cursor_execute", count_query)

    assert response.status_code == 200
    assert response.json()["role"] == "member"
    assert response.json()["member_count"] == 2
    assert query_count[0] <= 2


def test_project_progress_aggregate_counts_match_report_rules_in_bounded_queries(
    client, login, database
):
    with database() as db:
        db.add(Project(id="progress", name="Progress", owner_id="admin"))
        db.flush()
        db.add(Member(project_id="progress", user_id="member", role="member"))
        db.add(
            Baseline(
                id="baseline",
                project_id="progress",
                number=1,
                published_by="admin",
            )
        )
        baseline_items = []
        for index in range(2):
            requirement_id = f"req-{index}"
            version_id = f"version-{index}"
            db.add(
                Requirement(
                    id=requirement_id,
                    project_id="progress",
                    code=f"R{index}",
                )
            )
            db.flush()
            db.add(
                RequirementVersion(
                    id=version_id,
                    project_id="progress",
                    requirement_id=requirement_id,
                    title=f"Requirement {index}",
                    content="Synthetic",
                    version_number=1,
                    created_by="admin",
                )
            )
            baseline_items.append(
                BaselineItem(
                    project_id="progress",
                    baseline_id="baseline",
                    requirement_version_id=version_id,
                    requirement_code=f"R{index}",
                )
            )
        db.flush()
        db.add_all(baseline_items)
        db.add_all(
            [
                DeliveryArtifact(
                    id="current-artifact",
                    project_id="progress",
                    kind="manual",
                    external_id="current",
                    title="Current evidence",
                    revision=2,
                ),
                DeliveryArtifact(
                    id="stale-artifact",
                    project_id="progress",
                    kind="manual",
                    external_id="stale",
                    title="Stale evidence",
                    revision=2,
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                ArtifactLink(
                    id="accepted-link",
                    project_id="progress",
                    requirement_version_id="version-0",
                    artifact_id="current-artifact",
                    review_status="accepted",
                    artifact_revision=2,
                ),
                ArtifactLink(
                    id="stale-link",
                    project_id="progress",
                    requirement_version_id="version-1",
                    artifact_id="stale-artifact",
                    review_status="accepted",
                    artifact_revision=1,
                ),
            ]
        )
        db.add(
            AnalysisRun(
                id="analysis",
                project_id="progress",
                baseline_id="baseline",
                actor_id="admin",
                input_text="Synthetic request",
            )
        )
        db.flush()
        db.add(
            Finding(
                id="pending-finding",
                project_id="progress",
                run_id="analysis",
                classification="CONFLICT",
                summary="Synthetic pending proposal",
                review_status="pending",
            )
        )
        db.commit()

    login("member")
    engine = database.kw["bind"]
    query_count = [0]

    def count_query(*_):
        query_count[0] += 1

    event.listen(engine, "before_cursor_execute", count_query)
    try:
        response = client.get(
            "/api/v1/projects/progress/overview?baseline_id=baseline"
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_query)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "baseline_id": "baseline",
        "requirements": 2,
        "accepted_current_evidence": 1,
        "missing_current_evidence": 1,
        "stale_links": 1,
        "pending_findings": 1,
    }
    assert query_count[0] <= 4
