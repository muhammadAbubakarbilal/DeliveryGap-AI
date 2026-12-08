"""Disposable synthetic API for Playwright. Never seeds the configured application DB.

Uses a new PostgreSQL schema when TEST_DATABASE_URL is set; otherwise an explicitly
temporary SQLite database for browser/API wiring checks only.
"""

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "apps" / "api"))
os.chdir(root)
from app.db.safety import (  # noqa: E402
    DatabaseSafetyError,
    assert_not_primary_production_database,
)

try:
    assert_not_primary_production_database(
        os.environ.get("TEST_DATABASE_URL"),
        (
            os.environ.get("DATABASE_URL"),
            os.environ.get("DATABASE_URL_UNPOOLED"),
        ),
        root,
    )
except DatabaseSafetyError as exc:
    raise SystemExit(str(exc)) from exc

os.environ["APP_ENV"] = "test"
os.environ["APP_ORIGIN"] = os.environ.get("PLAYWRIGHT_APP_ORIGIN", "http://127.0.0.1:3100")
os.environ["COOKIE_SECURE"] = "false"
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["AI_PROVIDER"] = "demo_fixture"
os.environ["PORTFOLIO_ADMIN_EMAILS"] = "admin@example.com"
temporary = tempfile.TemporaryDirectory(prefix="deliverygap-smoke-")
postgres_url = os.environ.get("TEST_DATABASE_URL")
schema = "smoke_" + uuid4().hex
if postgres_url:
    admin_engine = create_engine(postgres_url)
    with admin_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    os.environ["DATABASE_URL"] = (
        make_url(postgres_url)
        .update_query_dict({"options": f"-csearch_path={schema},deliverygap_test_extensions"})
        .render_as_string(hide_password=False)
    )
else:
    os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(temporary.name) / "smoke.db")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models import Member, Project, User  # noqa: E402
from app.security import hasher  # noqa: E402

command.upgrade(Config(str(root / "alembic.ini")), "head")
with SessionLocal() as db:
    admin = User(
        email="admin@example.com",
        display_name="Alex Morgan",
        is_admin=True,
        password_hash=hasher.hash("smoke-only-password"),
    )
    reviewer = User(
        email="reviewer@example.com",
        display_name="Sam Rivera",
        password_hash=hasher.hash("smoke-only-password"),
    )
    lead = User(
        email="lead@example.com",
        display_name="Taylor Lead",
        password_hash=hasher.hash("smoke-only-password"),
    )
    member = User(
        email="member@example.com",
        display_name="Jordan Member",
        password_hash=hasher.hash("smoke-only-password"),
    )
    db.add_all([admin, reviewer, lead, member])
    db.flush()
    project = Project(
        name="ShopFlow Checkout",
        description="A synthetic checkout project for scope and delivery review.",
        owner_id=admin.id,
    )
    db.add(project)
    db.flush()
    db.add_all(
        [
            Member(project_id=project.id, user_id=admin.id, role="lead"),
            Member(project_id=project.id, user_id=reviewer.id, role="reviewer"),
        ]
    )
    db.commit()

from app.domains.sources.source_storage import get_storage  # noqa: E402
from app.jobs.source_jobs import run_parse  # noqa: E402
from app.main import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


class SmokeStorage:
    """In-memory private storage exclusively for this disposable browser fixture."""

    def __init__(self):
        self.data = {}

    def put(self, key, content):
        if key in self.data:
            raise ValueError("Original already exists")
        self.data[key] = content

    def get(self, key):
        return self.data[key]


storage = SmokeStorage()
from fixture_integrations import install as install_integration_fixtures  # noqa: E402

install_integration_fixtures(storage)
app.dependency_overrides[get_storage] = lambda: storage
with TestClient(app, headers={"origin": os.environ["APP_ORIGIN"]}) as client:
    session = client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@example.com",
            "password": "smoke-only-password",
        },
    )
    session.raise_for_status()
    source = client.post(
        f"/api/v1/projects/{project.id}/documents/manual",
        json={"title": "Synthetic currency scope", "text": "Checkout accepts USD payments only."},
        headers={"X-CSRF-Token": session.json()["csrf_token"], "Idempotency-Key": str(uuid4())},
    )
    source.raise_for_status()
    run_parse(SessionLocal, storage, source.json()["job_id"])
    project_id = project.id
    version_id = source.json()["version_id"]
    spans = client.get(f"/api/v1/projects/{project_id}/versions/{version_id}/spans").json()["items"]
    source_quote = "Checkout accepts USD payments only."
    source_span = next(span for span in spans if source_quote in span["text"])
    csrf_headers = {"X-CSRF-Token": session.json()["csrf_token"]}
    requirement = client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={
            "code": "REQ-003",
            "title": "USD-only checkout",
            "content": source_quote,
            "source_version_id": version_id,
            "source_span_id": source_span["id"],
            "source_quote": source_quote,
        },
        headers={**csrf_headers, "Idempotency-Key": str(uuid4())},
    )
    requirement.raise_for_status()
    requirement_id = requirement.json()["id"]
    client.post(
        f"/api/v1/projects/{project_id}/requirements/{requirement_id}/approve",
        json={"expected_version": 1},
        headers=csrf_headers,
    ).raise_for_status()
    requirement_version_id = requirement.json()["versions"][0]["id"]
    baseline = client.post(
        f"/api/v1/projects/{project_id}/baselines",
        json={"requirement_version_ids": [requirement_version_id]},
        headers={**csrf_headers, "Idempotency-Key": str(uuid4())},
    )
    baseline.raise_for_status()


from app import (  # noqa: E402
    assistant_service,
    workflow_explanations,
)
from app.domains.delivery import delivery_intelligence_service  # noqa: E402
from app.domains.evidence import evidence_discovery  # noqa: E402
from app.domains.evaluation import evaluation_service  # noqa: E402
from app.domains.reporting import executive_report  # noqa: E402
from app.domains.recovery import recovery_service  # noqa: E402
from app.domains.requirements import requirement_quality_service  # noqa: E402
from app.domains.sources.extraction import run_extraction  # noqa: E402
from app.domains.sources.source_models import ParseJob  # noqa: E402
from app.grounded_analysis import DECOMPOSITION_PROMPT, run_analysis  # noqa: E402
from app.jobs.operation_jobs import execute_with  # noqa: E402
from app.operation_models import Operation  # noqa: E402
from sqlalchemy import select  # noqa: E402

# Test-only executor exercises durable DB commands without pretending to test Redis/RQ.
stop_jobs = Event()
run_id = os.environ.get("PLAYWRIGHT_RUN_ID", "local")
if re.fullmatch(r"[a-zA-Z0-9-]{1,80}", run_id) is None:
    raise RuntimeError("PLAYWRIGHT_RUN_ID must contain only letters, digits, and hyphens")
fault_dir = root / ".cache" / "playwright-provider-faults" / run_id
fault_dir.mkdir(parents=True, exist_ok=True)


def apply_provider_fault(kind):
    """Fault injection confined to this disposable test adapter, never application providers."""
    import json
    import time

    from app.ai_gateway import GatewayUnavailable

    for fault_path in sorted(fault_dir.glob("*.json")):
        try:
            fault = json.loads(fault_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        if fault.get("kind") != kind:
            continue
        claimed_path = fault_path.with_name(f"{fault_path.stem}.claimed")
        try:
            with claimed_path.open("x", encoding="utf-8"):
                pass
        except FileExistsError:
            continue
        if fault.get("action") == "fail":
            raise GatewayUnavailable(
                "Injected synthetic provider outage",
                category="temporarily_unavailable",
                retryable=True,
            )
        if fault.get("action") == "pause":
            release_path = fault_path.with_name(f"{fault_path.stem}.release")
            done_path = fault_path.with_name(f"{fault_path.stem}.done")
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline and not stop_jobs.is_set():
                if release_path.exists():
                    break
                stop_jobs.wait(0.05)
            done_path.write_text("done", encoding="utf-8")
            return


def fixture_extraction(prompt):
    import json

    apply_provider_fault("extraction")

    spans = json.loads(prompt.split("SOURCE PASSAGES:\n", 1)[1])
    if len(spans) != 1 or spans[0]["text"] != "Checkout accepts USD payments only.":
        raise ValueError("Unknown synthetic extraction fixture")
    return json.dumps(
        {
            "requirements": [
                {
                    "title": "Extracted currency proposal",
                    "content": spans[0]["text"],
                    "span_id": spans[0]["id"],
                    "quote": spans[0]["text"],
                    "kind": "functional",
                    "acceptance_criteria": "Checkout accepts USD only.",
                }
            ]
        }
    )


def fixture_analysis(prompt):
    apply_provider_fault("analysis")
    import json

    if prompt.startswith(DECOMPOSITION_PROMPT):
        data = json.loads(prompt[len(DECOMPOSITION_PROMPT) :])
        request = data["request"]
        if request == "Add EUR and GBP checkout." or request.startswith(
            "Add EUR and GBP checkout.\n"
            "Jira recorded work; status is not verification of delivery.\n"
            "Add EUR and GBP checkout."
        ):
            sentence = "Add EUR and GBP checkout."
            return json.dumps({"requests": [{"start": 0, "end": len(sentence), "text": sentence}]})
        if request == "Add EUR and GBP checkout. Also allow guest checkout.":
            first = "Add EUR and GBP checkout."
            second = "Also allow guest checkout."
            return json.dumps(
                {
                    "requests": [
                        {"start": 0, "end": len(first), "text": first},
                        {
                            "start": len(first) + 1,
                            "end": len(first) + 1 + len(second),
                            "text": second,
                        },
                    ]
                }
            )
        if request == "Let's schedule a call next Tuesday.":
            return json.dumps({"requests": []})
        raise ValueError("Unknown synthetic analysis fixture")

    data = json.loads(prompt[prompt.index('{"request":') :])
    if data["request"] == "Also allow guest checkout.":
        raise ValueError("Synthetic per-request failure")
    if (
        data["request"] != "Add EUR and GBP checkout."
        or len(data["evidence"]) != 1
        or data["evidence"][0]["source_quote"] != "Checkout accepts USD payments only."
    ):
        raise ValueError("Unknown synthetic analysis fixture")
    return json.dumps(
        {
            "findings": [
                {
                    "classification": "CONFLICT",
                    "summary": "Synthetic grounded proposal for browser testing.",
                    "input_quote": data["request"],
                    "requirement_version_id": data["evidence"][0]["id"],
                    "evidence_quote": data["evidence"][0]["source_quote"],
                }
            ]
        }
    )


def fixture_embeddings(inputs):
    return [[1.0, *([0.0] * 1023)] for _ in inputs]


class FixtureQualityProvider:
    observations = [{"attempt": 1, "model": "smoke-quality-fixture", "status": 200, "usage": None}]
    should_continue = None

    def complete(self, prompt, **_kwargs):
        import json

        apply_provider_fault("quality")

        requirements = json.loads(prompt.split("REQUIREMENT RECORDS:\n", 1)[1])
        findings = []
        if requirements:
            row = requirements[0]
            source_text = str(row["content"])
            quote = source_text[: min(len(source_text), 160)]
            findings.append(
                {
                    "category": "missing_acceptance_criteria",
                    "severity": "medium",
                    "requirement_ids": [row["requirement_id"]],
                    "citations": [{"requirement_id": row["requirement_id"], "quote": quote}],
                    "summary": "The requirement does not specify an observable acceptance check.",
                    "recommendation": (
                        "Add a measurable outcome and a concrete pass/fail condition."
                    ),
                }
            )
        return json.dumps({"findings": findings})


requirement_quality_service.get_ai_provider = lambda _provider: FixtureQualityProvider()


class FixtureExecutiveReportProvider:
    observations = [
        {"attempt": 1, "model": "smoke-executive-report-fixture", "status": 200, "usage": None}
    ]
    should_continue = None

    def complete(self, prompt, **_kwargs):
        import json

        records = json.loads(prompt.split("FROZEN PROJECT RECORDS:\n", 1)[1])
        requirement = next(row for row in records if row["record_type"] == "approved_requirement")
        citation = {
            "record_id": requirement["record_id"],
            "quote": requirement["text"][:160],
        }
        return json.dumps(
            {
                "factual_project_status": [
                    {
                        "text": "The approved scope includes the cited requirement.",
                        "citations": [citation],
                    }
                ],
                "ai_recommendations": [
                    {
                        "text": "Review delivery evidence as the project progresses.",
                        "citations": [citation],
                    }
                ],
            }
        )


executive_report.get_ai_provider = lambda _provider: FixtureExecutiveReportProvider()


class FixtureWorkflowExplanationProvider:
    observations = [{"attempt": 1, "model": "smoke-workflow-explanation-fixture", "status": 200}]
    should_continue = None

    def complete(self, prompt, **_kwargs):
        import json

        if "change_impact_and_dependencies" in prompt:
            explanation = "Synthetic AI interpretation of recorded task dependencies."
        elif "deterministic_project_risk" in prompt:
            explanation = "Synthetic provider interpretation of the recorded risk signal."
        else:
            explanation = "Synthetic AI explanation of the recorded deterministic values."
        return json.dumps({"explanation": explanation})


workflow_explanations.get_ai_provider = lambda _provider: FixtureWorkflowExplanationProvider()


class FixtureDeliveryProvider:
    observations = [{"attempt": 1, "model": "smoke-delivery-fixture", "status": 200}]
    should_continue = None

    def complete(self, prompt, **_kwargs):
        import json

        marker = "Explain these bounded evidence coverage records:\n"
        records = json.loads(prompt.split(marker, 1)[1])
        findings = []
        for row in records:
            findings.append(
                {
                    "requirement_version_id": row["requirement_version_id"],
                    "assessment": row["assessment"],
                    "explanation": (
                        "Synthetic provider interpretation of recorded delivery evidence."
                    ),
                    "supporting_evidence_ids": row["supporting_evidence_ids"],
                    "contradictory_evidence_ids": row["contradictory_evidence_ids"],
                    "missing_evidence": row["missing_evidence"],
                    "next_action": "Review the cited evidence against the approved requirement.",
                }
            )
        return json.dumps({"findings": findings})


delivery_intelligence_service.get_ai_provider = lambda _provider=None: FixtureDeliveryProvider()


class FixtureEvidenceDiscoveryProvider:
    observations = [{"attempt": 1, "model": "smoke-evidence-discovery-fixture", "status": 200}]
    should_continue = None

    def embed_many(self, inputs, **_kwargs):
        return [[1.0, *([0.0] * 1023)] for _ in inputs]

    def complete(self, prompt, **_kwargs):
        import json

        apply_provider_fault("discovery")

        request = json.loads(prompt.split(evidence_discovery.PROMPT, 1)[1])
        candidates = request["candidates"]
        if not candidates:
            return json.dumps({"suggestions": []})
        candidate = candidates[0]
        text = str(candidate["text"])
        quote = "USD checkout rejected" if "USD checkout rejected" in text else text[:120]
        return json.dumps(
            {
                "suggestions": [
                    {
                        "artifact_id": candidate["id"],
                        "explanation": "Synthetic provider found a relevant test record.",
                        "quote": quote,
                    }
                ]
            }
        )


evidence_discovery.get_ai_provider = lambda _provider: FixtureEvidenceDiscoveryProvider()


class FixtureAssistantProvider:
    observations = [{"attempt": 1, "model": "smoke-assistant-fixture", "status": 200}]
    should_continue = None

    def embed_many(self, inputs, **_kwargs):
        return [[1.0, *([0.0] * 1023)] for _ in inputs]

    def complete(self, prompt, **_kwargs):
        import json

        request = json.loads(prompt.split("QUESTION AND RECORDS:\n", 1)[1])
        records = request["records"]
        if not records:
            return json.dumps({"statements": [], "insufficient_evidence": True})
        # The browser scope-question contract requires a scope citation. Equal
        # fixture embeddings can otherwise put a later test artifact first.
        # Select only actual retrieved records; never manufacture evidence.
        record = next(
            (row for row in records if row["code"] in {"source_document", "requirement"}),
            records[0],
        )
        return json.dumps(
            {
                "statements": [
                    {
                        "text": "Synthetic answer grounded in the saved project record.",
                        "record_id": record["id"],
                        "quote": record["content"][:240],
                    }
                ],
                "insufficient_evidence": False,
            }
        )


assistant_service.get_ai_provider = lambda _provider: FixtureAssistantProvider()


class FixtureRecoveryProvider:
    observations = [{"attempt": 1, "model": "smoke-recovery-fixture", "status": 200}]
    should_continue = None

    def complete(self, _prompt, **_kwargs):
        import json

        return json.dumps(
            {
                "corrective_actions": ["Review the recorded evidence gap."],
                "suggested_tasks": [
                    {
                        "title": "Review delivery evidence",
                        "description": "Review evidence for the approved requirement.",
                        "acceptance_criteria": "A lead records the evidence review outcome.",
                        "requirement_ids": [],
                        "evidence_ids": [],
                    }
                ],
                "clarification_questions": ["Which evidence record should be reviewed first?"],
                "draft_client_update": None,
                "missing_information": ["Current delivery evidence"],
            }
        )


recovery_service.get_ai_provider = lambda _provider: FixtureRecoveryProvider()


class FixtureEvaluationProvider:
    observations = [{"attempt": 1, "model": "smoke-evaluation-fixture", "status": 200}]
    should_continue = None

    def embed_many(self, inputs, *, model, dimensions):
        return [[1.0, *([0.0] * (dimensions - 1))] for _ in inputs]

    def complete(self, prompt, **_kwargs):
        import json

        apply_provider_fault("evaluation")
        payload = json.loads(prompt[prompt.index('{"request":') :])
        request = str(payload["request"])
        evidence = payload["evidence"][0]
        return json.dumps(
            {
                "findings": [
                    {
                        "classification": "IN_SCOPE",
                        "summary": "Synthetic evaluation proposal for fixture acceptance.",
                        "input_quote": request,
                        "requirement_version_id": evidence["id"],
                        "evidence_quote": evidence["source_quote"],
                    }
                ]
            }
        )


evaluation_service.get_ai_provider = lambda _provider: FixtureEvaluationProvider()


def execute_smoke_jobs():
    while not stop_jobs.wait(0.2):
        with SessionLocal() as db:
            parse_ids = list(db.scalars(select(ParseJob.id).where(ParseJob.status == "queued")))
            operation_ids = list(
                db.execute(select(Operation.id, Operation.kind).where(Operation.status == "queued"))
            )
        for job_id in parse_ids:
            run_parse(SessionLocal, storage, job_id)
        for operation_id, kind in operation_ids:
            if kind == "extraction":
                run_extraction(SessionLocal, operation_id, fixture_extraction)
            elif kind == "analysis":
                run_analysis(SessionLocal, operation_id, fixture_analysis, fixture_embeddings)
            else:
                execute_with(SessionLocal, operation_id)


job_thread = Thread(target=execute_smoke_jobs, daemon=True)
job_thread.start()

try:
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=int(os.environ.get("SMOKE_API_PORT", "8001")),
        access_log=False,
    )
finally:
    stop_jobs.set()
    job_thread.join()
    shutil.rmtree(fault_dir, ignore_errors=True)
    engine.dispose()
    temporary.cleanup()
    if postgres_url:
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin_engine.dispose()
