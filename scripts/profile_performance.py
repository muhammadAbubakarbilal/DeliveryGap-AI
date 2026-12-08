"""Profile existing reads; only normal login/logout and access-audit writes occur.

Uses configured seed-account credentials without printing them. No source text,
SQL parameters, response bodies, tokens, or connection URLs enter the report.
"""

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))

from app.config import get_settings  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.requirement_models import Baseline  # noqa: E402
from app.domains.sources.source_models import Document  # noqa: E402
from app.main import app  # noqa: E402
from dotenv import dotenv_values  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event, func, select, text  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 2 <= args.samples <= 20:
        parser.error("samples must be between 2 and 20")
    env = {**dotenv_values(ROOT / ".env"), **dotenv_values(ROOT / ".env.local")}
    measurements: list[float] = []

    @event.listens_for(engine, "before_cursor_execute")
    def before(conn, cursor, statement, parameters, context, executemany):
        context.profile_started = perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def after(conn, cursor, statement, parameters, context, executemany):
        measurements.append((perf_counter() - context.profile_started) * 1000)

    rows: dict[str, list[dict[str, float | int]]] = {}
    with TestClient(app, raise_server_exceptions=False) as client:
        client.headers["origin"] = get_settings().app_origin

        def request(label, method, path, **kwargs):
            measurements.clear()
            start = perf_counter()
            response = client.request(method, "/api/v1" + path, **kwargs)
            sample = {
                "ms": round((perf_counter() - start) * 1000, 1),
                "sql_ms": round(sum(measurements), 1),
                "queries": len(measurements),
                "bytes": len(response.content),
                "status": response.status_code,
            }
            rows.setdefault(label, []).append(sample)
            print(label, sample, flush=True)
            return response

        login = request(
            "login_first",
            "POST",
            "/auth/login",
            json={
                "email": env.get("SEED_ADMIN_EMAIL"),
                "password": env.get("SEED_ADMIN_PASSWORD"),
            },
        )
        if login.status_code != 200:
            raise SystemExit("Configured account login failed; no credentials printed")
        client.headers["x-csrf-token"] = login.json()["csrf_token"]
        first = request("projects_first", "GET", "/projects")
        projects = first.json()["items"]
        with engine.connect() as db:
            project_id = db.scalar(
                select(Document.project_id)
                .group_by(Document.project_id)
                .order_by(func.count().desc())
                .limit(1)
            )
            baseline_id = (
                db.scalar(
                    select(Baseline.id)
                    .where(Baseline.project_id == project_id)
                    .order_by(Baseline.number.desc())
                    .limit(1)
                )
                if project_id
                else None
            )
            revision = db.scalar(text("select version_num from alembic_version"))
        project_id = project_id or projects[0]["id"]
        endpoints = {
            "session": "/auth/me",
            "projects": "/projects",
            "dashboard": "/management/dashboard",
            "workspace_overview": "/workspace/overview",
            "workspace_approvals": "/workspace/overview?view=approvals",
            "workspace_activity": "/workspace/overview?view=activity",
            "project_activity": f"/workspace/overview?view=activity&project_id={project_id}",
            "admin_users": "/admin/users",
            "conversations": "/management-assistant/conversations",
            "project": f"/projects/{project_id}",
            "project_readiness": f"/projects/{project_id}/readiness",
            "requirements": f"/projects/{project_id}/requirements",
            "baselines": f"/projects/{project_id}/baselines",
            "analysis": f"/projects/{project_id}/analysis",
            "evidence": f"/projects/{project_id}/artifacts",
            "reports": f"/projects/{project_id}/reports",
            "documents": f"/projects/{project_id}/documents",
            "operations": f"/projects/{project_id}/operations",
        }
        if baseline_id:
            endpoints["project_overview"] = (
                f"/projects/{project_id}/overview?baseline_id={baseline_id}"
            )
            endpoints["traceability"] = (
                f"/projects/{project_id}/traceability?baseline_id={baseline_id}"
            )
        for _ in range(args.samples):
            for label, path in endpoints.items():
                request(label, "GET", path)
        summary = {}
        for label, samples in rows.items():
            times = sorted(float(row["ms"]) for row in samples)
            summary[label] = {
                "n": len(samples),
                "p50_ms": statistics.median(times),
                "p95_ms": times[math.ceil(0.95 * len(times)) - 1],
                "queries": [row["queries"] for row in samples],
                "sql_p50_ms": statistics.median(row["sql_ms"] for row in samples),
                "bytes": samples[-1]["bytes"],
                "statuses": [row["status"] for row in samples],
            }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(
                {
                    "revision": revision,
                    "project_total": first.json()["total"],
                    "summary": summary,
                    "samples": rows,
                },
                indent=2,
            )
        )
        client.post("/api/v1/auth/logout")


if __name__ == "__main__":
    main()
