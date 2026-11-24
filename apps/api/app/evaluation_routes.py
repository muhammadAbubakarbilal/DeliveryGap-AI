import hashlib
import json

from fastapi import APIRouter
from sqlalchemy import select

from app.config import get_settings
from app.evaluation_dataset_models import ProjectEvaluationDatasetVersion
from app.evaluation_datasets import evaluation_datasets
from app.evaluation_schemas import EvaluationCatalog, EvaluationCreate, EvaluationDataset
from app.evaluation_service import enqueue_evaluation
from app.evidence_routes import Key
from app.grounded_analysis import RETRIEVAL_CANDIDATE_LIMIT, RETRIEVAL_TOP_K, RRF_K
from app.operation_schemas import OperationOut
from app.security import DB, Auth, project_access

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["AI evaluation"])


@router.get("/evaluation-catalog", response_model=EvaluationCatalog)
def evaluation_catalog(project_id: str, auth: Auth, db: DB) -> EvaluationCatalog:
    project_access(db, auth, project_id)
    datasets = []
    for path in evaluation_datasets():
        identifier = path.stem
        raw = path.read_bytes()
        fixture = json.loads(raw)
        datasets.append(
            EvaluationDataset(
                id=identifier,
                sha256=hashlib.sha256(raw).hexdigest(),
                review_status=fixture["review_status"],
                split=fixture["split"],
                cases=len(fixture["cases"]),
                family_id=str(fixture.get("family_id", identifier)),
                held_out_of=fixture.get("held_out_of", fixture.get("development_families", [])),
            )
        )
    for version in db.scalars(
        select(ProjectEvaluationDatasetVersion)
        .where(
            ProjectEvaluationDatasetVersion.project_id == project_id,
            ProjectEvaluationDatasetVersion.status == "frozen",
        )
        .order_by(ProjectEvaluationDatasetVersion.created_at.desc())
        .limit(100)
    ):
        payload = version.payload
        cases = payload.get("cases", [])
        held_out_value = payload.get("held_out_of", [])
        datasets.append(
            EvaluationDataset(
                id=f"project-{version.dataset_id}-r{version.revision}",
                sha256=version.sha256,
                review_status=str(payload.get("review_status", "unknown")),
                split=str(payload.get("split", "development")),
                cases=len(cases) if isinstance(cases, list) else 0,
                family_id=str(payload.get("family_id", project_id)),
                kind="project",
                held_out_of=(
                    [item for item in held_out_value if isinstance(item, str)]
                    if isinstance(held_out_value, list)
                    else []
                ),
                project_dataset_version_id=version.id,
            )
        )
    settings = get_settings()
    return EvaluationCatalog(
        datasets=datasets,
        provider=settings.ai_provider,
        completion_models=[settings.ai_completion_model],
        embedding_model=settings.ai_embedding_model,
        prompt_versions=["analysis-v1"],
        candidate_limit=RETRIEVAL_CANDIDATE_LIMIT,
        top_k=RETRIEVAL_TOP_K,
        rrf_k=RRF_K,
    )


@router.post("/evaluation-jobs", response_model=OperationOut, status_code=202)
def queue_evaluation(
    project_id: str, body: EvaluationCreate, auth: Auth, db: DB, idempotency_key: Key
) -> OperationOut:
    return enqueue_evaluation(db, auth, project_id, body, idempotency_key)
