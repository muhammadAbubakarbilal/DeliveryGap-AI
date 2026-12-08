from fastapi import APIRouter

from app.domains.integrations import github_service
from app.domains.integrations.github_schemas import (
    GitHubConfigure,
    GitHubConnectionOut,
    GitHubSyncIn,
    GitHubSyncOut,
)
from app.security import DB, Auth

router = APIRouter(prefix="/api/v1/projects/{project_id}/github", tags=["GitHub evidence"])


@router.get("", response_model=GitHubConnectionOut | None)
def get_connection(project_id: str, auth: Auth, db: DB) -> GitHubConnectionOut | None:
    row = github_service.connection(db, auth, project_id)
    return GitHubConnectionOut.model_validate(row) if row else None


@router.post("", response_model=GitHubConnectionOut)
def configure(project_id: str, body: GitHubConfigure, auth: Auth, db: DB) -> GitHubConnectionOut:
    return GitHubConnectionOut.model_validate(github_service.configure(db, auth, project_id, body))


@router.post("/sync", response_model=GitHubSyncOut)
def sync(project_id: str, body: GitHubSyncIn, auth: Auth, db: DB) -> GitHubSyncOut:
    row, count, errors = github_service.sync(db, auth, project_id, body)
    return GitHubSyncOut(
        connection=GitHubConnectionOut.model_validate(row), synced=count, errors=errors
    )
