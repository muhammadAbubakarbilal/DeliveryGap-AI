"""Deterministic dependency-aware scenario simulation; not trained forecasting."""

from collections import defaultdict, deque

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.commands import lock_write
from app.evidence_models import DeliveryArtifact
from app.planning_models import TaskPlan
from app.scenario_models import ScenarioRun
from app.domains.scenarios.scenario_schemas import ScenarioCreate
from app.security import Principal, audit, project_access


def _task_graph(
    db: Session, project_id: str
) -> tuple[dict[str, int], dict[str, str | None], dict[str, str]]:
    rows = list(
        db.execute(
            select(DeliveryArtifact, TaskPlan)
            .outerjoin(TaskPlan, TaskPlan.artifact_id == DeliveryArtifact.id)
            .where(
                DeliveryArtifact.project_id == project_id,
                DeliveryArtifact.kind == "task",
                or_(TaskPlan.artifact_id.is_(None), TaskPlan.archived.is_(False)),
            )
        )
    )
    durations = {artifact.id: max(plan.estimated_days if plan else 1, 1) for artifact, plan in rows}
    dependencies = {artifact.id: plan.depends_on_id if plan else None for artifact, plan in rows}
    titles = {artifact.id: artifact.title for artifact, _ in rows}
    return durations, dependencies, titles


def _longest_path(
    durations: dict[str, int], dependencies: dict[str, str | None]
) -> tuple[int, list[str]]:
    children: dict[str, list[str]] = defaultdict(list)
    indegree = {task_id: 0 for task_id in durations}
    for task_id, dependency in dependencies.items():
        if dependency in durations:
            children[dependency].append(task_id)
            indegree[task_id] += 1
    queue = deque(task_id for task_id, degree in indegree.items() if degree == 0)
    distance = {task_id: durations[task_id] for task_id in durations}
    predecessor: dict[str, str | None] = {task_id: None for task_id in durations}
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for child in children[current]:
            candidate = distance[current] + durations[child]
            if candidate > distance[child]:
                distance[child] = candidate
                predecessor[child] = current
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if visited != len(durations):
        raise HTTPException(422, "Task dependency graph contains a cycle")
    if not distance:
        return 0, []
    end = max(distance, key=lambda task_id: distance[task_id])
    path: list[str] = []
    while end:
        path.append(end)
        end = predecessor[end] or ""
    return distance[path[0]], list(reversed(path))


def simulate(db: Session, auth: Principal, project_id: str, body: ScenarioCreate) -> ScenarioRun:
    lock_write(db, auth, project_id, lead=True)
    durations, dependencies, titles = _task_graph(db, project_id)
    if not durations:
        raise HTTPException(422, "Add tasks and duration estimates before running a scenario")
    if body.task_id and body.task_id not in durations:
        raise HTTPException(422, "Scenario task must belong to this project")
    base_duration, base_path = _longest_path(durations, dependencies)
    changed = dict(durations)
    removed: list[str] = []
    if body.scenario_type == "delay_task":
        if not body.task_id:
            raise HTTPException(422, "delay_task requires task_id")
        changed[body.task_id] += body.days
    elif body.scenario_type == "resolve_blocker":
        if not body.task_id:
            raise HTTPException(422, "resolve_blocker requires task_id")
        changed[body.task_id] = max(1, changed[body.task_id] - body.days)
    elif body.scenario_type == "remove_task":
        if not body.task_id:
            raise HTTPException(422, "remove_task requires task_id")
        removed.append(body.task_id)
        changed.pop(body.task_id)
        dependencies = {
            task_id: (dependencies[body.task_id] if dependency == body.task_id else dependency)
            for task_id, dependency in dependencies.items()
            if task_id != body.task_id
        }
    elif body.scenario_type == "add_capacity":
        reduction = max(1, body.days)
        changed = {task_id: max(1, duration - reduction) for task_id, duration in changed.items()}
    scenario_duration, scenario_path = _longest_path(changed, dependencies)
    result = {
        "base_duration_days": base_duration,
        "scenario_duration_days": scenario_duration,
        "delta_days": scenario_duration - base_duration,
        "base_critical_path": [{"id": task_id, "title": titles[task_id]} for task_id in base_path],
        "scenario_critical_path": [
            {"id": task_id, "title": titles[task_id]} for task_id in scenario_path
        ],
        "removed_task_ids": removed,
        "assumptions": [
            "Durations are recorded task estimates, not trained predictions.",
            "Dependencies are single-parent links from the current project task graph.",
            "No weekends, staffing variability, or external blockers are inferred.",
        ],
    }
    row = ScenarioRun(
        project_id=project_id,
        actor_id=auth.user.id,
        scenario_type=body.scenario_type,
        inputs=body.model_dump(mode="json"),
        result=result,
        explanation=(
            "Deterministic dependency simulation. The result is an assumption-based scenario, "
            "not a trained ML forecast or a delivery commitment."
        ),
    )
    db.add(row)
    db.flush()
    audit(db, auth.user, "scenario.simulated", row.id, project_id, scenario_type=body.scenario_type)
    db.commit()
    return row


def history(db: Session, auth: Principal, project_id: str) -> list[ScenarioRun]:
    project_access(db, auth, project_id)
    return list(
        db.scalars(
            select(ScenarioRun)
            .where(ScenarioRun.project_id == project_id)
            .order_by(ScenarioRun.created_at.desc(), ScenarioRun.id)
            .limit(100)
        )
    )
