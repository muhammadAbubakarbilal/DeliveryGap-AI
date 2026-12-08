from typing import Literal

from fastapi import APIRouter, Query

from app.domains.workspace.workspace_schemas import (
    AdminDashboard,
    ProjectReadiness,
    WorkspaceOverview,
)
from app.domains.workspace.workspace_service import admin_dashboard, overview, project_readiness
from app.security import DB, Auth, audit

router = APIRouter(prefix="/api/v1", tags=["Workspace"])


@router.get("/workspace/overview", response_model=WorkspaceOverview)
def workspace_overview(
    auth: Auth,
    db: DB,
    project_id: str | None = None,
    view: Literal["dashboard", "approvals", "activity"] = "dashboard",
) -> WorkspaceOverview:
    return overview(db, auth, project_id, view)


@router.get("/admin/dashboard", response_model=AdminDashboard)
def platform_dashboard(
    auth: Auth,
    db: DB,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> AdminDashboard:
    result = admin_dashboard(db, auth, page, page_size)
    audit(
        db,
        auth.user,
        "admin.dashboard_accessed",
        auth.user.id,
        project_count=result.total_projects,
    )
    db.commit()
    return result


@router.get("/projects/{project_id}/readiness", response_model=ProjectReadiness)
def project_progress(project_id: str, auth: Auth, db: DB) -> ProjectReadiness:
    return project_readiness(db, auth, project_id)
