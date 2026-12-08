from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from app.domains.delivery import delivery_intelligence_service as service
from app.domains.delivery.delivery_intelligence_schemas import (
    DeliveryAnalyzeCreate,
    DeliveryDecisionIn,
    DeliveryFindingOut,
    DeliveryRunOut,
)
from app.domains.delivery.investigation_agent import (
    InvestigationOut,
    InvestigationRequest,
    investigate,
)
from app.security import DB, Auth

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/delivery-intelligence", tags=["Delivery intelligence"]
)
Key = Annotated[str, Header(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")]


@router.post("/analyze", response_model=DeliveryRunOut, status_code=201)
def analyze(
    project_id: str, body: DeliveryAnalyzeCreate, auth: Auth, db: DB, idempotency_key: Key
) -> DeliveryRunOut:
    return service.create_run(project_id, body, auth, db, idempotency_key)


@router.get("", response_model=list[DeliveryRunOut])
def list_runs(
    project_id: str, auth: Auth, db: DB, baseline_id: str | None = None
) -> list[DeliveryRunOut]:
    return service.runs(project_id, auth, db, baseline_id)


@router.get("/{run_id}", response_model=DeliveryRunOut)
def detail(project_id: str, run_id: str, auth: Auth, db: DB) -> DeliveryRunOut:
    return service.get_run(project_id, run_id, auth, db)


@router.post("/findings/{finding_id}/decision", response_model=DeliveryFindingOut)
def decision(
    project_id: str, finding_id: str, body: DeliveryDecisionIn, auth: Auth, db: DB
) -> DeliveryFindingOut:
    return DeliveryFindingOut.model_validate(service.decide(project_id, finding_id, body, auth, db))


@router.post("/investigate")
def investigate_delivery(
    project_id: str, body: InvestigationRequest, auth: Auth, db: DB
) -> dict:
    """Run the controlled delivery investigation agent.

    Requires project lead access and external AI consent.
    All tool calls are read-only and scoped to this project.
    """
    from app.models import Project
    from app.security import project_access
    from app.ai_gateway import get_ai_provider
    from app.config import get_settings

    _, role = project_access(db, auth, project_id)
    if not auth.user.is_admin and role != "lead":
        raise HTTPException(403, "Project lead required for delivery investigation")

    project = db.get(Project, project_id)
    if project is None or not project.external_ai_consent:
        raise HTTPException(409, "A project lead must enable external AI processing first")

    settings = get_settings()
    gateway = get_ai_provider(settings.ai_provider)

    def structured_provider(prompt: str, schema: dict) -> str:
        return gateway.complete(
            prompt,
            model=settings.ai_completion_model,
            max_tokens=2000,
            response_schema=schema,
        )

    def can_continue() -> bool:
        from app.models import Project
        current = db.get(Project, project_id)
        return bool(
            current
            and current.status == "active"
            and current.external_ai_consent
        )

    trace = investigate(
        question=body.question,
        project_id=project_id,
        db=db,
        provider=structured_provider,
        should_continue=can_continue,
        max_steps=body.max_steps,
    )

    return {
        "question": trace.question,
        "project_id": trace.project_id,
        "status": trace.status,
        "plan": trace.plan,
        "steps": trace.steps,
        "conclusion": trace.conclusion,
        "model_calls": trace.model_calls,
        "total_latency_ms": trace.total_latency_ms,
        "tool_call_count": len(trace.tool_calls),
        "abstention_reason": trace.abstention_reason,
        "error": trace.error,
        "note": (
            "This is a controlled read-only investigation. "
            "No project records were modified. "
            "All conclusions are advisory and require human review."
        ),
    }
