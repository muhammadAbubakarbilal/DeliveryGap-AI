from fastapi import APIRouter

from app.security import DB, Auth
from app.workspace_schemas import ProjectReadiness, WorkspaceOverview
from app.workspace_service import overview, project_readiness

router = APIRouter(prefix="/api/v1", tags=["Workspace"])


@router.get("/workspace/overview", response_model=WorkspaceOverview)
def workspace_overview(auth: Auth, db: DB, project_id: str | None = None) -> WorkspaceOverview:
    return overview(db, auth, project_id)


@router.get("/projects/{project_id}/readiness", response_model=ProjectReadiness)
def project_progress(project_id: str, auth: Auth, db: DB) -> ProjectReadiness:
    return project_readiness(db, auth, project_id)
