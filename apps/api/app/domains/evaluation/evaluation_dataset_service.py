"""Project-scoped authoring and freezing for human-reviewed evaluation datasets."""

import hashlib
import json
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis_models import AnalysisRun, Finding
from app.commands import lock_write, remember, replay
from app.domains.evaluation.evaluation_dataset_models import (
    ProjectEvaluationDataset,
    ProjectEvaluationDatasetVersion,
)
from app.domains.evaluation.evaluation_dataset_schemas import (
    ProjectEvaluationCaseCreate,
    ProjectEvaluationDatasetCreate,
    ProjectEvaluationDatasetCreateOut,
    ProjectEvaluationDatasetVersionOut,
)
from app.requirement_models import Baseline, BaselineItem, RequirementVersion
from app.models import new_id
from app.security import Principal, audit, project_access

LABELS = {
    "IN_SCOPE",
    "POTENTIAL_SCOPE_ADDITION",
    "CONFLICT",
    "AMBIGUOUS",
    "INSUFFICIENT_EVIDENCE",
}


def _digest(payload: dict[str, object]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _version_output(version: ProjectEvaluationDatasetVersion) -> dict[str, object]:
    requirements = version.payload.get("requirements", [])
    cases = version.payload.get("cases", [])
    held_out_value = version.payload.get("held_out_of", [])
    requirement_options = (
        [
            {
                "version_id": str(row["code"]),
                "title": str(row.get("title", "Requirement")),
                "quote": str(row["quote"]),
            }
            for row in requirements
            if isinstance(row, dict)
            and isinstance(row.get("code"), str)
            and isinstance(row.get("quote"), str)
        ]
        if isinstance(requirements, list)
        else []
    )
    return {
        "id": version.id,
        "dataset_id": version.dataset_id,
        "revision": version.revision,
        "baseline_id": version.baseline_id,
        "split": str(version.payload.get("split", "development")),
        "family_id": str(version.payload.get("family_id", version.project_id)),
        "held_out_of": (
            [item for item in held_out_value if isinstance(item, str)]
            if isinstance(held_out_value, list)
            else []
        ),
        "status": version.status,
        "sha256": version.sha256,
        "created_at": version.created_at,
        "frozen_at": version.frozen_at,
        "requirement_options": requirement_options,
        "cases": len(cases) if isinstance(cases, list) else 0,
    }


def list_datasets(db: Session, auth: Principal, project_id: str) -> list[dict[str, object]]:
    project_access(db, auth, project_id)
    datasets = list(
        db.scalars(
            select(ProjectEvaluationDataset)
            .where(ProjectEvaluationDataset.project_id == project_id)
            .order_by(ProjectEvaluationDataset.created_at.desc(), ProjectEvaluationDataset.id)
            .limit(100)
        )
    )
    output = []
    for dataset in datasets:
        versions = list(
            db.scalars(
                select(ProjectEvaluationDatasetVersion)
                .where(
                    ProjectEvaluationDatasetVersion.project_id == project_id,
                    ProjectEvaluationDatasetVersion.dataset_id == dataset.id,
                )
                .order_by(ProjectEvaluationDatasetVersion.revision.desc())
                .limit(100)
            )
        )
        output.append(
            {
                "id": dataset.id,
                "name": dataset.name,
                "created_at": dataset.created_at,
                "versions": [_version_output(version) for version in versions],
            }
        )
    return output


def list_case_sources(db: Session, auth: Principal, project_id: str) -> list[dict[str, str]]:
    project_access(db, auth, project_id)
    findings = db.execute(
        select(Finding, AnalysisRun)
        .join(AnalysisRun, AnalysisRun.id == Finding.run_id)
        .where(
            Finding.project_id == project_id,
            AnalysisRun.project_id == project_id,
        )
        .order_by(AnalysisRun.created_at.desc(), Finding.request_index, Finding.id)
        .limit(200)
    )
    sources = []
    for finding, run in findings:
        request_text = finding.input_quote or run.input_text
        if request_text.strip():
            sources.append(
                {
                    "id": finding.id,
                    "request_text": request_text,
                }
            )
    return sources


def create_dataset(
    db: Session,
    auth: Principal,
    project_id: str,
    body: ProjectEvaluationDatasetCreate,
    key: str,
) -> dict[str, object]:
    lock_write(db, auth, project_id, lead=True)
    previous = replay(db, auth, project_id, "evaluation.dataset.create", key, body)
    if previous is not None:
        return previous
    baseline = db.scalar(
        select(Baseline).where(
            Baseline.project_id == project_id,
            Baseline.id == body.baseline_id,
        )
    )
    if baseline is None:
        raise HTTPException(404, "Published project baseline not found")
    if body.split == "test" and project_id in body.held_out_of:
        raise HTTPException(422, "A test dataset cannot reuse its own project family")
    requirement_versions = list(
        db.scalars(
            select(RequirementVersion)
            .join(
                BaselineItem,
                (BaselineItem.project_id == RequirementVersion.project_id)
                & (BaselineItem.requirement_version_id == RequirementVersion.id),
            )
            .where(
                BaselineItem.project_id == project_id,
                BaselineItem.baseline_id == baseline.id,
                RequirementVersion.project_id == project_id,
            )
            .order_by(RequirementVersion.id)
            .limit(500)
        )
    )
    if not requirement_versions:
        raise HTTPException(409, "The selected baseline contains no requirements")
    dataset = ProjectEvaluationDataset(
        project_id=project_id,
        name=body.name,
        created_by=auth.user.id,
    )
    db.add(dataset)
    db.flush()
    payload: dict[str, object] = {
        "dataset_version": f"{dataset.id}:r1",
        "dataset_id": dataset.id,
        "family_id": project_id,
        "project_id": project_id,
        "synthetic": False,
        "split": body.split,
        "held_out_of": body.held_out_of,
        "review_status": "draft",
        "label_origin": "human_reviewer",
        "requirements": [
            {
                "code": version.id,
                "title": version.title,
                "quote": version.source_quote or version.content,
                "span_id": version.source_span_id or version.id,
            }
            for version in requirement_versions
        ],
        "cases": [],
    }
    version = ProjectEvaluationDatasetVersion(
        project_id=project_id,
        dataset_id=dataset.id,
        revision=1,
        baseline_id=baseline.id,
        status="draft",
        payload=payload,
        sha256=_digest(payload),
        created_by=auth.user.id,
    )
    db.add(version)
    db.flush()
    result = ProjectEvaluationDatasetCreateOut.model_validate(
        {
            "id": dataset.id,
            "name": dataset.name,
            "created_at": dataset.created_at,
            "versions": [_version_output(version)],
        }
    )
    remember(db, auth, project_id, "evaluation.dataset.create", key, body, result)
    audit(db, auth.user, "evaluation.dataset_created", dataset.id, project_id)
    db.commit()
    return result.model_dump(mode="json")


def add_case(
    db: Session,
    auth: Principal,
    project_id: str,
    dataset_id: str,
    body: ProjectEvaluationCaseCreate,
    key: str,
) -> dict[str, object]:
    lock_write(db, auth, project_id, lead=True)
    previous = replay(db, auth, project_id, "evaluation.dataset.case:" + dataset_id, key, body)
    if previous is not None:
        return previous
    dataset = db.scalar(
        select(ProjectEvaluationDataset)
        .where(
            ProjectEvaluationDataset.project_id == project_id,
            ProjectEvaluationDataset.id == dataset_id,
        )
        .with_for_update()
    )
    if dataset is None:
        raise HTTPException(404, "Project evaluation dataset not found")
    latest = db.scalar(
        select(ProjectEvaluationDatasetVersion)
        .where(
            ProjectEvaluationDatasetVersion.project_id == project_id,
            ProjectEvaluationDatasetVersion.dataset_id == dataset.id,
        )
        .order_by(ProjectEvaluationDatasetVersion.revision.desc())
        .limit(1)
    )
    if latest is None:
        raise HTTPException(409, "Dataset has no editable version")
    if latest.status == "frozen":
        payload = json.loads(json.dumps(latest.payload))
        revision = latest.revision + 1
        payload["dataset_version"] = f"{dataset.id}:r{revision}"
        payload["review_status"] = "draft"
        prior_cases = payload.get("cases", [])
        if not isinstance(prior_cases, list):
            raise HTTPException(409, "Dataset case data is invalid")
    else:
        payload = json.loads(json.dumps(latest.payload))
        revision = latest.revision
        prior_cases = payload.get("cases", [])
        if not isinstance(prior_cases, list):
            raise HTTPException(409, "Dataset case data is invalid")

    input_text = body.input_text
    if body.source_finding_id:
        finding = db.scalar(
            select(Finding)
            .join(AnalysisRun, AnalysisRun.id == Finding.run_id)
            .where(
                Finding.project_id == project_id,
                Finding.id == body.source_finding_id,
                AnalysisRun.project_id == project_id,
            )
        )
        if finding is None:
            raise HTTPException(404, "Scope finding not found in this project")
        input_text = finding.input_quote or ""
        if not input_text:
            source_run = db.get(AnalysisRun, finding.run_id)
            input_text = source_run.input_text if source_run else ""
        if not input_text.strip():
            raise HTTPException(422, "The selected finding has no saved client request text")
    if body.expected_class not in LABELS:
        raise HTTPException(422, "Unsupported evaluation label")

    version_ids = set(
        db.scalars(
            select(BaselineItem.requirement_version_id).where(
                BaselineItem.project_id == project_id,
                BaselineItem.baseline_id == latest.baseline_id,
            )
        )
    )
    selected_ids = set(body.relevant_requirement_version_ids)
    if not selected_ids.issubset(version_ids):
        raise HTTPException(422, "Relevant requirements must belong to this dataset baseline")
    requirements = payload.get("requirements", [])
    requirement_by_id = (
        {
            str(row.get("code")): row
            for row in requirements
            if isinstance(row, dict) and isinstance(row.get("code"), str)
        }
        if isinstance(requirements, list)
        else {}
    )
    span_by_requirement = {
        version_id: str(requirement_by_id[version_id]["span_id"])
        for version_id in selected_ids
        if version_id in requirement_by_id
    }
    if len(span_by_requirement) != len(selected_ids):
        raise HTTPException(422, "Selected requirement evidence is unavailable in this dataset")

    case = {
        "id": new_id(),
        "input_text": input_text.strip(),
        "expected_class": body.expected_class,
        "review_rationale": body.review_rationale,
        "classification_reviewed": body.classification_reviewed,
        "relevance_reviewed": body.relevance_reviewed,
        "case_tags": body.case_tags,
        "relevant_requirement_version_ids": sorted(selected_ids),
        "gold_evidence_span_ids": sorted(span_by_requirement.values()),
        "review_status": "draft",
        "source_finding_id": body.source_finding_id,
    }
    prior_cases.append(case)
    if len(prior_cases) > 500:
        raise HTTPException(422, "Evaluation datasets are limited to 500 cases")
    payload["cases"] = prior_cases
    if revision == latest.revision:
        latest.payload = payload
        latest.sha256 = _digest(payload)
        version = latest
    else:
        version = ProjectEvaluationDatasetVersion(
            project_id=project_id,
            dataset_id=dataset.id,
            revision=revision,
            baseline_id=latest.baseline_id,
            status="draft",
            payload=payload,
            sha256=_digest(payload),
            created_by=auth.user.id,
        )
        db.add(version)
        db.flush()
    result = ProjectEvaluationDatasetVersionOut.model_validate(_version_output(version))
    remember(
        db,
        auth,
        project_id,
        "evaluation.dataset.case:" + dataset_id,
        key,
        body,
        result,
    )
    audit(
        db,
        auth.user,
        "evaluation.dataset_case_added",
        dataset.id,
        project_id,
        case_id=case["id"],
    )
    db.commit()
    return result.model_dump(mode="json")


def freeze_version(
    db: Session, auth: Principal, project_id: str, dataset_id: str, version_id: str
) -> dict[str, object]:
    lock_write(db, auth, project_id, lead=True)
    dataset = db.scalar(
        select(ProjectEvaluationDataset)
        .where(
            ProjectEvaluationDataset.project_id == project_id,
            ProjectEvaluationDataset.id == dataset_id,
        )
        .with_for_update()
    )
    version = db.scalar(
        select(ProjectEvaluationDatasetVersion)
        .where(
            ProjectEvaluationDatasetVersion.project_id == project_id,
            ProjectEvaluationDatasetVersion.dataset_id == dataset_id,
            ProjectEvaluationDatasetVersion.id == version_id,
        )
        .with_for_update()
    )
    if dataset is None or version is None:
        raise HTTPException(404, "Evaluation dataset version not found")
    if version.status == "frozen":
        return _version_output(version)
    cases = version.payload.get("cases", [])
    if not isinstance(cases, list) or not cases:
        raise HTTPException(409, "Add at least one reviewer-labeled case before freezing")
    split = version.payload.get("split", "development")
    held_out_of = version.payload.get("held_out_of", [])
    family_id = version.payload.get("family_id", project_id)
    if split == "test" and (
        not isinstance(held_out_of, list) or not held_out_of or family_id in held_out_of
    ):
        raise HTTPException(
            409, "A test dataset needs distinct development families before it can be frozen"
        )
    reviewed_at = datetime.now(UTC).isoformat()
    reviewed_cases = []
    for case in cases:
        if (
            not isinstance(case, dict)
            or case.get("expected_class") not in LABELS
            or not isinstance(case.get("review_rationale"), str)
            or len(case["review_rationale"].strip()) < 8
            or case.get("classification_reviewed") is not True
            or case.get("relevance_reviewed") is not True
        ):
            raise HTTPException(
                409,
                "Every case needs an independent classification and relevance review "
                "with rationale",
            )
        reviewed_cases.append(
            {
                **case,
                "review_status": "human_reviewed",
                "review": {
                    "reviewer": auth.user.id,
                    "reviewed_at": reviewed_at,
                    "adjudication": case["expected_class"],
                    "classification_reviewed": True,
                    "relevance_reviewed": True,
                    "rationale_reviewed": True,
                },
            }
        )
    version.payload = {
        **version.payload,
        "cases": reviewed_cases,
        "review_status": "human_reviewed",
        "review": {
            "reviewer": auth.user.id,
            "reviewed_at": reviewed_at,
            "adjudication": f"All {len(cases)} case labels and relevance judgments reviewed.",
        },
    }
    version.sha256 = _digest(version.payload)
    version.status = "frozen"
    version.frozen_at = datetime.now(UTC)
    audit(
        db,
        auth.user,
        "evaluation.dataset_frozen",
        version.id,
        project_id,
        sha256=version.sha256,
    )
    db.commit()
    return _version_output(version)
