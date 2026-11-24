# Functional test report

**Assessment date:** 2026-11-03
**Environment:** Windows; repository virtual environment; browser tests use the dedicated smoke API/local Next.js harness. No application services were left running at the start of this QA session.

## Results

| Category | Status | Result / evidence |
|---|---|---|
| Full backend regression | **PASS** | Current rerun: 222 passed, 13 skipped, 235 collected, 23 warnings in 136.66 s. |
| Focused backend regression | **PASS** | `python -m pytest apps/api/tests/test_migrations.py apps/api/tests/test_assistant.py apps/api/tests/test_management_assistant.py -q`: 16 passed, 19 warnings. This was rerun after the PostgreSQL-specific migration adjustment. |
| Chromium E2E, full suite | **PASS** | Final run: 52 passed, 0 failed across 52 scenarios in 6.8 minutes. |
| Chromium targeted rerun | **PASS** | The corrected Inspector and retry cases passed in isolation. Retry requests are asserted against the exact created operation and preserve the same idempotency key. |
| Frontend typecheck | **PASS** | `pnpm.cmd --filter @deliverygap/web typecheck`. |
| Frontend lint | **PASS** | `pnpm.cmd --filter @deliverygap/web lint`; one existing warning: unused `kindLabel` in `project-risks.tsx`. |
| Frontend production build | **PASS** | Current rerun passed: `pnpm.cmd --filter @deliverygap/web build`; all 28 app routes compiled/generated. |
| Runtime OpenAPI parity | **PASS** | Runtime OpenAPI matched `docs/openapi.json` exactly (102 paths) in the recorded check. |
| Smoke startup/health | **PASS** | Playwright harness starts the dedicated smoke API and local web app; browser suite successfully executed against them. |
| Firefox/WebKit | **NOT TESTED** | Only Chromium configured and executed. |

## Commands executed

```powershell
& '.venv\Scripts\python.exe' -m pytest apps\api\tests -q -rs
& '.venv\Scripts\python.exe' -m pytest apps\api\tests\test_migrations.py apps\api\tests\test_assistant.py apps\api\tests\test_management_assistant.py -q
& '.venv\Scripts\ruff.exe' check apps\api\app\assistant_service.py apps\api\alembic\versions\0021_delivery_intelligence.py
& '.venv\Scripts\mypy.exe' --strict apps\api\app\assistant_service.py
& '.venv\Scripts\ruff.exe' check apps\api
& '.venv\Scripts\mypy.exe' --strict apps\api\app
pnpm.cmd --filter @deliverygap/web typecheck
pnpm.cmd --filter @deliverygap/web lint
pnpm.cmd --filter @deliverygap/web build
pnpm.cmd --filter @deliverygap/web exec eslint tests/agency.spec.ts tests/ai-workflows.spec.ts tests/scope.spec.ts
pnpm.cmd --filter @deliverygap/web exec eslint src/components/grounded-analysis.tsx tests/scope.spec.ts
pnpm.cmd --filter @deliverygap/web exec playwright test
pnpm.cmd --filter @deliverygap/web exec playwright test tests/scope.spec.ts --grep "failed analysis retry preserves its idempotency key"
pnpm.cmd --filter @deliverygap/web exec playwright test tests/agency.spec.ts tests/ai-workflows.spec.ts tests/scope.spec.ts --grep "agency dashboard, clients|critical controls: client assignment|manual decisions financial revisions|negative requirement delivery|one arbitrary project completes|queued change analysis saves grounded findings|multi-action analysis displays|failed analysis retry preserves"
pnpm.cmd audit --prod
```

The focused backend run returned 16 passing tests. The full backend rerun completed with 222 passed and 13 skipped. Touched-file Ruff/strict mypy and edited-test ESLint passed. The final Chromium run completed with 52 passed and 0 failed. Full-workspace commands are retained to document their failures. Warnings are not failures and are retained rather than hidden.

## Previously observed browser failures and remediation

1. A financial assumptions disclosure was collapsed while tests filled controls inside it. Tests now open the disclosure explicitly.
2. The rendered review label uses human-readable spaces rather than the internal underscore enum. The assertion now checks the rendered label.
3. Project evaluation freeze requires explicit classification and relevance-review attestations. The journey now records both.
4. Inspector headings and retry controls can be repeated across retained operation cards. Locators are scoped/selected and multi-action counts account for pre-existing cards.
5. The reruns exposed stale scenario and Evaluation Lab empty-state assertions, collapsed financial assumptions after plan revisions, repeated Inspector controls, a multi-action heading count that included prior jobs, and an ambiguous retry-button selector. The retry test now targets the exact operation card, checks its detail endpoint, and verifies both retry requests use that operation and the same idempotency key. The focused cases passed, followed by the complete 52/52 Chromium suite. These were test-selection/setup issues; no product defect was confirmed.

These are test corrections, not confirmed application defect fixes. The rerun determines whether any product issue remains.

## Static analysis and dependency observations

- Full strict mypy: **FAIL** on three missing third-party typing markers/stubs for installed `boto3`/`botocore` imports in storage modules. Touched `assistant_service.py` passed targeted strict mypy.
- Full Ruff: **FAIL** on eight existing findings in `ai_gateway.py`, `main.py`, `routes.py`, and tests; touched migration and assistant service files passed targeted Ruff.
- Whole-worktree `git diff --check`: **FAIL** on a trailing-space line in the already-modified `apps/api/alembic/env.py`; this QA change did not alter that file. Line-ending conversion warnings were also emitted for other dirty files.
- `pnpm audit --prod`: **PASS**, no known production JavaScript vulnerabilities in the recorded audit.
- Python `pip check`: **BLOCKED**, the selected environment has no `pip` module.

Skip reasons: five infrastructure-acceptance cases require the disposable Linux PostgreSQL/Redis/MinIO stack; four live-inference/product/recovery/scope acceptance cases require explicit opt-in; two project-idempotency cases require real PostgreSQL concurrency; one pgvector case requires opt-in PostgreSQL; one local-storage case needs directory symlinks unavailable on this Windows account. These are not passing integration checks.

## Limitations

Browser tests use synthetic/demo fixtures and do not establish live provider quality. A full cross-browser run, broad device-size matrix, all-control interaction audit, or production-like deployment test was not performed. See [DEFECT_REGISTER.md](./DEFECT_REGISTER.md) and [RELEASE_READINESS_REPORT.md](./RELEASE_READINESS_REPORT.md) for final classification.
