"""Promise vs. Reality API routes — project-scoped, read-mostly aggregation."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.domains.delivery import promise_vs_reality_service as svc
from app.domains.delivery.promise_vs_reality_schemas import (
    CommitmentSummary,
    DeliveryRadar,
    ExecutiveBriefCreate,
    ExecutiveBriefOut,
    FreshnessPageOut,
    PromiseVsRealityPage,
    TimelinePage,
    TraceabilityPageOut,
)
from app.security import DB, Auth

router = APIRouter(
    prefix="/api/v1/projects/{project_id}/promise-vs-reality",
    tags=["Promise vs. Reality"],
)


@router.get("/summary", response_model=CommitmentSummary)
def commitment_summary(
    project_id: str,
    baseline_id: str,
    auth: Auth,
    db: DB,
) -> CommitmentSummary:
    """Project commitment summary: counts for a specific approved baseline."""
    return svc.commitment_summary(project_id, baseline_id, auth, db)


@router.get("/radar", response_model=DeliveryRadar)
def delivery_radar(
    project_id: str,
    baseline_id: str,
    auth: Auth,
    db: DB,
) -> DeliveryRadar:
    """Five delivery-dimension scores, each with a traceable calculation explanation."""
    return svc.delivery_radar(project_id, baseline_id, auth, db)


@router.get("/comparison", response_model=PromiseVsRealityPage)
def comparison(
    project_id: str,
    baseline_id: str,
    auth: Auth,
    db: DB,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PromiseVsRealityPage:
    """Paged requirement-by-requirement comparison with evidence and assessment."""
    return svc.promise_vs_reality_page(project_id, baseline_id, auth, db, page, page_size)


@router.get("/timeline", response_model=TimelinePage)
def scope_change_timeline(
    project_id: str,
    auth: Auth,
    db: DB,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
    event_type: Annotated[str | None, Query(max_length=64)] = None,
) -> TimelinePage:
    """Chronological scope change timeline from project audit events."""
    return svc.scope_change_timeline(project_id, auth, db, page, page_size, event_type)


@router.get("/traceability", response_model=TraceabilityPageOut)
def traceability(
    project_id: str,
    baseline_id: str,
    auth: Auth,
    db: DB,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    q: Annotated[str, Query(max_length=120)] = "",
) -> TraceabilityPageOut:
    """Evidence traceability table: requirement → Jira → implementation → test."""
    return svc.traceability_page(project_id, baseline_id, auth, db, page, page_size, q)


@router.get("/freshness", response_model=FreshnessPageOut)
def evidence_freshness(
    project_id: str,
    baseline_id: str,
    auth: Auth,
    db: DB,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> FreshnessPageOut:
    """Evidence freshness status for every linked artifact in the baseline."""
    return svc.evidence_freshness(project_id, baseline_id, auth, db, page, page_size)


@router.post("/brief", response_model=ExecutiveBriefOut, status_code=201)
def executive_brief(
    project_id: str,
    body: ExecutiveBriefCreate,
    auth: Auth,
    db: DB,
) -> ExecutiveBriefOut:
    """Generate a frozen executive brief snapshot from actual project records."""
    return svc.executive_brief(project_id, body, auth, db)
