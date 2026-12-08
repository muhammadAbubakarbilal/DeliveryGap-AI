from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.domains.inspector import inspector_service
from app.domains.inspector.inspector_schemas import InspectorRunOut, RagSearchIn, RagSearchOut
from app.security import DB, Auth

router = APIRouter(prefix="/api/v1/projects/{project_id}/ai-inspector", tags=["AI inspector"])
Page = Annotated[int, Query(ge=1)]


class ClaimFeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_index: int = Field(ge=0)
    reviewer_verdict: str = Field(
        pattern="^(correct|incorrect|partially_correct|unable_to_assess)$"
    )
    rationale: str | None = Field(default=None, max_length=500)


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


class AdaptiveRagSearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline_id: str
    query: str = Field(min_length=1, max_length=20000)
    top_k: int = Field(default=5, ge=1, le=20)
    candidate_limit: int = Field(default=40, ge=5, le=40)
    rrf_k: int = Field(default=60, ge=10, le=100)
    enable_adaptive: bool = Field(default=True)


@router.post("/adaptive-rag-search")
def adaptive_rag_search(
    project_id: str, body: AdaptiveRagSearchIn, auth: Auth, db: DB
) -> dict:
    return inspector_service.adaptive_rag_search(
        db,
        auth,
        project_id,
        body.baseline_id,
        body.query,
        body.top_k,
        body.candidate_limit,
        body.rrf_k,
        enable_adaptive=body.enable_adaptive,
    )


@router.get("/findings/{finding_id}/claims")
def get_claim_verification(
    project_id: str, finding_id: str, auth: Auth, db: DB
) -> dict:
    result = inspector_service.get_claim_verification(db, auth, project_id, finding_id)
    if result is None:
        raise HTTPException(404, "No claim verification found for this finding")
    return result


@router.post("/findings/{finding_id}/claims/feedback")
def submit_claim_feedback(
    project_id: str, finding_id: str, body: ClaimFeedbackIn, auth: Auth, db: DB
) -> dict:
    return inspector_service.submit_claim_feedback(
        db,
        auth,
        project_id,
        finding_id,
        body.claim_index,
        body.reviewer_verdict,
        body.rationale,
    )


@router.get("/{operation_id}", response_model=InspectorRunOut)
def inspector_run_detail(project_id: str, operation_id: str, auth: Auth, db: DB) -> InspectorRunOut:
    result = inspector_service.run_detail(db, auth, project_id, operation_id)
    if result is None:
        raise HTTPException(404, "AI operation not found in this project")
    return InspectorRunOut.model_validate(result)
