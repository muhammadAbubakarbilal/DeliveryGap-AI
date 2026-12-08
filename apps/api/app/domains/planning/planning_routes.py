from typing import Annotated

from fastapi import APIRouter, Header, Query

from app import workflow_explanations
from app.domains.planning import impact_service
from app.domains.planning import planning_service as service
from app.operation_schemas import OperationOut
from app.domains.planning.planning_schemas import (
    ArchiveUpdate,
    ClientInput,
    ClientOut,
    ClientUpdate,
    CommercialImpactOut,
    CommercialInput,
    MilestoneInput,
    MilestoneOut,
    ProjectPlanInput,
    ProjectPlanOut,
    TaskInput,
    TaskNameOut,
    TaskOut,
)
from app.security import DB, Auth

router = APIRouter(prefix="/api/v1", tags=["Agency planning"])
Key = Annotated[str, Header(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")]
Page = Annotated[int, Query(ge=1)]


@router.get(
    "/projects/{project_id}/findings/{finding_id}/impact", response_model=impact_service.ImpactOut
)
def finding_impact(
    project_id: str, finding_id: str, auth: Auth, db: DB
) -> impact_service.ImpactOut:
    return impact_service.inspect(db, auth, project_id, finding_id)


@router.post(
    "/projects/{project_id}/findings/{finding_id}/impact",
    response_model=impact_service.ImpactReviewOut,
    status_code=201,
)
def review_impact(
    project_id: str,
    finding_id: str,
    body: impact_service.ImpactInput,
    auth: Auth,
    db: DB,
    idempotency_key: Key,
) -> impact_service.ImpactReviewOut:
    return impact_service.record_review(db, auth, project_id, finding_id, body, idempotency_key)


@router.post(
    "/projects/{project_id}/findings/{finding_id}/impact/explanation",
    response_model=OperationOut,
    status_code=202,
)
def request_impact_explanation(
    project_id: str, finding_id: str, auth: Auth, db: DB, idempotency_key: Key
) -> OperationOut:
    return workflow_explanations.enqueue(
        db, auth, project_id, "impact", finding_id, idempotency_key
    )


@router.get(
    "/projects/{project_id}/findings/{finding_id}/commercial-impact",
    response_model=CommercialImpactOut,
)
def commercial_impact(project_id: str, finding_id: str, auth: Auth, db: DB) -> CommercialImpactOut:
    return impact_service.commercial(db, auth, project_id, finding_id)


@router.post(
    "/projects/{project_id}/findings/{finding_id}/commercial-impact",
    response_model=CommercialImpactOut,
    status_code=201,
)
def record_commercial_impact(
    project_id: str,
    finding_id: str,
    body: CommercialInput,
    auth: Auth,
    db: DB,
    idempotency_key: Key,
) -> CommercialImpactOut:
    return impact_service.record_commercial(db, auth, project_id, finding_id, body, idempotency_key)


@router.post(
    "/projects/{project_id}/findings/{finding_id}/commercial-impact/explanation",
    response_model=OperationOut,
    status_code=202,
)
def request_commercial_explanation(
    project_id: str, finding_id: str, auth: Auth, db: DB, idempotency_key: Key
) -> OperationOut:
    return workflow_explanations.enqueue(
        db, auth, project_id, "commercial", finding_id, idempotency_key
    )


@router.get("/clients", response_model=list[ClientOut])
def clients(
    auth: Auth,
    db: DB,
    page: Page = 1,
    status: Annotated[str, Query(pattern="^(active|archived|all)$")] = "active",
) -> list[ClientOut]:
    return service.clients(db, auth, page, status)


@router.post("/clients", response_model=ClientOut, status_code=201)
def create_client(body: ClientInput, auth: Auth, db: DB, idempotency_key: Key) -> ClientOut:
    return service.save_client(db, auth, body, idempotency_key)


@router.patch("/clients/{client_id}", response_model=ClientOut)
def edit_client(client_id: str, body: ClientUpdate, auth: Auth, db: DB) -> ClientOut:
    return service.save_client(db, auth, body, "", client_id)


@router.post("/clients/{client_id}/archive", response_model=ClientOut)
def archive_client(
    client_id: str, body: ArchiveUpdate, auth: Auth, db: DB, idempotency_key: Key
) -> ClientOut:
    return service.archive_client(db, auth, client_id, body, idempotency_key)


@router.get("/projects/{project_id}/plan", response_model=ProjectPlanOut)
def project_plan(project_id: str, auth: Auth, db: DB) -> ProjectPlanOut:
    return service.project_plan(db, auth, project_id)


@router.put("/projects/{project_id}/plan", response_model=ProjectPlanOut)
def save_plan(project_id: str, body: ProjectPlanInput, auth: Auth, db: DB) -> ProjectPlanOut:
    return service.save_plan(db, auth, project_id, body)


@router.get("/projects/{project_id}/milestones", response_model=list[MilestoneOut])
def milestones(
    project_id: str,
    auth: Auth,
    db: DB,
    view: Annotated[str, Query(pattern="^(active|completed|archived|all)$")] = "all",
) -> list[MilestoneOut]:
    return service.milestones(db, auth, project_id, view)


@router.post("/projects/{project_id}/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone(
    project_id: str, body: MilestoneInput, auth: Auth, db: DB, idempotency_key: Key
) -> MilestoneOut:
    return service.save_milestone(db, auth, project_id, body, idempotency_key)


@router.put("/projects/{project_id}/milestones/{milestone_id}", response_model=MilestoneOut)
def edit_milestone(
    project_id: str,
    milestone_id: str,
    body: MilestoneInput,
    auth: Auth,
    db: DB,
    idempotency_key: Key,
) -> MilestoneOut:
    return service.save_milestone(db, auth, project_id, body, idempotency_key, milestone_id)


@router.post(
    "/projects/{project_id}/milestones/{milestone_id}/archive",
    response_model=MilestoneOut,
)
def archive_milestone(
    project_id: str,
    milestone_id: str,
    body: ArchiveUpdate,
    auth: Auth,
    db: DB,
    idempotency_key: Key,
) -> MilestoneOut:
    return service.archive_milestone(db, auth, project_id, milestone_id, body, idempotency_key)


@router.get("/projects/{project_id}/tasks", response_model=list[TaskOut])
def tasks(
    project_id: str,
    auth: Auth,
    db: DB,
    page: Page = 1,
    view: Annotated[str, Query(pattern="^(active|completed|archived|all)$")] = "all",
) -> list[TaskOut]:
    return service.tasks(db, auth, project_id, page, view)


@router.get("/projects/{project_id}/tasks/names", response_model=list[TaskNameOut])
def task_names(project_id: str, auth: Auth, db: DB) -> list[TaskNameOut]:
    """Minimal task projection used by dependency pickers.

    Returns only id, title, archived, and depends_on_id for all tasks in the
    project (up to 500). The payload is an order of magnitude smaller than the
    full task list, which includes descriptions, acceptance_criteria, and all
    numeric planning fields.
    """
    return service.task_names(db, auth, project_id)


@router.post("/projects/{project_id}/tasks", response_model=TaskOut, status_code=201)
def create_task(
    project_id: str, body: TaskInput, auth: Auth, db: DB, idempotency_key: Key
) -> TaskOut:
    return service.save_task(db, auth, project_id, body, idempotency_key)


@router.put("/projects/{project_id}/tasks/{task_id}", response_model=TaskOut)
def edit_task(
    project_id: str, task_id: str, body: TaskInput, auth: Auth, db: DB, idempotency_key: Key
) -> TaskOut:
    return service.save_task(db, auth, project_id, body, idempotency_key, task_id)


@router.post(
    "/projects/{project_id}/tasks/{task_id}/archive",
    response_model=TaskOut,
)
def archive_task(
    project_id: str,
    task_id: str,
    body: ArchiveUpdate,
    auth: Auth,
    db: DB,
    idempotency_key: Key,
) -> TaskOut:
    return service.archive_task(db, auth, project_id, task_id, body, idempotency_key)
