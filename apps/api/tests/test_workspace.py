from app.integration_models import IntegrationConnection, IntegrationRecord
from app.models import Member, Project
from app.operation_models import Operation
from app.recovery_models import RecoveryPlan
from app.requirement_models import Requirement, RequirementVersion
from app.source_models import Document, DocumentVersion


def test_workspace_counts_and_project_isolation(client, login, database):
    with database() as db:
        for identifier in ("visible", "hidden"):
            db.add(Project(id=identifier, name=identifier, owner_id="admin"))
        db.add(Project(id="archived", name="archived", owner_id="admin", status="archived"))
        db.flush()
        db.add_all(
            [
                Member(project_id="visible", user_id="member", role="member"),
                Member(project_id="archived", user_id="member", role="member"),
            ]
        )
        for identifier in ("visible", "hidden"):
            db.add(Requirement(id=identifier, project_id=identifier, code="R1"))
        db.flush()
        for identifier in ("visible", "hidden"):
            db.add(
                RequirementVersion(
                    id=identifier,
                    project_id=identifier,
                    requirement_id=identifier,
                    title=identifier,
                    content="synthetic",
                    version_number=1,
                    created_by="admin",
                )
            )
        db.commit()
    login("member")
    response = client.get("/api/v1/workspace/overview")
    assert response.status_code == 200
    assert response.json()["project_count"] == 2
    assert response.json()["active_projects"] == 1
    assert response.json()["pending_requirements"] == 1
    assert {item["project_id"] for item in response.json()["attention"]} == {"visible"}
    assert client.get("/api/v1/workspace/overview?project_id=hidden").status_code == 404
    assert client.get("/api/v1/projects/hidden/readiness").status_code == 404
    login("outsider")
    empty_workspace = client.get("/api/v1/workspace/overview").json()
    assert empty_workspace["project_count"] == 0
    assert empty_workspace["active_projects"] == 0


def test_project_readiness_uses_current_versions_and_surfaces_source_and_job_state(
    client, login, database
):
    with database() as db:
        db.add(Project(id="ready", name="Readiness", owner_id="admin"))
        db.flush()
        db.add_all(
            [
                Member(project_id="ready", user_id="admin", role="lead"),
                Member(project_id="ready", user_id="member", role="member"),
                Document(id="doc-ready", project_id="ready", title="Brief", kind="scope"),
                Document(id="doc-failed", project_id="ready", title="Attachment", kind="scope"),
                Requirement(
                    id="current-draft",
                    project_id="ready",
                    code="R1",
                    current_version=2,
                    status="active",
                ),
                Requirement(
                    id="current-rejected",
                    project_id="ready",
                    code="R2",
                    current_version=1,
                    status="active",
                ),
                IntegrationConnection(
                    id="drive-connection",
                    project_id="ready",
                    provider="drive",
                    actor_id="admin",
                    status="connected",
                    generation="generation",
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                DocumentVersion(
                    id="version-ready",
                    project_id="ready",
                    document_id="doc-ready",
                    version_number=1,
                    filename="brief.txt",
                    mime_type="text/plain",
                    sha256="a" * 64,
                    storage_key="ready/brief.txt",
                    byte_size=1,
                    uploaded_by="admin",
                    status="ready",
                ),
                DocumentVersion(
                    id="version-failed",
                    project_id="ready",
                    document_id="doc-failed",
                    version_number=1,
                    filename="attachment.txt",
                    mime_type="text/plain",
                    sha256="b" * 64,
                    storage_key="ready/attachment.txt",
                    byte_size=1,
                    uploaded_by="admin",
                    status="failed",
                ),
                RequirementVersion(
                    id="draft-old",
                    project_id="ready",
                    requirement_id="current-draft",
                    title="Old approved revision",
                    content="Synthetic",
                    version_number=1,
                    status="approved",
                    created_by="admin",
                ),
                RequirementVersion(
                    id="draft-current",
                    project_id="ready",
                    requirement_id="current-draft",
                    title="Current draft",
                    content="Synthetic",
                    version_number=2,
                    status="draft",
                    created_by="admin",
                ),
                RequirementVersion(
                    id="rejected-current",
                    project_id="ready",
                    requirement_id="current-rejected",
                    title="Current rejected revision",
                    content="Synthetic",
                    version_number=1,
                    status="rejected",
                    created_by="admin",
                ),
                IntegrationRecord(
                    id="drive-record",
                    connection_id="drive-connection",
                    project_id="ready",
                    external_id="drive-file",
                    source_url="https://drive.google.com/file/d/drive-file/view",
                    title="Assigned file",
                    selected=True,
                    status="synced",
                ),
                Operation(
                    id="failed-extraction",
                    project_id="ready",
                    actor_id="admin",
                    kind="extraction",
                    status="failed",
                    payload={},
                ),
            ]
        )
        db.commit()
    login("member")
    response = client.get("/api/v1/projects/ready/readiness")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["lead_name"] == "Admin"
    assert body["team_size"] == 2
    assert body["document_count"] == 2
    assert body["ready_documents"] == 1
    assert body["attention_documents"] == 1
    assert body["requirement_count"] == 2
    assert body["approved_requirements"] == 0
    assert body["draft_requirements"] == 1
    assert body["rejected_requirements"] == 1
    assert body["integrations"][0]["assigned"] is True
    assert body["integrations"][0]["synced_sources"] == 1
    assert body["failed_operations"][0]["kind"] == "extraction"


def test_attention_excludes_historical_drafts_and_inactive_requirements(client, login, database):
    with database() as db:
        db.add(Project(id="attention", name="Attention", owner_id="admin"))
        db.flush()
        for identifier, status in (("revised", "active"), ("retired", "superseded")):
            db.add(
                Requirement(
                    id=identifier,
                    project_id="attention",
                    code=identifier,
                    current_version=2,
                    status=status,
                )
            )
        db.flush()
        for identifier in ("revised", "retired"):
            for number in (1, 2):
                db.add(
                    RequirementVersion(
                        id=f"{identifier}-{number}",
                        project_id="attention",
                        requirement_id=identifier,
                        title=identifier,
                        content="Synthetic",
                        version_number=number,
                        created_by="admin",
                        status="approved" if identifier == "revised" and number == 2 else "draft",
                    )
                )
        db.commit()
    login()
    response = client.get("/api/v1/projects/attention/readiness")
    assert response.status_code == 200, response.text
    assert response.json()["workspace"]["pending_requirements"] == 0
    assert response.json()["workspace"]["attention"] == []


def test_recovery_attention_is_project_scoped_and_only_ready_drafts(client, login, database):
    with database() as db:
        for project_id in ("visible", "hidden"):
            db.add(Project(id=project_id, name=project_id, owner_id="admin"))
        db.flush()
        db.add(Member(project_id="visible", user_id="member", role="member"))
        for identifier, project_id, status, generation in (
            ("ready", "visible", "draft", "deterministic"),
            ("working", "visible", "draft", "running"),
            ("failed", "visible", "draft", "failed"),
            ("approved", "visible", "approved", "completed"),
            ("private", "hidden", "draft", "completed"),
        ):
            db.add(
                RecoveryPlan(
                    id=identifier,
                    project_id=project_id,
                    risk_id="synthetic-risk",
                    title=identifier,
                    rationale="Synthetic",
                    created_by="admin",
                    status=status,
                    generation_status=generation,
                )
            )
        db.commit()
    login("member")
    response = client.get("/api/v1/projects/visible/readiness")
    assert response.status_code == 200, response.text
    attention = response.json()["workspace"]["attention"]
    assert [item["id"] for item in attention] == ["ready"]
    assert attention[0]["href"] == "/projects/visible/recovery"
