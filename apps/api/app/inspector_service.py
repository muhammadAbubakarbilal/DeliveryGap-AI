"""Authorized, sanitized inspection of persisted AI operation provenance and live RAG search."""

import time
from typing import Any

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.analysis_models import Finding
from app.delivery_intelligence_models import DeliveryFinding, DeliveryIntelligenceRun
from app.models import Project, new_id, now
from app.operation_models import Operation
from app.recovery_models import RecoveryPlan
from app.requirement_models import (
    Baseline,
    BaselineItem,
    Requirement,
    RequirementVersion,
)
from app.security import Principal, project_access
from app.source_models import Document, DocumentChunk, DocumentVersion, SourceSpan


def live_rag_search(
    db: Session,
    auth: Principal,
    project_id: str,
    baseline_id: str,
    query: str,
    top_k: int,
    candidate_limit: int,
    rrf_k: int,
) -> dict[str, object]:
    project_access(db, auth, project_id)
    project = db.get(Project, project_id)
    if project is None or not project.external_ai_consent:
        raise HTTPException(409, "A project lead must enable external AI processing first")
    baseline = db.scalar(
        select(Baseline).where(
            Baseline.id == baseline_id,
            Baseline.project_id == project_id,
            Baseline.status == "published",
        )
    )
    if baseline is None:
        raise HTTPException(404, "Published baseline not found")

    rows = list(
        db.execute(
            select(RequirementVersion, Requirement.code)
            .join(Requirement, Requirement.id == RequirementVersion.requirement_id)
            .join(
                BaselineItem,
                BaselineItem.requirement_version_id == RequirementVersion.id,
            )
            .where(
                BaselineItem.baseline_id == baseline.id,
                BaselineItem.project_id == project_id,
                RequirementVersion.project_id == project_id,
                RequirementVersion.status == "approved",
            )
            .order_by(RequirementVersion.id)
        )
    )
    if not rows:
        raise HTTPException(422, "The baseline has no approved requirement versions")

    from app.ai_gateway import get_ai_provider
    from app.config import get_settings
    from app.grounded_analysis import (
        EMBEDDING_DIMENSIONS,
        REPRESENTATION_VERSION,
        rank_candidates,
        retrieval_text,
        tokens,
    )

    settings = get_settings()
    gateway = get_ai_provider(settings.ai_provider)
    documents = [
        {
            "id": version.id,
            "code": code,
            "title": version.title,
            "content": version.content[:1200],
            "source_quote": (version.source_quote or "")[:1200],
            "source_span_id": version.source_span_id or "",
            "text": retrieval_text(
                {
                    "title": version.title,
                    "content": version.content,
                    "source_quote": version.source_quote or "",
                }
            ),
        }
        for version, code in rows
    ]
    started = time.perf_counter()
    normalized_query = " ".join(tokens(query))
    query_vector = gateway.embed_many(
        [query],
        model=settings.ai_embedding_model,
        dimensions=EMBEDDING_DIMENSIONS,
    )[0]
    document_vectors = gateway.embed_many(
        [retrieval_text(document) for document in documents],
        model=settings.ai_embedding_model,
        dimensions=EMBEDDING_DIMENSIONS,
    )
    document_embeddings = {
        document["id"]: vector for document, vector in zip(documents, document_vectors, strict=True)
    }
    rankings = rank_candidates(
        documents,
        normalized_query,
        query_vector,
        document_embeddings,
        candidate_limit=candidate_limit,
        rrf_k=rrf_k,
    )
    retrieval_latency_ms = round((time.perf_counter() - started) * 1000, 3)

    source_ids = {
        str(candidate["source_span_id"])
        for candidate in rankings["hybrid"]
        if candidate.get("source_span_id")
    }
    source_rows = list(
        db.execute(
            select(SourceSpan, DocumentVersion, Document)
            .join(
                DocumentVersion,
                (DocumentVersion.project_id == SourceSpan.project_id)
                & (DocumentVersion.id == SourceSpan.version_id),
            )
            .join(
                Document,
                and_(
                    Document.project_id == DocumentVersion.project_id,
                    Document.id == DocumentVersion.document_id,
                ),
            )
            .where(
                SourceSpan.project_id == project_id,
                SourceSpan.id.in_(source_ids),
            )
        )
    )
    source_by_span = {span.id: (span, version, document) for span, version, document in source_rows}
    chunk_rows = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.project_id == project_id,
                DocumentChunk.span_id.in_(source_ids),
            )
            .order_by(DocumentChunk.ordinal)
        )
    )
    chunks = [
        {
            "chunk_id": chunk.id,
            "span_id": chunk.span_id,
            "document_id": source_by_span[chunk.span_id][2].id,
            "document_version_id": source_by_span[chunk.span_id][1].id,
            "document_title": source_by_span[chunk.span_id][2].title,
            "filename": source_by_span[chunk.span_id][1].filename,
            "locator": source_by_span[chunk.span_id][0].locator,
            "char_start": chunk.char_start,
            "char_end": chunk.char_end,
            "text": chunk.text,
        }
        for chunk in chunk_rows
        if chunk.span_id in source_by_span
    ]

    def candidate(row: dict[str, object]) -> dict[str, object]:
        span_id = str(row.get("source_span_id") or "")
        source = source_by_span.get(span_id)
        return {
            "requirement_version_id": str(row["id"]),
            "requirement_code": str(row["code"]),
            "title": str(row["title"]),
            "source_span_id": span_id or None,
            "source_document_id": source[2].id if source else None,
            "source_document_version_id": source[1].id if source else None,
            "source_document_title": source[2].title if source else None,
            "filename": source[1].filename if source else None,
            "locator": source[0].locator if source else None,
            "bm25_score": row.get("bm25_score"),
            "cosine_similarity": row.get("cosine_similarity"),
            "lexical_rank": row.get("lexical_rank"),
            "semantic_rank": row.get("semantic_rank"),
            "rrf_score": row.get("rrf_score"),
            "fused_rank": row.get("fused_rank"),
        }

    ranking_output = {method: [candidate(row) for row in rows] for method, rows in rankings.items()}
    selected = [candidate(row) for row in rankings["hybrid"][:top_k]]
    selected_ids = {row["requirement_version_id"] for row in selected}
    excluded = [candidate(row) for row in rankings["hybrid"] if str(row["id"]) not in selected_ids]
    trace_id = new_id()
    result = {
        "trace_id": trace_id,
        "project_id": project_id,
        "baseline_id": baseline_id,
        "original_query": query,
        "normalized_query": normalized_query,
        "retrieval_configuration": {
            "provider": settings.ai_provider,
            "embedding_model": settings.ai_embedding_model,
            "embedding_dimensions": EMBEDDING_DIMENSIONS,
            "representation_version": REPRESENTATION_VERSION,
            "candidate_limit": candidate_limit,
            "top_k": top_k,
            "rrf_k": rrf_k,
            "method": "bm25+embedding+rrf",
        },
        "rankings": ranking_output,
        "selected_context": selected,
        "excluded_evidence": excluded,
        "chunks": chunks,
        "retrieval_latency_ms": retrieval_latency_ms,
    }
    operation = Operation(
        id=trace_id,
        project_id=project_id,
        actor_id=auth.user.id,
        kind="rag_search",
        status="succeeded",
        payload={
            "baseline_id": baseline_id,
            "query": query,
            "top_k": top_k,
            "candidate_limit": candidate_limit,
            "rrf_k": rrf_k,
        },
        result=result,
        created_at=now(),
    )
    db.add(operation)
    db.commit()
    return result


def _safe_result(result: dict[str, object] | None) -> dict[str, object]:
    if not result:
        return {}
    allowed = {
        "trace_id",
        "operation_id",
        "trace_stages",
        "retry_count",
        "rankings",
        "selected_context",
        "excluded_evidence",
        "chunks",
        "retrieval_configuration",
        "retrieval_latency_ms",
        "original_query",
        "normalized_query",
        "provider",
        "model",
        "prompt_version",
        "prompt_sha256",
        "inference",
        "inference_provenance",
        "retrieval",
        "retrieval_backend",
        "retrieval_parameters",
        "retrieval_provenance",
        "embedding_model",
        "semantic_candidates",
        "rrf_k",
        "processing_time_ms",
        "provider_observations",
        "failure",
        "decomposition",
        "citation_validation",
        "prediction_coverage",
        "config_sha256",
        "operation_config_sha256",
        "dataset",
        "config",
        "records_sha256",
        "corpus_size",
        "model_metadata",
        "experiment_config",
        "warning",
        "candidate_count",
        "stage_timings_ms",
        "outcome",
        "request_count",
        "request_segments",
        "diagnostics",
        "cases",
        "suggestions",
        "safeguards",
        "semantic_support_review",
        "citation_validation_status",
        "retrieval_rankings",
        "actions",
        "recommendations",
        "human_review_state",
        "generation_status",
        "generation_warning",
    }

    rank_fields = {
        "id",
        "code",
        "title",
        "source_span_id",
        "lexical_rank",
        "bm25_score",
        "semantic_rank",
        "cosine_similarity",
        "fused_rank",
        "rrf_score",
        "artifact_id",
        "requirement_code",
        "requirement_version_id",
        "source_document_id",
        "source_document_version_id",
        "source_document_title",
        "filename",
        "locator",
    }

    def safe_candidates(value: object) -> object:
        if not isinstance(value, list):
            return []
        return [
            {key: candidate[key] for key in rank_fields if key in candidate}
            for candidate in value
            if isinstance(candidate, dict)
        ]

    def safe_segment(value: object) -> object:
        if not isinstance(value, dict):
            return {}
        visible = {
            key: value[key]
            for key in (
                "request_index",
                "start",
                "end",
                "status",
                "error",
                "classification",
                "summary",
                "citation_valid",
                "candidate_count",
                "input_quote",
                "evidence_quote",
                "predicted_classification",
                "classification_status",
                "citation_validation",
            )
            if key in value
        }
        visible["candidates"] = safe_candidates(value.get("candidates"))
        validation = value.get("validation")
        if isinstance(validation, dict):
            visible["validation"] = safe_validation(validation)
        rankings = value.get("retrieval_rankings")
        if isinstance(rankings, dict):
            visible["retrieval_rankings"] = {
                method: safe_candidates(rows)
                for method, rows in rankings.items()
                if method in {"lexical", "semantic", "hybrid"}
            }
        elif isinstance(value.get("retrieval_rankings"), dict):
            visible["retrieval_rankings"] = redact(value["retrieval_rankings"])
        return visible

    def safe_validation(value: dict[object, object]) -> dict[str, object]:
        safe: dict[str, object] = {
            key: value[key]
            for key in ("category", "stage", "condition", "retryable")
            if key in value and isinstance(value[key], (str, bool))
        }
        errors = value.get("errors")
        if isinstance(errors, list):
            safe["errors"] = [
                {
                    key: item[key]
                    for key in ("type", "location")
                    if key in item and isinstance(item[key], (str, list))
                }
                for item in errors
                if isinstance(item, dict)
            ][:10]
        return safe

    def safe_decomposition(value: object) -> object:
        if not isinstance(value, dict) or not isinstance(value.get("segments"), list):
            return {}
        return {
            "segments": [
                {
                    key: item[key]
                    for key in (
                        "request_index",
                        "start",
                        "submitted_end",
                        "validated_end",
                        "quote_length",
                        "unique_exact_quote",
                        "end_corrected",
                    )
                    if key in item and isinstance(item[key], (str, int, bool))
                }
                for item in value["segments"]
                if isinstance(item, dict)
            ][:10]
        }

    def redact(value: object) -> object:
        if isinstance(value, dict):
            return {
                key: (
                    safe_candidates(item)
                    if key in {"retrieval_candidates", "candidates"}
                    else {
                        method: safe_candidates(rows)
                        for method, rows in item.items()
                        if method in {"lexical", "semantic", "hybrid"}
                    }
                    if key == "retrieval_rankings" and isinstance(item, dict)
                    else [safe_segment(row) for row in item]
                    if key in {"request_segments", "diagnostics", "cases"}
                    and isinstance(item, list)
                    else safe_decomposition(item)
                    if key == "decomposition"
                    else redact(item)
                )
                for key, item in value.items()
                if not any(
                    secret in str(key).lower()
                    for secret in (
                        "prompt_template",
                        "api_key",
                        "access_token",
                        "authorization",
                        "password",
                        "secret",
                        "raw_response",
                        "input_text",
                        "prompt",
                    )
                )
            }
        if isinstance(value, list):
            return [redact(item) for item in value]
        return value

    safe = {
        key: (
            [safe_segment(row) for row in value]
            if key in {"request_segments", "diagnostics", "cases"} and isinstance(value, list)
            else {
                method: safe_candidates(rows)
                for method, rows in value.items()
                if method in {"lexical", "semantic", "hybrid"}
            }
            if key == "retrieval_rankings" and isinstance(value, dict)
            else safe_candidates(value)
            if key == "retrieval_candidates"
            else safe_decomposition(value)
            if key == "decomposition"
            else redact(value)
        )
        for key, value in result.items()
        if key in allowed
    }
    if "provider_observations" in safe:
        observations = safe["provider_observations"]
        safe["provider_attempts"] = observations if isinstance(observations, list) else []
    return safe


def _trace_stages(result: dict[str, object] | None) -> list[str]:
    timings = result.get("stage_timings_ms") if result else None
    if not isinstance(timings, dict):
        return []
    return [stage for stage in timings if isinstance(stage, str)]


def runs(db: Session, auth: Principal, project_id: str, page: int = 1) -> list[dict[str, Any]]:
    project_access(db, auth, project_id)
    rows = list(
        db.scalars(
            select(Operation)
            .where(Operation.project_id == project_id)
            .order_by(Operation.created_at.desc(), Operation.id)
            .offset((page - 1) * 50)
            .limit(50)
        )
    )
    results: list[dict[str, Any]] = [
        {
            "id": row.id,
            "kind": row.kind,
            "status": row.status,
            "error": row.error,
            "attempts": row.attempts,
            "created_at": row.created_at,
            "provenance": {
                **_safe_result(row.result),
                "trace_id": row.id,
                "operation_id": row.id,
                "trace_stages": _trace_stages(row.result),
            },
        }
        for row in rows
    ]
    for output, operation in zip(results, rows, strict=True):
        run_id = (operation.result or {}).get("run_id")
        if operation.kind == "analysis" and isinstance(run_id, str):
            output["provenance"]["human_review_state"] = [
                {
                    "finding_id": finding.id,
                    "classification": finding.classification,
                    "review_status": finding.review_status,
                    "revision": finding.revision,
                }
                for finding in db.scalars(
                    select(Finding)
                    .where(Finding.project_id == project_id, Finding.run_id == run_id)
                    .order_by(Finding.request_index, Finding.id)
                )
            ]
    delivery = db.scalars(
        select(DeliveryIntelligenceRun)
        .where(DeliveryIntelligenceRun.project_id == project_id)
        .order_by(DeliveryIntelligenceRun.created_at.desc())
        .limit(50)
    )
    if page == 1:
        delivery_rows = list(delivery)
        results.extend(
            {
                "id": row.id,
                "kind": "delivery_intelligence",
                "status": row.status,
                "error": row.error,
                "attempts": 1,
                "created_at": row.created_at,
                "provenance": {
                    **_safe_result(row.run_metadata),
                    "trace_id": row.id,
                    "operation_id": row.id,
                    "human_review_state": [
                        {
                            "finding_id": finding.id,
                            "requirement_version_id": finding.requirement_version_id,
                            "assessment": finding.assessment,
                            "review_status": finding.review_status,
                            "revision": finding.revision,
                        }
                        for finding in db.scalars(
                            select(DeliveryFinding)
                            .where(
                                DeliveryFinding.project_id == project_id,
                                DeliveryFinding.run_id == row.id,
                            )
                            .order_by(DeliveryFinding.id)
                        )
                    ],
                },
            }
            for row in delivery_rows
        )
        recovery_rows = db.scalars(
            select(RecoveryPlan)
            .where(RecoveryPlan.project_id == project_id)
            .order_by(RecoveryPlan.created_at.desc(), RecoveryPlan.id)
            .limit(50)
        )
        for plan in recovery_rows:
            recovery_operation = (
                db.get(Operation, plan.generation_operation_id)
                if plan.generation_operation_id
                else None
            )
            results.append(
                {
                    "id": plan.id,
                    "kind": "recovery_recommendation",
                    "status": plan.generation_status,
                    "error": plan.generation_warning,
                    "attempts": recovery_operation.attempts if recovery_operation else 0,
                    "created_at": plan.created_at,
                    "provenance": _safe_result(
                        {
                            **(
                                recovery_operation.result
                                if recovery_operation and recovery_operation.result
                                else {}
                            ),
                            "trace_id": plan.id,
                            "operation_id": (
                                recovery_operation.id
                                if recovery_operation
                                else plan.generation_operation_id
                            ),
                            "inference_provenance": plan.provenance,
                            "generation_status": plan.generation_status,
                            "generation_warning": plan.generation_warning,
                            "recommendations": plan.recommendations,
                            "actions": plan.actions,
                            "human_review_state": plan.status,
                            "risk_id": plan.risk_id,
                        }
                    ),
                }
            )
    return sorted(results, key=lambda item: str(item["created_at"]), reverse=True)


def run_detail(
    db: Session, auth: Principal, project_id: str, operation_id: str
) -> dict[str, Any] | None:
    """Return the full sanitized provenance for a single operation, including findings."""
    project_access(db, auth, project_id)
    operation = db.scalar(
        select(Operation).where(
            Operation.project_id == project_id,
            Operation.id == operation_id,
        )
    )
    if operation is None:
        return None
    result: dict[str, Any] = {
        "id": operation.id,
        "kind": operation.kind,
        "status": operation.status,
        "error": operation.error,
        "attempts": operation.attempts,
        "created_at": operation.created_at,
        "provenance": {
            **_safe_result(operation.result),
            "trace_id": operation.id,
            "operation_id": operation.id,
            "trace_stages": _trace_stages(operation.result),
        },
    }
    run_id = (operation.result or {}).get("run_id")
    if operation.kind == "analysis" and isinstance(run_id, str):
        result["provenance"]["human_review_state"] = [
            {
                "finding_id": finding.id,
                "classification": finding.classification,
                "review_status": finding.review_status,
                "revision": finding.revision,
                "requirement_version_id": finding.requirement_version_id,
                "summary": finding.summary,
                "input_quote": finding.input_quote,
                "evidence_quote": finding.evidence_quote,
                "request_index": finding.request_index,
            }
            for finding in db.scalars(
                select(Finding)
                .where(Finding.project_id == project_id, Finding.run_id == run_id)
                .order_by(Finding.request_index, Finding.id)
            )
        ]
    return result
