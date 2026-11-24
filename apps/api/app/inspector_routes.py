from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app import inspector_service
from app.inspector_schemas import InspectorRunOut, RagSearchIn, RagSearchOut
from app.security import DB, Auth

router = APIRouter(prefix="/api/v1/projects/{project_id}/ai-inspector", tags=["AI inspector"])
Page = Annotated[int, Query(ge=1)]


@router.get("", response_model=list[InspectorRunOut])
def inspector_runs(project_id: str, auth: Auth, db: DB, page: Page = 1) -> list[InspectorRunOut]:
    return [
        InspectorRunOut.model_validate(row)
        for row in inspector_service.runs(db, auth, project_id, page)
    ]


@router.post("/rag-search", response_model=RagSearchOut)
def rag_search(project_id: str, body: RagSearchIn, auth: Auth, db: DB) -> RagSearchOut:
    result = inspector_service.live_rag_search(
        db,
        auth,
        project_id,
        body.baseline_id,
        body.query,
        body.top_k,
        body.candidate_limit,
        body.rrf_k,
    )
    return RagSearchOut.model_validate(result)


@router.get("/{operation_id}", response_model=InspectorRunOut)
def inspector_run_detail(project_id: str, operation_id: str, auth: Auth, db: DB) -> InspectorRunOut:
    result = inspector_service.run_detail(db, auth, project_id, operation_id)
    if result is None:
        raise HTTPException(404, "AI operation not found in this project")
    return InspectorRunOut.model_validate(result)
