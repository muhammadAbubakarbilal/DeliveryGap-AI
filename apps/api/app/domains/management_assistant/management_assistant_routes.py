from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query

from app.domains.management_assistant.management_assistant_schemas import (
    ManagementConversationDetail,
    ManagementConversationOut,
    ManagementHistoryItem,
    ManagementInspectorOut,
    ManagementOperationOut,
    ManagementProjectsOut,
    ManagementQuery,
)
from app.domains.management_assistant.management_assistant_service import (
    conversation_detail,
    conversations,
    enqueue,
    history,
    operation_for_actor,
    project_options,
)
from app.security import DB, Auth, audit

router = APIRouter(prefix="/api/v1/management-assistant", tags=["Management assistant"])
IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    ),
]


@router.get("/projects", response_model=ManagementProjectsOut)
def management_projects(
    auth: Auth,
    db: DB,
    offset: int = Query(default=0, ge=0),
    page_size: int = Query(default=100, ge=1, le=100),
) -> ManagementProjectsOut:
    return project_options(db, auth, offset=offset, page_size=page_size)


@router.get("/conversations", response_model=list[ManagementConversationOut])
def management_conversations(auth: Auth, db: DB) -> list[ManagementConversationOut]:
    return conversations(db, auth)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ManagementConversationDetail,
)
def management_conversation(
    conversation_id: str, auth: Auth, db: DB
) -> ManagementConversationDetail:
    return conversation_detail(db, auth, conversation_id)


@router.post("/investigations", response_model=ManagementOperationOut, status_code=202)
def investigate(
    body: ManagementQuery,
    auth: Auth,
    db: DB,
    idempotency_key: IdempotencyKey,
) -> ManagementOperationOut:
    return enqueue(db, auth, body, idempotency_key)


@router.get("/investigations/{operation_id}", response_model=ManagementOperationOut)
def investigation(operation_id: str, auth: Auth, db: DB) -> ManagementOperationOut:
    operation = operation_for_actor(db, auth, operation_id)
    if operation.project_id is not None:
        raise HTTPException(404, "Management operation not found")
    if operation.status in {"succeeded", "failed", "cancelled"}:
        project_ids = operation.payload.get("project_ids")
        audit(
            db,
            auth.user,
            "management_assistant.result_accessed",
            operation.id,
            project_count=len(project_ids) if isinstance(project_ids, list) else 0,
            status=operation.status,
        )
        db.commit()
    return ManagementOperationOut.model_validate(operation)


@router.get("/investigations", response_model=list[ManagementHistoryItem])
def investigation_history(auth: Auth, db: DB) -> list[ManagementHistoryItem]:
    return history(db, auth)


@router.get("/investigations/{operation_id}/inspector", response_model=ManagementInspectorOut)
def investigation_inspector(operation_id: str, auth: Auth, db: DB) -> ManagementInspectorOut:
    operation = operation_for_actor(db, auth, operation_id)
    audit(
        db,
        auth.user,
        "management_assistant.inspector_accessed",
        operation.id,
        status=operation.status,
    )
    db.commit()
    result = operation.result or {}
    observations = result.get("provider_observations")
    attempts: list[dict[str, object]] = []
    if isinstance(observations, list):
        for item in observations[:20]:
            if not isinstance(item, dict):
                continue
            attempt = {
                key: item[key]
                for key in ("attempt", "status", "elapsed_ms")
                if key in item and isinstance(item[key], (str, int, float))
            }
            failure = item.get("failure")
            if isinstance(failure, dict) and isinstance(failure.get("category"), str):
                attempt["failure_category"] = failure["category"]
            attempts.append(attempt)
    failure = result.get("failure")
    failure_category = (
        str(failure.get("category"))
        if isinstance(failure, dict) and failure.get("category")
        else None
    )
    timings = result.get("stage_timings_ms")
    safe_timings = (
        {
            str(key): float(value)
            for key, value in timings.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
        if isinstance(timings, dict)
        else None
    )
    provider = result.get("provider")
    model = result.get("model")
    prompt_version = result.get("prompt_version")
    prompt_sha256 = result.get("prompt_sha256")
    retrieval_method = result.get("retrieval_method")
    candidate_count = result.get("candidate_count")
    citation_validation = result.get("citation_validation")
    return ManagementInspectorOut(
        operation_id=operation.id,
        status=operation.status,
        provider=provider if isinstance(provider, str) else None,
        model=model if isinstance(model, str) else None,
        prompt_version=prompt_version if isinstance(prompt_version, str) else None,
        prompt_sha256=prompt_sha256 if isinstance(prompt_sha256, str) else None,
        retrieval_method=retrieval_method if isinstance(retrieval_method, str) else None,
        candidate_count=candidate_count if isinstance(candidate_count, int) else None,
        stage_timings_ms=safe_timings,
        provider_attempts=attempts,
        citation_validation=citation_validation if isinstance(citation_validation, str) else None,
        failure_category=failure_category,
    )
