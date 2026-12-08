from fastapi import APIRouter

from app.domains.evaluation import evaluation_annotation_service as service
from app.domains.evaluation.evaluation_annotation_schemas import (
    AnnotationInput,
    AnnotationOut,
    EvaluationReviewContext,
)
from app.security import DB, Auth

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/evaluation-annotations", tags=["AI evaluation review"]
)


@router.get("", response_model=list[AnnotationOut])
def annotations(project_id: str, auth: Auth, db: DB) -> list[AnnotationOut]:
    return [
        AnnotationOut.model_validate(row) for row in service.list_annotations(db, auth, project_id)
    ]


@router.get("/review-context", response_model=EvaluationReviewContext)
def review_context(
    project_id: str, operation_id: str, case_id: str, auth: Auth, db: DB
) -> EvaluationReviewContext:
    return service.review_context(db, auth, project_id, operation_id, case_id)


@router.post("", response_model=AnnotationOut, status_code=201)
def save_annotation(project_id: str, body: AnnotationInput, auth: Auth, db: DB) -> AnnotationOut:
    return AnnotationOut.model_validate(service.save(db, auth, project_id, body))
