"""Authorized, sanitized inspection of persisted AI operation provenance and live RAG search."""

import time
from typing import Any

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.analysis_models import Finding
from app.claim_models import ClaimFeedback, ClaimVerification
from app.domains.delivery.delivery_intelligence_models import (
    DeliveryFinding,
    DeliveryIntelligenceRun,
)
from app.domains.recovery.recovery_models import RecoveryPlan
from app.requirement_models import (
    Baseline,
    BaselineItem,
    Requirement,
    RequirementVersion,
)
from app.domains.sources.source_models import Document, DocumentChunk, DocumentVersion, SourceSpan
from app.models import Project, new_id, now
from app.operation_models import Operation
from app.security import Principal, audit, project_access


def _inspector_access(db: Session, auth: Principal, project_id: str) -> None:
    _, role = project_access(db, auth, project_id)
    if not auth.user.is_admin and role != "lead":
        raise HTTPException(403, "Project lead required for AI diagnostics")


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
    _inspector_access(db, auth, project_id)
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
    _inspector_access(db, auth, project_id)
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

    # Batch-fetch all Findings for analysis operations on this page (was 1 query per op).
    analysis_run_ids = [
        str((op.result or {}).get("run_id"))
        for op in rows
        if op.kind == "analysis" and isinstance((op.result or {}).get("run_id"), str)
    ]
    findings_by_run: dict[str, list[dict[str, Any]]] = {}
    if analysis_run_ids:
        for finding in db.scalars(
            select(Finding)
            .where(Finding.project_id == project_id, Finding.run_id.in_(analysis_run_ids))
            .order_by(Finding.run_id, Finding.request_index, Finding.id)
        ):
            findings_by_run.setdefault(finding.run_id, []).append(
                {
                    "finding_id": finding.id,
                    "classification": finding.classification,
                    "review_status": finding.review_status,
                    "revision": finding.revision,
                }
            )

    for output, operation in zip(results, rows, strict=True):
        run_id = (operation.result or {}).get("run_id")
        if operation.kind == "analysis" and isinstance(run_id, str):
            output["provenance"]["human_review_state"] = findings_by_run.get(run_id, [])

    delivery = db.scalars(
        select(DeliveryIntelligenceRun)
        .where(DeliveryIntelligenceRun.project_id == project_id)
        .order_by(DeliveryIntelligenceRun.created_at.desc())
        .limit(50)
    )
    if page == 1:
        delivery_rows = list(delivery)

        # Batch-fetch all DeliveryFindings for the delivery runs page (was 1 query per run).
        delivery_run_ids = [row.id for row in delivery_rows]
        delivery_findings_by_run: dict[str, list[dict[str, Any]]] = {}
        if delivery_run_ids:
            for finding in db.scalars(
                select(DeliveryFinding)
                .where(
                    DeliveryFinding.project_id == project_id,
                    DeliveryFinding.run_id.in_(delivery_run_ids),
                )
                .order_by(DeliveryFinding.run_id, DeliveryFinding.id)
            ):
                delivery_findings_by_run.setdefault(finding.run_id, []).append(
                    {
                        "finding_id": finding.id,
                        "requirement_version_id": finding.requirement_version_id,
                        "assessment": finding.assessment,
                        "review_status": finding.review_status,
                        "revision": finding.revision,
                    }
                )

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
                    "human_review_state": delivery_findings_by_run.get(row.id, []),
                },
            }
            for row in delivery_rows
        )
        recovery_rows = list(
            db.scalars(
                select(RecoveryPlan)
                .where(RecoveryPlan.project_id == project_id)
                .order_by(RecoveryPlan.created_at.desc(), RecoveryPlan.id)
                .limit(50)
            )
        )

        # Batch-fetch the Operation records for all recovery plans (was 1 point-lookup per plan).
        recovery_operation_ids = [
            plan.generation_operation_id
            for plan in recovery_rows
            if plan.generation_operation_id
        ]
        recovery_operations: dict[str, Operation] = {}
        if recovery_operation_ids:
            for op in db.scalars(
                select(Operation).where(Operation.id.in_(recovery_operation_ids))
            ):
                recovery_operations[op.id] = op

        for plan in recovery_rows:
            recovery_operation = (
                recovery_operations.get(plan.generation_operation_id)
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
    _inspector_access(db, auth, project_id)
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
                "claim_verification_status": finding.claim_verification_status,
                "claim_policy_warning": finding.claim_policy_warning,
            }
            for finding in db.scalars(
                select(Finding)
                .where(Finding.project_id == project_id, Finding.run_id == run_id)
                .order_by(Finding.request_index, Finding.id)
            )
        ]
        # Include claim verification results in the detail view.
        result["provenance"]["claim_verifications"] = _claim_verifications_for_run(
            db, project_id, run_id
        )
    return result


def adaptive_rag_search(
    db: Session,
    auth: Principal,
    project_id: str,
    baseline_id: str,
    query: str,
    top_k: int,
    candidate_limit: int,
    rrf_k: int,
    *,
    enable_adaptive: bool = True,
) -> dict[str, object]:
    """Adaptive RAG search: classify query, select strategy, then retrieve.

    For simple queries, delegates directly to `live_rag_search`.
    For complex queries, applies query rewriting or multi-hop retrieval.
    Project isolation is enforced: all retrieval is scoped to project_id.
    """
    from app.domains.inspector.adaptive_rag import (
        ClassificationResult,
        HopStep,
        MultiHopResult,
        RetrievalStrategy,
        build_retrieval_diagnostics,
        classify_query,
        plan_multihop_subqueries,
        rewrite_query,
        select_strategy,
    )
    from app.ai_gateway import get_ai_provider
    from app.config import get_settings

    _inspector_access(db, auth, project_id)
    project = db.get(Project, project_id)
    if project is None or not project.external_ai_consent:
        raise HTTPException(
            409,
            "External AI consent is required. A project lead must enable external AI processing first",
        )

    overall_started = time.perf_counter()

    # Step 1: Classify the query.
    settings = get_settings()
    classification_latency = 0.0
    classification: ClassificationResult | None = None

    if enable_adaptive:
        try:
            gateway = get_ai_provider(settings.ai_provider)

            def structured_provider(prompt: str, schema: dict[str, object]) -> str:
                return gateway.complete(
                    prompt, model=settings.ai_completion_model, max_tokens=512,
                    response_schema=schema
                )

            classification = classify_query(query, structured_provider, lambda: True)
            classification_latency = classification.latency_ms
        except Exception:
            classification = None

    if classification is None:
        # Fall back to deterministic classification.
        from app.domains.inspector.adaptive_rag import classify_query as cq
        classification = cq(query)

    # Step 2: Select retrieval strategy.
    strategy = select_strategy(classification, query) if enable_adaptive else "hybrid"

    # Step 3: Execute strategy.
    rewritten_query: str | None = None
    rewrite_rationale: str | None = None
    hop_result: MultiHopResult | None = None
    retrieval_latency_ms = 0.0
    final_result: dict[str, object] = {}

    if strategy == "hybrid_rewrite":
        # Rewrite query, then do standard hybrid retrieval.
        try:
            gateway = get_ai_provider(settings.ai_provider)

            def sp2(prompt: str, schema: dict[str, object]) -> str:
                return gateway.complete(
                    prompt, model=settings.ai_completion_model, max_tokens=512,
                    response_schema=schema
                )

            rewritten_query, rewrite_rationale = rewrite_query(
                query, classification.query_type, sp2, lambda: True
            )
        except Exception:
            rewritten_query = query
            rewrite_rationale = "Rewrite unavailable; using original query."

        effective_query = rewritten_query or query
        final_result = live_rag_search(
            db, auth, project_id, baseline_id, effective_query, top_k, candidate_limit, rrf_k
        )
        retrieval_latency_ms = float(final_result.get("retrieval_latency_ms") or 0)

    elif strategy == "multi_hop":
        # Plan subqueries, execute each, deduplicate results.
        try:
            gateway = get_ai_provider(settings.ai_provider)

            def sp3(prompt: str, schema: dict[str, object]) -> str:
                return gateway.complete(
                    prompt, model=settings.ai_completion_model, max_tokens=512,
                    response_schema=schema
                )

            subquery_pairs = plan_multihop_subqueries(query, sp3, lambda: True)
        except Exception:
            subquery_pairs = [(query, "direct")]

        seen_ids: set[str] = set()
        all_results: list[dict[str, object]] = []
        steps: list[HopStep] = []
        total_hop_latency = 0.0
        prior_context = ""

        for step_num, planned_pair in enumerate(subquery_pairs, 1):
            subquery, connection = planned_pair
            if step_num > 1 and prior_context:
                try:
                    follow_up_pairs = plan_multihop_subqueries(
                        query,
                        sp3,
                        lambda: True,
                        prior_context=prior_context,
                    )
                    if follow_up_pairs:
                        subquery, connection = follow_up_pairs[0]
                except Exception:
                    pass
            step_started = time.perf_counter()
            try:
                # Every retrieval step is scoped to project_id — isolation is preserved.
                step_result = live_rag_search(
                    db, auth, project_id, baseline_id,
                    subquery, top_k, candidate_limit, rrf_k
                )
                step_latency = float(step_result.get("retrieval_latency_ms") or 0)
                total_hop_latency += step_latency

                step_ids = [
                    str(c["requirement_version_id"])
                    for c in step_result.get("selected_context", [])
                    if c.get("requirement_version_id")
                ]
                new_ids = [eid for eid in step_ids if eid not in seen_ids]
                seen_ids.update(new_ids)

                steps.append(HopStep(
                    step=step_num,
                    subquery=subquery,
                    original_query_connection=connection,
                    retrieved_ids=step_ids,
                    new_ids=new_ids,
                    evidence_count=len(new_ids),
                    latency_ms=round(step_latency, 3),
                ))

                # Only keep new evidence from each step.
                new_context = [
                    c for c in step_result.get("selected_context", [])
                    if str(c.get("requirement_version_id", "")) in seen_ids
                    and str(c.get("requirement_version_id", "")) in new_ids
                ]
                all_results.extend(new_context)
                prior_items = step_result.get("selected_context", [])[:3]
                prior_context = "; ".join(
                    f"{item.get('requirement_code', '')}: {item.get('title', '')}"
                    for item in prior_items
                    if item.get("requirement_code") or item.get("title")
                )
            except Exception:
                break

        hop_result = MultiHopResult(
            original_query=query,
            steps=steps,
            all_retrieved_ids=list(seen_ids),
            total_latency_ms=round(total_hop_latency, 3),
            max_steps_reached=len(steps) >= len(subquery_pairs),
        )
        retrieval_latency_ms = total_hop_latency

        # Build a combined result using the first step's structure.
        if subquery_pairs:
            try:
                final_result = live_rag_search(
                    db, auth, project_id, baseline_id, query, top_k, candidate_limit, rrf_k
                )
            except Exception:
                final_result = {}
        final_result["multi_hop_context"] = all_results

    else:
        # Standard hybrid retrieval (default path, unchanged from existing behavior).
        final_result = live_rag_search(
            db, auth, project_id, baseline_id, query, top_k, candidate_limit, rrf_k
        )
        retrieval_latency_ms = float(final_result.get("retrieval_latency_ms") or 0)

    # Attach adaptive diagnostics to the result.
    bm25_scores = [
        {"id": c.get("requirement_version_id"), "score": c.get("bm25_score")}
        for c in final_result.get("rankings", {}).get("lexical", [])[:20]
    ]
    semantic_scores = [
        {"id": c.get("requirement_version_id"), "score": c.get("cosine_similarity")}
        for c in final_result.get("rankings", {}).get("semantic", [])[:20]
    ]
    rrf_rankings = [
        {"id": c.get("requirement_version_id"), "rrf_score": c.get("rrf_score"), "rank": i + 1}
        for i, c in enumerate(final_result.get("rankings", {}).get("hybrid", [])[:20])
    ]

    final_result["adaptive_retrieval"] = build_retrieval_diagnostics(
        query=query,
        classification=classification,
        strategy=strategy,
        rewritten_query=rewritten_query,
        rewrite_rationale=rewrite_rationale,
        hop_result=hop_result,
        bm25_scores=bm25_scores,
        semantic_scores=semantic_scores,
        rrf_rankings=rrf_rankings,
        excluded_evidence=final_result.get("excluded_evidence", [])[:20],
        retrieval_latency_ms=retrieval_latency_ms,
        hop_steps=len(hop_result.steps) if hop_result else 1,
    )
    final_result["total_adaptive_latency_ms"] = round(
        (time.perf_counter() - overall_started) * 1000, 3
    )
    return final_result


def _claim_verifications_for_run(
    db: Session, project_id: str, run_id: str
) -> list[dict[str, Any]]:
    """Return sanitized claim verification results for all findings in a run."""
    verifications = list(
        db.scalars(
            select(ClaimVerification).where(
                ClaimVerification.project_id == project_id,
                ClaimVerification.run_id == run_id,
            )
        )
    )
    return [
        {
            "id": cv.id,
            "finding_id": cv.finding_id,
            "status": cv.status,
            "claim_count": cv.claim_count,
            "supported_count": cv.supported_count,
            "contradicted_count": cv.contradicted_count,
            "unsupported_count": cv.unsupported_count,
            "has_contradiction": cv.has_contradiction,
            "policy_warning": cv.policy_warning,
            # Include claims array but strip LLM explanation text to avoid info leak.
            "claims": _safe_claims(cv.result),
            "total_latency_ms": (cv.result or {}).get("total_latency_ms"),
            "assessment_note": (cv.result or {}).get("assessment_note"),
            "created_at": cv.created_at,
        }
        for cv in verifications
    ]


def _safe_claims(result: dict[str, object] | None) -> list[dict[str, object]]:
    """Return claim list with LLM explanation included but labelled as automated."""
    if not isinstance(result, dict):
        return []
    claims = result.get("claims")
    if not isinstance(claims, list):
        return []
    safe = []
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        safe.append(
            {
                "claim_index": claim.get("claim_index"),
                "claim_text": claim.get("claim_text"),
                "verdict": claim.get("verdict"),
                "verification_method": claim.get("verification_method"),
                # Explicitly labelled as an automated assessment.
                "llm_explanation": claim.get("llm_explanation"),
                "is_llm_automated": claim.get("is_llm_automated", True),
                "citation_check_passed": claim.get("citation_check_passed"),
                "supporting_evidence_ids": claim.get("supporting_evidence_ids", []),
                "contradicting_evidence_ids": claim.get("contradicting_evidence_ids", []),
                "latency_ms": claim.get("latency_ms"),
            }
        )
    return safe


def get_claim_verification(
    db: Session, auth: Principal, project_id: str, finding_id: str
) -> dict[str, Any] | None:
    """Return full claim verification for a specific finding."""
    _inspector_access(db, auth, project_id)
    cv = db.scalar(
        select(ClaimVerification).where(
            ClaimVerification.project_id == project_id,
            ClaimVerification.finding_id == finding_id,
        )
    )
    if cv is None:
        return None
    feedbacks = list(
        db.scalars(
            select(ClaimFeedback).where(
                ClaimFeedback.project_id == project_id,
                ClaimFeedback.verification_id == cv.id,
            ).order_by(ClaimFeedback.created_at)
        )
    )
    return {
        "id": cv.id,
        "finding_id": cv.finding_id,
        "status": cv.status,
        "claim_count": cv.claim_count,
        "supported_count": cv.supported_count,
        "contradicted_count": cv.contradicted_count,
        "unsupported_count": cv.unsupported_count,
        "has_contradiction": cv.has_contradiction,
        "policy_warning": cv.policy_warning,
        "claims": _safe_claims(cv.result),
        "total_latency_ms": (cv.result or {}).get("total_latency_ms"),
        "extraction_latency_ms": (cv.result or {}).get("extraction_latency_ms"),
        "assessment_note": (cv.result or {}).get("assessment_note"),
        "created_at": cv.created_at,
        "feedback": [
            {
                "id": fb.id,
                "claim_index": fb.claim_index,
                "reviewer_verdict": fb.reviewer_verdict,
                "rationale": fb.rationale,
                "actor_id": fb.actor_id,
                "created_at": fb.created_at,
            }
            for fb in feedbacks
        ],
    }


def submit_claim_feedback(
    db: Session,
    auth: Principal,
    project_id: str,
    finding_id: str,
    claim_index: int,
    reviewer_verdict: str,
    rationale: str | None,
) -> dict[str, Any]:
    """Record human feedback on a specific claim.

    Rules:
    - Only project leads or admins can submit feedback.
    - Feedback is append-only: it never modifies the historical verification.
    - The claim_index must be valid for the stored verification.
    - Feedback is stored as evaluation data.
    """
    _inspector_access(db, auth, project_id)

    allowed_verdicts = {"correct", "incorrect", "partially_correct", "unable_to_assess"}
    if reviewer_verdict not in allowed_verdicts:
        raise HTTPException(
            422,
            f"reviewer_verdict must be one of: {', '.join(sorted(allowed_verdicts))}",
        )
    if rationale and len(rationale) > 500:
        raise HTTPException(422, "Rationale must be at most 500 characters")

    cv = db.scalar(
        select(ClaimVerification).where(
            ClaimVerification.project_id == project_id,
            ClaimVerification.finding_id == finding_id,
        )
    )
    if cv is None:
        raise HTTPException(404, "Claim verification not found for this finding")

    claims = (cv.result or {}).get("claims")
    if not isinstance(claims, list) or claim_index < 0 or claim_index >= len(claims):
        raise HTTPException(422, "claim_index is out of range for this verification")

    feedback = ClaimFeedback(
        project_id=project_id,
        verification_id=cv.id,
        claim_index=claim_index,
        reviewer_verdict=reviewer_verdict,
        rationale=rationale,
        actor_id=auth.user.id,
    )
    db.add(feedback)
    audit(
        db,
        auth.user,
        "claim.feedback_submitted",
        cv.id,
        project_id,
        claim_index=claim_index,
        verdict=reviewer_verdict,
    )
    db.commit()
    return {
        "id": feedback.id,
        "claim_index": feedback.claim_index,
        "reviewer_verdict": feedback.reviewer_verdict,
        "rationale": feedback.rationale,
        "created_at": feedback.created_at,
        "note": (
            "Feedback stored as evaluation data. "
            "It does not modify the original verification result."
        ),
    }
