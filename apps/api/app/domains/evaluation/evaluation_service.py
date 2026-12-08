"""Project-scoped synthetic and human-labeled evaluation jobs."""

import hashlib
import json
from datetime import timedelta
from time import perf_counter
from typing import Any, cast

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai_gateway import GatewayUnavailable, get_ai_provider
from app.commands import lock_write, remember, replay
from app.config import get_settings
from app.domains.evaluation.evaluation import EvaluationStopped, evaluate_fixture
from app.domains.evaluation.evaluation_dataset_models import ProjectEvaluationDatasetVersion
from app.domains.evaluation.evaluation_datasets import evaluation_dataset_path
from app.domains.evaluation.evaluation_schemas import EvaluationCreate
from app.grounded_analysis import (
    EMBEDDING_DIMENSIONS,
    PROMPT,
    QUERY_INSTRUCTION,
    REPRESENTATION_VERSION,
    RETRIEVAL_CANDIDATE_LIMIT,
    RETRIEVAL_TOP_K,
    RRF_K,
)
from app.models import Member, Project, User, new_id, now
from app.operation_models import Operation
from app.operation_schemas import OperationOut
from app.security import Principal, audit, aware


def enqueue_evaluation(
    db: Session, auth: Principal, project_id: str, body: EvaluationCreate, key: str
) -> OperationOut:
    lock_write(db, auth, project_id, lead=True)
    project = db.get(Project, project_id)
    if project is None or not project.external_ai_consent:
        raise HTTPException(409, "A project lead must enable external AI processing first")
    project_dataset = None
    fixture_path = None
    if body.fixture_id:
        fixture_path = evaluation_dataset_path(body.fixture_id)
        if fixture_path is None:
            raise HTTPException(422, "Select a published synthetic evaluation dataset")
    else:
        project_dataset = db.scalar(
            select(ProjectEvaluationDatasetVersion).where(
                ProjectEvaluationDatasetVersion.project_id == project_id,
                ProjectEvaluationDatasetVersion.id == body.project_dataset_version_id,
                ProjectEvaluationDatasetVersion.status == "frozen",
            )
        )
        if project_dataset is None:
            raise HTTPException(422, "Select a frozen evaluation dataset from this project")
    previous = replay(db, auth, project_id, "evaluation.synthetic", key, body)
    if previous is not None:
        return OperationOut.model_validate(previous)

    settings = get_settings()
    if body.completion_model not in (None, settings.ai_completion_model):
        raise HTTPException(422, "Select the configured completion model")
    if fixture_path is not None:
        dataset_sha256 = hashlib.sha256(fixture_path.read_bytes()).hexdigest()
    elif project_dataset is not None:
        dataset_sha256 = project_dataset.sha256
    else:
        raise HTTPException(422, "Select an available frozen evaluation dataset")
    config: dict[str, object] = {
        "fixture_id": body.fixture_id,
        "project_dataset_version_id": body.project_dataset_version_id,
        "provider": settings.ai_provider,
        "completion_model": settings.ai_completion_model,
        "embedding_model": settings.ai_embedding_model,
        "embedding_dimensions": EMBEDDING_DIMENSIONS,
        "prompt_version": "analysis-v1",
        "prompt_sha256": hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(),
        "retrieval_methods": ["lexical", "semantic", "hybrid"],
        "retrieval_top_k": RETRIEVAL_TOP_K,
        "lexical_candidate_limit": body.candidate_limit,
        "semantic_candidate_limit": body.candidate_limit,
        "reciprocal_rank_fusion_k": body.rrf_k,
        "classification_retrieval_method": body.classification_method,
        "retrieval_only": body.retrieval_only,
        "external_data": (
            "synthetic_fixture_only" if body.fixture_id else "authorized_project_dataset"
        ),
        "representation_version": REPRESENTATION_VERSION,
        "query_instruction": QUERY_INSTRUCTION,
    }
    config_sha256 = hashlib.sha256(
        json.dumps(config, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    payload = {
        "prompt_template": PROMPT,
        "fixture_sha256": dataset_sha256,
        "config": config,
        "config_sha256": config_sha256,
        "confirmed_synthetic_provider_send": body.confirm_synthetic_provider_send is True,
    }
    operation = Operation(
        project_id=project_id,
        actor_id=auth.user.id,
        kind="evaluation",
        status="queued",
        payload=payload,
    )
    db.add(operation)
    db.flush()
    result = OperationOut.model_validate(operation)
    remember(db, auth, project_id, "evaluation.synthetic", key, body, result)
    audit(db, auth.user, "evaluation.queued", operation.id, project_id)
    db.commit()
    return result


def _evaluation_actor_permitted(db: Session, operation: Operation) -> bool:
    from app.domains.integrations.integration_access import retrieval_available

    if not retrieval_available(db, operation.project_id):
        return False
    actor = db.get(User, operation.actor_id)
    project = db.get(Project, operation.project_id)
    membership = db.get(Member, (operation.project_id, operation.actor_id))
    config = operation.payload.get("config")
    config = config if isinstance(config, dict) else {}
    data_type = config.get("external_data")
    data_confirmed = (
        operation.payload.get("confirmed_synthetic_provider_send") is True
        if data_type == "synthetic_fixture_only"
        else isinstance(config.get("project_dataset_version_id"), str)
    )
    return bool(
        actor
        and actor.is_active
        and project
        and project.status == "active"
        and project.external_ai_consent
        and (actor.is_admin or (membership and membership.role == "lead"))
        and data_confirmed
    )


def run_evaluation(factory: sessionmaker[Session], operation_id: str) -> None:
    started = perf_counter()
    with factory() as db:
        initial = db.get(Operation, operation_id)
        if initial is None or initial.kind != "evaluation":
            return
        db.scalar(select(Project).where(Project.id == initial.project_id).with_for_update())
        operation = db.scalar(
            select(Operation)
            .where(Operation.id == operation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if operation is None or operation.status != "queued":
            return
        frozen = cast(dict[str, object], operation.payload["config"])
        dataset_version_id = frozen.get("project_dataset_version_id")
        project_dataset = (
            db.scalar(
                select(ProjectEvaluationDatasetVersion).where(
                    ProjectEvaluationDatasetVersion.project_id == initial.project_id,
                    ProjectEvaluationDatasetVersion.id == dataset_version_id,
                    ProjectEvaluationDatasetVersion.status == "frozen",
                )
            )
            if isinstance(dataset_version_id, str)
            else None
        )
        fixture = (
            evaluation_dataset_path(str(frozen["fixture_id"]))
            if isinstance(frozen.get("fixture_id"), str)
            else None
        )
        expected = {
            "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
            "representation_version": REPRESENTATION_VERSION,
            "query_instruction": QUERY_INSTRUCTION,
            "embedding_dimensions": EMBEDDING_DIMENSIONS,
            "retrieval_top_k": RETRIEVAL_TOP_K,
        }
        project_version_selected = isinstance(dataset_version_id, str)
        dataset_invalid = (
            project_dataset is None
            or project_dataset.status != "frozen"
            or project_dataset.sha256 != operation.payload.get("fixture_sha256")
            if project_version_selected
            else fixture is None
            or hashlib.sha256(fixture.read_bytes()).hexdigest()
            != operation.payload.get("fixture_sha256")
        )
        if any(frozen.get(key) != value for key, value in expected.items()) or dataset_invalid:
            operation.status, operation.error = (
                "failed",
                "Queued evaluation configuration or dataset changed; enqueue a new job",
            )
            db.commit()
            return
        if not _evaluation_actor_permitted(db, operation) or operation.attempts >= 3:
            operation.status = "failed"
            operation.error = "Project consent, lead access, or evaluation attempts are unavailable"
            db.commit()
            return
        operation.status = "running"
        operation.attempts += 1
        operation.fence = new_id()
        operation.lease_until = now() + timedelta(seconds=2700)
        fence = operation.fence
        config = cast(dict[str, object], operation.payload["config"])
        project_id = operation.project_id
        db.commit()

    fixture_path = (
        evaluation_dataset_path(str(config["fixture_id"]))
        if isinstance(config.get("fixture_id"), str)
        else None
    )
    project_dataset_version_id = config.get("project_dataset_version_id")
    if project_dataset_version_id:
        with factory() as db:
            dataset_version = db.scalar(
                select(ProjectEvaluationDatasetVersion).where(
                    ProjectEvaluationDatasetVersion.project_id == project_id,
                    ProjectEvaluationDatasetVersion.id == project_dataset_version_id,
                    ProjectEvaluationDatasetVersion.status == "frozen",
                )
            )
            fixture_data = (
                dataset_version.payload
                if dataset_version
                and dataset_version.sha256 == operation.payload.get("fixture_sha256")
                else None
            )
    else:
        fixture_data = None
    if fixture_path is None and fixture_data is None:
        with factory() as db:
            operation = db.get(Operation, operation_id)
            if operation is not None and operation.fence == fence:
                operation.status = "failed"
                operation.error = "Frozen evaluation dataset is no longer available"
                db.commit()
        return
    provider_name = str(config["provider"])
    embedding_model = str(config["embedding_model"])
    completion_model = str(config["completion_model"])

    def can_continue() -> bool:
        with factory() as db:
            operation = db.get(Operation, operation_id)
            return bool(
                operation
                and operation.kind == "evaluation"
                and operation.status == "running"
                and operation.fence == fence
                and operation.lease_until
                and aware(operation.lease_until) > now()
                and _evaluation_actor_permitted(db, operation)
            )

    failure_diagnostic: dict[str, object] | None = None
    provider = get_ai_provider(provider_name)
    try:
        if hasattr(provider, "should_continue"):
            provider.should_continue = can_continue

        def selected_embedder(inputs: list[str]) -> list[list[float]]:
            return provider.embed_many(
                inputs,
                model=embedding_model,
                dimensions=EMBEDDING_DIMENSIONS,
            )

        def selected_completion(prompt: str) -> str:
            return provider.complete(prompt, model=completion_model, max_tokens=4000)

        def selected_structured_completion(prompt: str, schema: dict[str, object]) -> str:
            return provider.complete(
                prompt,
                model=completion_model,
                max_tokens=1024,
                response_schema=schema,
            )

        evaluation_options: dict[str, Any] = {}
        if config["lexical_candidate_limit"] != RETRIEVAL_CANDIDATE_LIMIT:
            evaluation_options["candidate_limit"] = int(str(config["lexical_candidate_limit"]))
        if config["reciprocal_rank_fusion_k"] != RRF_K:
            evaluation_options["rrf_k"] = int(str(config["reciprocal_rank_fusion_k"]))
        if config.get("retrieval_only"):
            evaluation_options["retrieval_only"] = True
        if config.get("classification_retrieval_method", "hybrid") != "hybrid":
            evaluation_options["classification_method"] = config["classification_retrieval_method"]
        report = evaluate_fixture(
            fixture_path,
            selected_embedder,
            selected_completion,
            embedding_model,
            completion_model,
            provider_name,
            can_continue,
            **evaluation_options,
            fixture_data=fixture_data,
            structured_provider=selected_structured_completion,
        )
        report["provider_observations"] = getattr(provider, "observations", [])
        report["measured_cost"] = None
    except EvaluationStopped:
        return
    except GatewayUnavailable as exc:
        failure = str(exc)
        failure_diagnostic = exc.diagnostic()
        report = None
    except (OSError, ValueError, ValidationError, TypeError):
        failure = "Evaluation fixture or model output was invalid; no quality result was saved"
        report = None

    with factory() as db:
        initial = db.get_one(Operation, operation_id)
        db.scalar(select(Project).where(Project.id == initial.project_id).with_for_update())
        operation = db.scalar(
            select(Operation)
            .where(Operation.id == operation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if (
            operation is None
            or operation.status != "running"
            or operation.fence != fence
            or not operation.lease_until
            or aware(operation.lease_until) <= now()
        ):
            return
        if not _evaluation_actor_permitted(db, operation):
            operation.status = "failed"
            operation.error = "Project consent or lead access was revoked during evaluation"
        elif report is None:
            operation.status = "failed"
            operation.error = failure
            operation.result = {
                "failure": failure_diagnostic,
                "provider_observations": getattr(provider, "observations", []),
                "config_sha256": operation.payload["config_sha256"],
                "processing_time_ms": round((perf_counter() - started) * 1000, 3),
            }
        else:
            report["operation_config_sha256"] = operation.payload["config_sha256"]
            report["processing_time_ms"] = round((perf_counter() - started) * 1000, 3)
            operation.result = report
            operation.status = "succeeded"
            actor = db.get_one(User, operation.actor_id)
            audit(db, actor, "evaluation.completed", operation.id, project_id)
        operation.fence = None
        operation.lease_until = None
        db.commit()
