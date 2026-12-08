import hashlib
import json
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.commands import lock_write
from app.domains.evaluation.evaluation_annotation_schemas import (
    AnnotationInput,
    EvaluationReviewContext,
    EvaluationReviewRequirement,
)
from app.domains.evaluation.evaluation_dataset_models import ProjectEvaluationDatasetVersion
from app.domains.evaluation.evaluation_datasets import evaluation_dataset_path
from app.domains.evaluation.evaluation_models import EvaluationReviewerAnnotation
from app.operation_models import Operation
from app.security import Principal, audit, project_access

METHODS = {"lexical", "semantic", "hybrid"}
LABELS = {
    "IN_SCOPE",
    "POTENTIAL_SCOPE_ADDITION",
    "CONFLICT",
    "AMBIGUOUS",
    "INSUFFICIENT_EVIDENCE",
}


def list_annotations(
    db: Session, auth: Principal, project_id: str
) -> list[EvaluationReviewerAnnotation]:
    project_access(db, auth, project_id)
    return list(
        db.scalars(
            select(EvaluationReviewerAnnotation)
            .where(
                EvaluationReviewerAnnotation.project_id == project_id,
                EvaluationReviewerAnnotation.reviewer_id == auth.user.id,
            )
            .order_by(
                EvaluationReviewerAnnotation.created_at.desc(),
                EvaluationReviewerAnnotation.id,
            )
            .limit(500)
        )
    )


def review_context(
    db: Session, auth: Principal, project_id: str, operation_id: str, case_id: str
) -> EvaluationReviewContext:
    project_access(db, auth, project_id)
    operation = db.scalar(
        select(Operation).where(
            Operation.project_id == project_id,
            Operation.id == operation_id,
            Operation.kind == "evaluation",
            Operation.status == "succeeded",
        )
    )
    if operation is None:
        raise HTTPException(404, "Completed evaluation run not found")
    result = operation.result or {}
    saved_cases = result.get("cases")
    prediction = None
    if isinstance(saved_cases, list):
        prediction = next(
            (row for row in saved_cases if isinstance(row, dict) and row.get("case_id") == case_id),
            None,
        )
    if not isinstance(prediction, dict):
        raise HTTPException(404, "Evaluation case not found in this run")

    config = operation.payload.get("config")
    config = config if isinstance(config, dict) else {}
    fixture: dict[str, object] | None = None
    dataset_version_id = config.get("project_dataset_version_id")
    if isinstance(dataset_version_id, str):
        version = db.scalar(
            select(ProjectEvaluationDatasetVersion).where(
                ProjectEvaluationDatasetVersion.project_id == project_id,
                ProjectEvaluationDatasetVersion.id == dataset_version_id,
                ProjectEvaluationDatasetVersion.status == "frozen",
            )
        )
        if version is None or version.sha256 != operation.payload.get("fixture_sha256"):
            raise HTTPException(409, "Frozen evaluation dataset is unavailable or changed")
        fixture = version.payload
    else:
        fixture_id = config.get("fixture_id")
        path = evaluation_dataset_path(fixture_id) if isinstance(fixture_id, str) else None
        dataset = result.get("dataset")
        expected_hash = dataset.get("sha256") if isinstance(dataset, dict) else None
        if path is None or not isinstance(expected_hash, str):
            raise HTTPException(
                409, "Frozen synthetic evaluation dataset is unavailable or changed"
            )
        try:
            raw_fixture = path.read_bytes()
            fixture = json.loads(raw_fixture)
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(409, "Frozen evaluation dataset is invalid") from exc
        if hashlib.sha256(raw_fixture).hexdigest() != expected_hash:
            raise HTTPException(
                409, "Frozen synthetic evaluation dataset is unavailable or changed"
            )

    source_cases = fixture.get("cases") if isinstance(fixture, dict) else None
    source_case = None
    if isinstance(source_cases, list):
        source_case = next(
            (row for row in source_cases if isinstance(row, dict) and row.get("id") == case_id),
            None,
        )
    if not isinstance(source_case, dict):
        raise HTTPException(409, "Evaluation request is missing from its frozen dataset")
    requirements = fixture.get("requirements", [])
    if not isinstance(requirements, list):
        raise HTTPException(409, "Evaluation requirement corpus is invalid")
    options = [
        EvaluationReviewRequirement(
            version_id=str(row["code"]),
            title=str(row.get("title", row["code"])),
            quote=str(row.get("quote", "")),
        )
        for row in requirements
        if isinstance(row, dict) and isinstance(row.get("code"), str)
    ]
    dataset = result.get("dataset")
    dataset = dataset if isinstance(dataset, dict) else {}
    return EvaluationReviewContext(
        operation_id=operation_id,
        case_id=case_id,
        request_text=str(source_case.get("input_text", "")),
        dataset_version=str(dataset.get("version", "unknown")),
        dataset_sha256=str(dataset.get("sha256", "")),
        synthetic=dataset.get("synthetic") is True,
        split=str(dataset.get("split", "unknown")),
        requirements=options,
    )


def save(
    db: Session, auth: Principal, project_id: str, body: AnnotationInput
) -> EvaluationReviewerAnnotation:
    lock_write(db, auth, project_id, allowed_roles={"lead", "reviewer"})
    operation = db.scalar(
        select(Operation).where(
            Operation.id == body.operation_id, Operation.project_id == project_id
        )
    )
    if operation is None or operation.kind != "evaluation":
        raise HTTPException(422, "Evaluation operation must belong to this project")
    if body.label not in LABELS:
        raise HTTPException(422, "Select a supported human classification")
    cases = (operation.result or {}).get("cases", [])
    if not isinstance(cases, list):
        raise HTTPException(422, "Evaluation cases are unavailable")
    case = next(
        (item for item in cases if isinstance(item, dict) and item.get("case_id") == body.case_id),
        None,
    )
    if not isinstance(case, dict):
        raise HTTPException(422, "Choose a case from this evaluation's saved results")
    context = review_context(db, auth, project_id, body.operation_id, body.case_id)
    requirement_ids = {row.version_id for row in context.requirements}
    if set(body.relevant_requirement_version_ids) - requirement_ids:
        raise HTTPException(422, "Relevant requirements must belong to this frozen corpus")
    if len(set(body.relevant_requirement_version_ids)) != len(
        body.relevant_requirement_version_ids
    ):
        raise HTTPException(422, "Relevant requirement IDs must be unique")
    candidate_ids = {
        str(row.get("source_span_id"))
        for rows in (
            (case.get("retrieval_rankings") or {}).values()
            if isinstance(case.get("retrieval_rankings"), dict)
            else [case.get("retrieval_candidates", [])]
        )
        if isinstance(rows, list)
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("source_span_id"), str)
    }
    if set(body.relevant_evidence_span_ids) - candidate_ids:
        raise HTTPException(422, "Reviewed evidence relevance must reference saved candidates")
    if body.stage == "blind":
        if not body.classification_reviewed or not body.retrieval_reviewed:
            raise HTTPException(
                422, "Complete the independent classification and retrieval judgments first"
            )
        if len(body.classification_rationale.strip()) < 8:
            raise HTTPException(422, "Record a rationale for the independent classification")
        if body.grounding_reviewed or body.semantic_support_reviewed_methods:
            raise HTTPException(
                409, "Save the blind classification before reviewing model citations"
            )
        if body.semantic_support_by_method:
            raise HTTPException(422, "Citation judgments belong to the semantic review stage")
    elif not body.semantic_support_reviewed_methods:
        raise HTTPException(422, "Select at least one valid model citation to review")

    row = db.scalar(
        select(EvaluationReviewerAnnotation)
        .where(
            EvaluationReviewerAnnotation.project_id == project_id,
            EvaluationReviewerAnnotation.operation_id == body.operation_id,
            EvaluationReviewerAnnotation.case_id == body.case_id,
            EvaluationReviewerAnnotation.reviewer_id == auth.user.id,
        )
        .with_for_update()
    )
    if row is None:
        if body.stage != "blind":
            raise HTTPException(409, "Complete blind classification before semantic review")
        if body.expected_revision != 0:
            raise HTTPException(409, "Annotation no longer exists")
        row = EvaluationReviewerAnnotation(
            project_id=project_id,
            operation_id=body.operation_id,
            case_id=body.case_id,
            label=body.label,
            classification_reviewed=body.classification_reviewed,
            classification_rationale=body.classification_rationale.strip(),
            relevant_requirement_version_ids=body.relevant_requirement_version_ids,
            grounding_supported=False,
            grounding_reviewed=False,
            semantic_support_by_method={},
            semantic_support_reviewed_methods=[],
            relevant_evidence_span_ids=body.relevant_evidence_span_ids,
            retrieval_reviewed=body.retrieval_reviewed,
            notes=body.notes,
            reviewer_id=auth.user.id,
        )
        db.add(row)
    else:
        if row.revision != body.expected_revision:
            raise HTTPException(409, "Annotation changed; refresh before saving")
        if body.stage == "semantic":
            if not row.classification_reviewed:
                raise HTTPException(409, "Complete blind classification before semantic review")
            if (
                body.label != row.label
                or body.classification_rationale.strip() != row.classification_rationale
                or body.relevant_requirement_version_ids != row.relevant_requirement_version_ids
            ):
                raise HTTPException(409, "Semantic review cannot change the saved blind judgments")
            result = case.get("classification_results")
            result = result if isinstance(result, dict) else {}
            valid_citation_methods = {
                method
                for method, method_result in result.items()
                if method in METHODS
                and isinstance(method_result, dict)
                and method_result.get("citation_valid") is True
            }
            if set(body.semantic_support_reviewed_methods) - valid_citation_methods:
                raise HTTPException(
                    422, "Semantic support can only be reviewed for structurally valid citations"
                )
            if set(body.semantic_support_by_method) != set(body.semantic_support_reviewed_methods):
                raise HTTPException(
                    422, "Provide one semantic-support judgment for each reviewed citation"
                )
            semantic_judgments = {
                str(method): supported
                for method, supported in body.semantic_support_by_method.items()
            }
            row.semantic_support_by_method = {
                **row.semantic_support_by_method,
                **semantic_judgments,
            }
            row.semantic_support_reviewed_methods = sorted(
                set(row.semantic_support_reviewed_methods)
                | set(body.semantic_support_reviewed_methods)
            )
            row.semantic_reviewer_id = auth.user.id
            row.grounding_reviewed = "hybrid" in body.semantic_support_reviewed_methods
            if row.grounding_reviewed:
                row.grounding_supported = semantic_judgments["hybrid"]
        else:
            row.label = body.label
            row.classification_reviewed = body.classification_reviewed
            row.classification_rationale = body.classification_rationale.strip()
            row.relevant_requirement_version_ids = body.relevant_requirement_version_ids
            row.relevant_evidence_span_ids = body.relevant_evidence_span_ids
            row.retrieval_reviewed = body.retrieval_reviewed
            row.grounding_supported = False
            row.grounding_reviewed = False
            row.semantic_support_by_method = {}
            row.semantic_support_reviewed_methods = []
            row.semantic_reviewer_id = None
            row.reviewer_id = auth.user.id
        row.notes = body.notes
        row.revision += 1
        row.created_at = datetime.now(UTC)
    db.flush()
    audit(db, auth.user, "evaluation.annotation_saved", row.id, project_id, case_id=body.case_id)
    db.commit()
    return row
