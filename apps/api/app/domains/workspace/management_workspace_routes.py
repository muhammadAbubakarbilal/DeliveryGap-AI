from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.domains.workspace.management_workspace_schemas import ManagementDashboardOut
from app.domains.workspace.management_workspace_service import (
    MAX_DASHBOARD_PAGE_SIZE,
    dashboard,
)
from app.security import DB, Auth, audit

router = APIRouter(prefix="/api/v1/management", tags=["Portfolio management"])


@router.get("/dashboard", response_model=ManagementDashboardOut)
def management_dashboard(
    auth: Auth,
    db: DB,
    status: Annotated[str, Query(pattern="^(all|active|completed|archived)$")] = "all",
    project_id: str | None = None,
    lead_id: str | None = None,
    member_id: str | None = None,
    risk_severity: Annotated[str | None, Query(pattern="^(low|medium|high|critical)$")] = None,
    client_id: str | None = None,
    approval_state: Annotated[Literal["all", "pending", "clear"], Query()] = "all",
    date_from: date | None = None,
    date_to: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_DASHBOARD_PAGE_SIZE)] = 25,
) -> ManagementDashboardOut:
    result = dashboard(
        db,
        auth,
        status=status,
        project_id=project_id,
        lead_id=lead_id,
        member_id=member_id,
        risk_severity=risk_severity,
        client_id=client_id,
        approval_state=approval_state,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    audit(
        db,
        auth.user,
        "management.dashboard_accessed",
        auth.user.id,
        project_count=result.total_projects,
        page=page,
    )
    db.commit()
    return result
