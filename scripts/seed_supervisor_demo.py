"""Create repeatable synthetic ShopFlow demonstrations through the local API."""

from __future__ import annotations

import argparse
import getpass
import os
import re
import time
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
SCOPE_PATH = ROOT / "datasets" / "synthetic_project" / "scope.md"
PROJECT_NAME = "ShopFlow — E-commerce Platform Development"
PROJECT_DESCRIPTION = "Synthetic supervisor demonstration project."
REQUIREMENT_TITLE = "USD-only checkout"
REQUIREMENT_TEXT = "Checkout accepts USD payments only."
PROJECT_KEY = "supervisor-shopflow-v1-project"
SOURCE_KEY = "supervisor-shopflow-v1-scope"
REQUIREMENT_KEY = "supervisor-shopflow-v1-requirement"
BASELINE_KEY = "supervisor-shopflow-v1-baseline"
PARSE_TIMEOUT_SECONDS = 120


class DemoSeedError(RuntimeError):
    pass


class ApiClient(Protocol):
    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]: ...


def require_local_url(value: str) -> str:
    parsed = urlsplit(value)
    local_host = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    compose_api = (
        parsed.hostname == "api"
        and parsed.port == 8000
        and os.environ.get("DELIVERYGAP_DEMO_COMPOSE") == "1"
    )
    if (
        parsed.scheme != "http"
        or (not local_host and not compose_api)
        or parsed.port is None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise DemoSeedError(
            "The demo seeder only accepts an explicit local HTTP API URL, "
            "such as http://localhost:8000 or the isolated Compose API service."
        )
    return value.rstrip("/")


class DemoApi:
    def __init__(self, base_url: str, origin: str, namespace: str = "") -> None:
        self.client = httpx.Client(base_url=base_url, timeout=15, follow_redirects=False)
        self.origin = origin
        self.csrf_token = ""
        self.namespace = namespace

    def close(self) -> None:
        self.client.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        headers = {"Origin": self.origin}
        if method not in {"GET", "HEAD"}:
            headers["X-CSRF-Token"] = self.csrf_token
        if idempotency_key:
            headers["Idempotency-Key"] = self.namespace + idempotency_key
        if self.namespace and method == "POST" and path == "/api/v1/projects" and body:
            body = {**body, "name": str(body["name"]) + " (" + self.namespace.rstrip("-") + ")"}
        response = self.client.request(method, path, json=body, headers=headers)
        if not response.is_success:
            raise DemoSeedError(f"{method} {path} returned HTTP {response.status_code}.")
        if not response.content:
            return {}
        result = response.json()
        if not isinstance(result, dict):
            raise DemoSeedError(f"{method} {path} returned an unexpected response.")
        return result

    def sign_in(self, email: str, password: str) -> None:
        result = self.request(
            "POST",
            "/api/v1/auth/login",
            body={"email": email, "password": password},
        )
        csrf_token = result.get("csrf_token")
        if not isinstance(csrf_token, str) or not csrf_token:
            raise DemoSeedError("The API login response did not include a CSRF token.")
        self.csrf_token = csrf_token


def namespace_for_existing_demo(projects: list[dict[str, Any]]) -> str:
    namespace = ""
    matches = 0
    namespaced_name = re.compile(re.escape(PROJECT_NAME) + r" \(demo-([0-9a-f]{8})\)")

    for project in projects:
        name = project.get("name")
        description = project.get("description")
        if name == PROJECT_NAME:
            if description != PROJECT_DESCRIPTION:
                raise DemoSeedError(
                    "A project already uses the demo project name with different details; "
                    "no records were changed."
                )
            matches += 1
            namespace = ""
            continue
        if description != PROJECT_DESCRIPTION or not isinstance(name, str):
            continue
        match = namespaced_name.fullmatch(name)
        if match:
            matches += 1
            namespace = f"demo-{match.group(1)}-"

    if matches > 1:
        raise DemoSeedError(
            "Multiple synthetic demo projects were found; select one in the app before seeding."
        )
    return namespace


def configure_demo_namespace(api: DemoApi) -> None:
    projects: list[dict[str, Any]] = []
    page = 1
    while True:
        result = api.request(
            "GET",
            f"/api/v1/projects?page={page}&page_size=100&status=all",
        )
        items = result.get("items")
        total = result.get("total")
        if not isinstance(items, list) or not isinstance(total, int):
            raise DemoSeedError(
                "The API returned an invalid project listing; no records were changed."
            )
        projects.extend(item for item in items if isinstance(item, dict))
        if len(projects) >= total or not items:
            break
        page += 1

    api.namespace = namespace_for_existing_demo(projects)


def wait_for_source(api: ApiClient, project_id: str, version_id: str) -> None:
    deadline = time.monotonic() + PARSE_TIMEOUT_SECONDS
    path = f"/api/v1/projects/{project_id}/versions/{version_id}/job"
    while time.monotonic() < deadline:
        job = api.request("GET", path)
        status = job.get("status")
        if status == "succeeded":
            return
        if status == "failed":
            raise DemoSeedError(
                "ShopFlow source processing failed. Check the local worker and retry "
                "the source in the app."
            )
        time.sleep(1)
    raise DemoSeedError("Timed out waiting for ShopFlow source processing. Check the local worker.")


def seed(api: ApiClient) -> dict[str, Any]:
    project = api.request(
        "POST",
        "/api/v1/projects",
        body={"name": PROJECT_NAME, "description": PROJECT_DESCRIPTION},
        idempotency_key=PROJECT_KEY,
    )
    project_id = project.get("id")
    if not isinstance(project_id, str) or not project_id:
        raise DemoSeedError("The API did not return the ShopFlow project identity.")

    source = api.request(
        "POST",
        f"/api/v1/projects/{project_id}/documents/manual",
        body={
            "title": "ShopFlow Checkout — fictional scope v1",
            "kind": "scope",
            "text": SCOPE_PATH.read_text(encoding="utf-8"),
        },
        idempotency_key=SOURCE_KEY,
    )
    version_id = source.get("version_id")
    if not isinstance(version_id, str) or not version_id:
        raise DemoSeedError("The API did not return the ShopFlow source version.")
    wait_for_source(api, project_id, version_id)

    spans_result = api.request("GET", f"/api/v1/projects/{project_id}/versions/{version_id}/spans")
    spans = spans_result.get("items")
    if not isinstance(spans, list):
        raise DemoSeedError("The API did not return ShopFlow source passages.")
    matching_spans = [
        span
        for span in spans
        if isinstance(span, dict) and REQUIREMENT_TEXT in str(span.get("text", ""))
    ]
    if len(matching_spans) != 1:
        raise DemoSeedError(
            "Expected exactly one parsed scope passage containing the USD-only requirement."
        )
    span_id = matching_spans[0].get("id")
    if not isinstance(span_id, str) or not span_id:
        raise DemoSeedError("The source passage did not include its canonical identity.")

    created_requirement = api.request(
        "POST",
        f"/api/v1/projects/{project_id}/requirements",
        body={
            "code": "REQ-003",
            "title": REQUIREMENT_TITLE,
            "content": REQUIREMENT_TEXT,
            "source_version_id": version_id,
            "source_span_id": span_id,
            "source_quote": REQUIREMENT_TEXT,
        },
        idempotency_key=REQUIREMENT_KEY,
    )
    requirement_id = created_requirement.get("id")
    if not isinstance(requirement_id, str) or not requirement_id:
        raise DemoSeedError("The API did not return the ShopFlow requirement identity.")
    requirement = api.request(
        "GET",
        f"/api/v1/projects/{project_id}/requirements/{requirement_id}",
    )
    versions = requirement.get("versions")
    if not isinstance(versions, list) or not versions:
        raise DemoSeedError("The API did not return the current ShopFlow requirement version.")
    current_version = next(
        (
            version
            for version in versions
            if isinstance(version, dict) and version.get("version_number") == 1
        ),
        None,
    )
    if not isinstance(current_version, dict):
        raise DemoSeedError("The ShopFlow requirement has no first version.")
    requirement_version_id = current_version.get("id")
    if not isinstance(requirement_version_id, str) or not requirement_version_id:
        raise DemoSeedError("The ShopFlow requirement version has no identity.")

    if current_version.get("status") == "draft":
        api.request(
            "POST",
            f"/api/v1/projects/{project_id}/requirements/{requirement_id}/approve",
            body={"expected_version": 1},
        )
    elif current_version.get("status") != "approved":
        raise DemoSeedError("The ShopFlow requirement is not in an approvable state.")

    baseline = api.request(
        "POST",
        f"/api/v1/projects/{project_id}/baselines",
        body={"requirement_version_ids": [requirement_version_id]},
        idempotency_key=BASELINE_KEY,
    )
    if baseline.get("number") != 1 or len(baseline.get("items", [])) != 1:
        raise DemoSeedError("The API did not create the expected one-item ShopFlow B1.")
    print("ShopFlow demo project is ready with its cited REQ-003 and one-item B1.")
    return {
        "project_id": project_id,
        "source_version_id": version_id,
        "requirement_version_id": requirement_version_id,
        "baseline": baseline,
    }


def wait_for_operation(api: ApiClient, base: str, operation_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + PARSE_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        operation = api.request("GET", f"{base}/operations/{operation_id}")
        if operation.get("status") == "succeeded":
            return operation
        if operation.get("status") in {"failed", "cancelled", "partial"}:
            raise DemoSeedError("Showcase report did not succeed. Inspect its job in the app.")
        time.sleep(1)
    raise DemoSeedError("Timed out waiting for the showcase report. Check the local worker.")


def seed_complete(api: ApiClient) -> dict[str, Any]:
    """Add the full fictional agreement and scripted review/evidence examples; never send to AI."""
    context = seed(api)
    base = f"/api/v1/projects/{context['project_id']}"
    source_id = context["source_version_id"]
    spans = api.request("GET", f"{base}/versions/{source_id}/spans")["items"]
    versions = {"REQ-003": context["requirement_version_id"]}
    requirements = {
        "REQ-001": (
            "Email registration and sign-in",
            "User registers and signs in with email/password.",
        ),
        "REQ-002": ("USD cart totals", "Cart shows item prices and subtotal in USD."),
        "REQ-004": ("Order confirmation email", "Users receive an order confirmation email."),
        "REQ-005": ("Password reset expiry", "Password-reset links expire after 30 minutes."),
    }
    for code, (title, content) in requirements.items():
        matches = [span for span in spans if content in span["text"]]
        if len(matches) != 1:
            raise DemoSeedError(f"Expected one exact source passage for {code}.")
        created = api.request(
            "POST",
            f"{base}/requirements",
            body={
                "code": code,
                "title": title,
                "content": content,
                "source_version_id": source_id,
                "source_span_id": matches[0]["id"],
                "source_quote": content,
            },
            idempotency_key=f"showcase-v1-{code}",
        )
        current = api.request("GET", f"{base}/requirements/{created['id']}")
        version = next(v for v in current["versions"] if v["version_number"] == 1)
        if version["status"] == "draft":
            api.request(
                "POST", f"{base}/requirements/{created['id']}/approve", body={"expected_version": 1}
            )
        elif version["status"] != "approved":
            raise DemoSeedError(f"{code} is no longer approvable; existing review was preserved.")
        versions[code] = version["id"]
    baseline = api.request(
        "POST",
        f"{base}/baselines",
        body={
            "requirement_version_ids": [versions[code] for code in sorted(versions)],
        },
        idempotency_key="showcase-v1-full-baseline",
    )

    cases = [
        (
            "CONFLICT",
            "Add EUR and GBP checkout.",
            "REQ-003",
            REQUIREMENT_TEXT,
            "The requested currencies conflict with the explicit USD-only condition.",
            "confirmed",
        ),
        (
            "IN_SCOPE",
            "Keep password-reset links expiring after 30 minutes.",
            "REQ-005",
            requirements["REQ-005"][1],
            "The request repeats the approved expiry requirement.",
            "confirmed",
        ),
        (
            "POTENTIAL_SCOPE_ADDITION",
            "Add SMS order confirmations as well as email.",
            "REQ-004",
            requirements["REQ-004"][1],
            "SMS appears to extend the cited email requirement; "
            "review other agreements before committing.",
            None,
        ),
        (
            "AMBIGUOUS",
            "Make checkout faster.",
            None,
            None,
            "Clarify the target latency, workload, and acceptance criteria.",
            "clarification_requested",
        ),
        (
            "INSUFFICIENT_EVIDENCE",
            "Does the signed agreement include admin refunds?",
            None,
            None,
            "The five approved requirements do not establish refund scope. "
            "Obtain supporting agreement evidence.",
            None,
        ),
    ]
    for classification, request, code, quote, reasoning, decision in cases:
        run = api.request(
            "POST",
            f"{base}/manual-analysis",
            body={
                "baseline_id": baseline["id"],
                "input_text": request,
                "classification": classification,
                "summary": f"Synthetic scripted demonstration; not an AI prediction. {reasoning}",
                "requirement_version_id": versions[code] if code else None,
                "evidence_quote": quote,
            },
            idempotency_key=f"showcase-v1-{classification}",
        )
        # Read current state: idempotency replay returns the original, pre-review response.
        current = api.request("GET", f"{base}/analysis/{run['id']}")
        finding = current["findings"][0]
        if decision and finding["review_status"] == "pending":
            api.request(
                "POST",
                f"{base}/findings/{finding['id']}/decision",
                body={
                    "decision": decision,
                    "expected_status": "pending",
                    "expected_revision": finding["revision"],
                },
            )

    artifacts = [
        (
            "TASK-12",
            "task",
            "Implement checkout currency selector",
            "in_progress",
            "REQ-003",
            False,
        ),
        ("TASK-15", "task", "Send order confirmation emails", "done", "REQ-004", False),
        ("TASK-19", "task", "Implement admin refunds", "backlog", None, False),
        ("TEST-3", "test", "USD checkout total", "pass", "REQ-003", True),
        ("TEST-5", "test", "Confirmation email", "pass", "REQ-004", True),
        (
            "PR-RESET-17",
            "pull_request",
            "Implement password reset email flow",
            "merged",
            "REQ-005",
            True,
        ),
        ("TEST-RESET-EMAIL", "test", "Password reset email delivery", "failed", "REQ-005", True),
    ]
    for external_id, kind, title, status, code, accept in artifacts:
        body: dict[str, Any] = {
            "external_id": external_id,
            "kind": kind,
            "title": title,
            "status": status,
            "description": "Fictional showcase evidence. Not a real execution or delivery claim.",
        }
        if kind == "test":
            body.update(executed_at="2026-10-26T09:00:00Z", environment="Synthetic showcase")
        artifact = api.request(
            "POST", f"{base}/artifacts", body=body, idempotency_key=f"showcase-v1-{external_id}"
        )
        if code:
            api.request(
                "POST",
                f"{base}/traceability/links",
                body={
                    "artifact_id": artifact["id"],
                    "requirement_version_id": versions[code],
                    "accept": accept,
                    "expected_artifact_revision": artifact["revision"],
                },
                idempotency_key=f"showcase-v1-link-{external_id}",
            )
    queued = api.request(
        "POST",
        f"{base}/reports",
        body={"baseline_id": baseline["id"]},
        idempotency_key="showcase-v1-report",
    )
    completed = wait_for_operation(api, base, queued["id"])
    print(f"Complete synthetic showcase: /projects/{context['project_id']}")
    print(
        f"Use B{baseline['number']}: 5 requirements, 5 manual proposals, "
        "7 artifacts, and a frozen report."
    )
    print(
        "The password-reset requirement has a merged PR plus a failed email-delivery "
        "test; Delivery Intelligence should flag that contradiction."
    )
    print(
        "All review/evidence examples are scripted fiction, not live AI or real delivery results."
    )
    return {**context, "showcase_baseline": baseline, "report_operation": completed}


def seed_agency(api: ApiClient, context: dict[str, Any]) -> None:
    """Only synthetic planning records; does not make provider calls or review decisions."""
    base = f"/api/v1/projects/{context['project_id']}"
    client = api.request(
        "POST",
        "/api/v1/clients",
        body={
            "name": "ShopFlow — Synthetic demo client",
            "contact_email": "shopflow@example.com",
            "notes": "Fictional demonstration contact, not a real client.",
        },
        idempotency_key="agency-demo-client",
    )
    current = api.request("GET", base + "/plan")
    if current["revision"] == 0:
        api.request(
            "PUT",
            base + "/plan",
            body={
                "client_id": client["id"],
                "start_date": "2026-10-01",
                "target_date": "2026-12-01",
                "revision": 0,
            },
        )
    milestone = api.request(
        "POST",
        base + "/milestones",
        body={"title": "Synthetic checkout acceptance", "due_date": "2026-12-01"},
        idempotency_key="agency-demo-milestone",
    )
    for index, title in enumerate(
        [
            "Review checkout acceptance criteria",
            "Verify currency delivery evidence",
            "Prepare client review report",
        ],
        1,
    ):
        api.request(
            "POST",
            base + "/tasks",
            body={
                "title": title,
                "description": "Synthetic planning example; no delivery completion is asserted.",
                "milestone_id": milestone["id"],
                "status": "todo",
                "priority": "high" if index == 1 else "medium",
                "due_date": "2026-11-25",
                "acceptance_criteria": (
                    "Inspect linked requirement and source evidence before recording a decision."
                ),
            },
            idempotency_key=f"agency-demo-task-{index}",
        )
    print("Synthetic client, project dates, milestone and three planning tasks are ready.")


def seed_acceptance(api: ApiClient, context: dict[str, Any]) -> None:
    """Explicit fictional assumptions and drafts; no inference or human decisions."""
    base = f"/api/v1/projects/{context['project_id']}"
    current = api.request("GET", base + "/plan")
    if current.get("internal_hourly_cost") is None:
        fields = {
            key: current.get(key)
            for key in (
                "client_id",
                "start_date",
                "target_date",
                "budget_amount",
                "internal_hourly_cost",
                "billing_hourly_rate",
                "approved_change_fees",
                "revision",
            )
        }
        fields.update(internal_hourly_cost="40.00", billing_hourly_rate="100.00")
        api.request("PUT", base + "/plan", body=fields)
    first = api.request(
        "POST",
        base + "/tasks",
        body={
            "title": "Synthetic: repair reset-email delivery",
            "estimated_days": 3,
            "description": "Fictional assumption: three working days, not an AI estimate.",
            "status": "todo",
        },
        idempotency_key="acceptance-task-repair-v1",
    )
    api.request(
        "POST",
        base + "/tasks",
        body={
            "title": "Synthetic: rerun email acceptance",
            "estimated_days": 2,
            "description": "Fictional presentation assumption: two working days after repair.",
            "depends_on_id": first["id"],
            "status": "todo",
        },
        idempotency_key="acceptance-task-retest-v1",
    )
    existing = api.request("GET", base + "/scenarios")
    if not any(row.get("inputs", {}).get("task_id") == first["id"] for row in existing):
        api.request(
            "POST",
            base + "/scenarios",
            body={
                "scenario_type": "delay_task",
                "task_id": first["id"],
                "days": 2,
            },
        )
    baseline = context.get("showcase_baseline", context["baseline"])
    risks = api.request("POST", base + "/risks/refresh", body={"baseline_id": baseline["id"]})
    risk = next((row for row in risks if row["status"] == "open"), None)
    if risk:
        api.request(
            "POST",
            base + "/recovery",
            body={"risk_id": risk["id"]},
            idempotency_key="acceptance-recovery-" + risk["id"],
        )
    print("Fictional assumptions: internal cost 40/hour and billing 100/hour if previously blank.")
    print("Scenario and recovery draft prepared. No approvals, fees, AI results or labels seeded.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--complete", action="store_true", help="Add the full synthetic showcase")
    parser.add_argument(
        "--acceptance",
        action="store_true",
        help="Add explicit fictional rates, duration assumptions and recovery drafts",
    )
    parser.add_argument(
        "--agency", action="store_true", help="Add synthetic client, milestone and planning tasks"
    )
    args = parser.parse_args()
    base_url = require_local_url(os.environ.get("DELIVERYGAP_API_URL", "http://localhost:8000"))
    email = os.environ.get("SEED_ADMIN_EMAIL", "admin@deliverygap.example.com")
    password = os.environ.get("SEED_ADMIN_PASSWORD") or getpass.getpass(
        f"Password for local workspace administrator ({email}): "
    )
    if not password:
        raise SystemExit("A local workspace administrator password is required.")
    origin = os.environ.get("APP_ORIGIN", "http://localhost:3000")
    api = DemoApi(base_url, origin)
    try:
        api.sign_in(email, password)
        configure_demo_namespace(api)
        if args.complete:
            context = seed_complete(api)
        else:
            context = seed(api)
        if args.agency:
            seed_agency(api, context)
        if args.acceptance:
            seed_acceptance(api, context)
        print(
            "Demonstration mode: synthetic/project-seeded data; no live AI or external integration "
            "was used unless a separate, explicit consent and connection workflow was completed."
        )
    finally:
        api.close()


if __name__ == "__main__":
    try:
        main()
    except (DemoSeedError, httpx.HTTPError, OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
