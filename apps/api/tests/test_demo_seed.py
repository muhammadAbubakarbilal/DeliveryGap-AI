import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from app.domains.sources.source_parsers import parse_original

from scripts import seed_supervisor_demo as demo


def test_production_startup_does_not_run_demo_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.main as main
    import app.seed as seed

    calls: list[str] = []

    monkeypatch.setattr(
        main,
        "get_settings",
        lambda: SimpleNamespace(app_environment="production"),
    )
    monkeypatch.setattr(main, "warm_pool", lambda: calls.append("warm_pool"))
    monkeypatch.setattr(seed, "main", lambda: calls.append("seed"))

    async def run_lifespan() -> None:
        async with main.lifespan(main.app):
            return

    asyncio.run(run_lifespan())

    assert calls == ["warm_pool"]


def test_fastapi_lifespan_does_not_call_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    seed_calls: list[str] = []

    import app.seed as seed_module

    for attr in dir(seed_module):
        value = getattr(seed_module, attr)
        if callable(value) and not attr.startswith("_"):
            original = value
            monkeypatch.setattr(
                seed_module,
                attr,
                lambda *args, _orig=original, _name=attr, **kwargs: (
                    seed_calls.append(_name) or _orig(*args, **kwargs)
                ),
            )

    from app.main import app
    from fastapi.testclient import TestClient

    with TestClient(app):
        pass

    assert seed_calls == [], (
        "Seed functions must not be called during FastAPI startup. "
        f"Called: {seed_calls}"
    )


class FakeApi:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any] | None, str | None]] = []
        self.requirement_status = "draft"

    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append((method, path, body, idempotency_key))
        if path == "/api/v1/projects":
            return {"id": "project-id"}
        if path.endswith("/documents/manual"):
            return {"version_id": "source-version-id"}
        if path.endswith("/versions/source-version-id/job"):
            return {"status": "succeeded"}
        if path.endswith("/versions/source-version-id/spans"):
            return {
                "items": [
                    {
                        "id": "source-span-id",
                        "text": "REQ-003: Checkout accepts USD payments only.",
                    }
                ]
            }
        if method == "POST" and path.endswith("/requirements"):
            return {
                "id": "requirement-id",
                "versions": [
                    {
                        "id": "requirement-version-id",
                        "version_number": 1,
                        "status": "draft",
                    }
                ],
            }
        if method == "GET" and path.endswith("/requirements/requirement-id"):
            return {
                "id": "requirement-id",
                "versions": [
                    {
                        "id": "requirement-version-id",
                        "version_number": 1,
                        "status": self.requirement_status,
                    }
                ],
            }
        if method == "POST" and path.endswith("/requirements/requirement-id/approve"):
            self.requirement_status = "approved"
            return {}
        if path.endswith("/baselines"):
            return {"number": 1, "items": [{"requirement_version_id": "requirement-version-id"}]}
        return {}


def test_demo_seed_uses_the_api_to_publish_cited_single_item_baseline() -> None:
    api = FakeApi()

    demo.seed(api)

    assert api.calls[0][3] == demo.PROJECT_KEY
    source_call = next(call for call in api.calls if call[1].endswith("/documents/manual"))
    assert source_call[2] is not None
    assert "REQ-003" in source_call[2]["text"]
    requirement_call = next(call for call in api.calls if call[1].endswith("/requirements"))
    assert requirement_call[2] == {
        "code": "REQ-003",
        "title": demo.REQUIREMENT_TITLE,
        "content": demo.REQUIREMENT_TEXT,
        "source_version_id": "source-version-id",
        "source_span_id": "source-span-id",
        "source_quote": demo.REQUIREMENT_TEXT,
    }
    assert any(call[1].endswith("/requirements/requirement-id/approve") for call in api.calls)
    baseline_call = next(call for call in api.calls if call[1].endswith("/baselines"))
    assert baseline_call[2] == {"requirement_version_ids": ["requirement-version-id"]}
    assert baseline_call[3] == demo.BASELINE_KEY


def test_demo_seed_replay_does_not_reapprove_an_already_approved_requirement() -> None:
    api = FakeApi()

    demo.seed(api)
    demo.seed(api)

    approvals = [
        call for call in api.calls if call[1].endswith("/requirements/requirement-id/approve")
    ]
    assert len(approvals) == 1
    assert len([call for call in api.calls if call[1].endswith("/baselines")]) == 2


def test_demo_seed_refuses_nonlocal_api_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    assert demo.require_local_url("http://localhost:8000") == "http://localhost:8000"
    with pytest.raises(demo.DemoSeedError, match="local HTTP API URL"):
        demo.require_local_url("https://api.example.com")
    with pytest.raises(demo.DemoSeedError, match="local HTTP API URL"):
        demo.require_local_url("http://api:8000")
    monkeypatch.setenv("DELIVERYGAP_DEMO_COMPOSE", "1")
    assert demo.require_local_url("http://api:8000") == "http://api:8000"
    with pytest.raises(demo.DemoSeedError, match="local HTTP API URL"):
        demo.require_local_url("http://user:password@localhost:8000")


def test_demo_seed_reuses_one_existing_project_namespace() -> None:
    project = {
        "name": f"{demo.PROJECT_NAME} (demo-0e3a6247)",
        "description": demo.PROJECT_DESCRIPTION,
    }

    assert demo.namespace_for_existing_demo([project]) == "demo-0e3a6247-"
    assert (
        demo.namespace_for_existing_demo(
            [{"name": demo.PROJECT_NAME, "description": demo.PROJECT_DESCRIPTION}]
        )
        == ""
    )
    assert demo.namespace_for_existing_demo([]) == ""


def test_demo_seed_refuses_ambiguous_or_conflicting_project_names() -> None:
    project = {
        "name": f"{demo.PROJECT_NAME} (demo-0e3a6247)",
        "description": demo.PROJECT_DESCRIPTION,
    }
    with pytest.raises(demo.DemoSeedError, match="Multiple synthetic demo projects"):
        demo.namespace_for_existing_demo([project, project])
    with pytest.raises(demo.DemoSeedError, match="different details"):
        demo.namespace_for_existing_demo(
            [{"name": demo.PROJECT_NAME, "description": "Unrelated project"}]
        )


def test_shopflow_scope_parses_to_one_exact_usd_requirement_span() -> None:
    content = demo.SCOPE_PATH.read_bytes()
    spans, warning = parse_original("scope.md", content)
    matches = [span for span in spans if demo.REQUIREMENT_TEXT in span.text]

    assert warning is None
    assert len(matches) == 1


def test_complete_showcase_is_repeatable_and_preserves_baselines(client, login, database):
    from app.domains.sources.source_storage import get_storage
    from app.jobs.operation_jobs import execute_with
    from app.jobs.source_jobs import run_parse
    from app.main import app
    from test_sources import MemoryStorage

    storage = MemoryStorage()
    app.dependency_overrides[get_storage] = lambda: storage
    login()

    class LocalApi:
        def request(self, method, path, *, body=None, idempotency_key=None):
            headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
            response = client.request(method, path, json=body, headers=headers)
            assert response.is_success, response.text
            result = response.json()
            if method == "POST" and path.endswith("/documents/manual"):
                run_parse(database, storage, result["job_id"])
            if method == "POST" and path.endswith("/reports"):
                execute_with(database, result["id"])
            return result

    try:
        api = LocalApi()
        first = demo.seed_complete(api)
        second = demo.seed_complete(api)
        assert first["project_id"] == second["project_id"]
        assert first["showcase_baseline"] == second["showcase_baseline"]
        assert first["report_operation"] == second["report_operation"]
        base = f"/api/v1/projects/{first['project_id']}"
        baselines = client.get(base + "/baselines").json()
        assert sorted(len(b["items"]) for b in baselines) == [1, 5]
        assert len(client.get(base + "/artifacts").json()) == 7
        runs = client.get(base + "/analysis").json()
        assert len(runs) == 5
        assert all(run["provider"] == "manual" for run in runs)
        findings = [run["findings"][0] for run in runs]
        assert {f["classification"] for f in findings} == {
            "IN_SCOPE",
            "CONFLICT",
            "POTENTIAL_SCOPE_ADDITION",
            "AMBIGUOUS",
            "INSUFFICIENT_EVIDENCE",
        }
        assert sum(f["review_status"] == "pending" for f in findings) == 2
        overview = client.get(
            base + "/overview",
            params={
                "baseline_id": first["showcase_baseline"]["id"],
            },
        ).json()
        assert overview["requirements"] == 5
        assert overview["accepted_current_evidence"] == 3
        assert overview["missing_current_evidence"] == 2
        assert client.get(base).json()["external_ai_consent"] is False
        report_id = first["report_operation"]["result"]["report_id"]
        snapshot = client.get(base + f"/reports/{report_id}").json()
        assert len(snapshot["requirements"]) == 5
        assert len(snapshot["findings"]) == 5
        for format in ("md", "csv"):
            download = client.get(base + f"/reports/{report_id}/download?format={format}")
            assert download.status_code == 200
            assert "Synthetic scripted demonstration" in download.text
        demo.seed_agency(api, first)
        demo.seed_agency(api, first)
        assert len(client.get("/api/v1/clients").json()) == 1
        assert len(client.get(base + "/milestones").json()) == 1
        assert client.get(base + "/plan").json()["target_date"] == "2026-12-01"
        login("outsider")
        assert client.get(base + f"/reports/{report_id}").status_code == 404
    finally:
        app.dependency_overrides.pop(get_storage, None)
