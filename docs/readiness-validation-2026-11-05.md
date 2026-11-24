# DeliveryGap AI readiness validation — 2026-11-05

## Assessment

The application supports a synthetic demonstration of its existing workflows. This run does **not** establish pilot or production readiness. Live AI recovery remains variable, and disposable Linux infrastructure acceptance and PostgreSQL migration/concurrency gates remain outstanding. No configured application rows, existing objects, approvals, or deployment configuration were modified by validation.

## Changes in this continuation

- Fixed local Python storage configuration: documented Neon `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`, and `AWS_SECRET_ACCESS_KEY` now populate the existing S3 settings. Explicit runtime `S3_*` settings retain precedence over dotenv defaults. A regression test covers both sources.
- Increased recovery completion budget from 2,000 to the existing 4,000-token gateway ceiling after a real response ended with `MAX_TOKENS`. Truncated responses, invalid structures, and foreign record references still fail closed to a labeled deterministic fallback.
- Added development-only `boto3-stubs[s3]` and the resolved lockfile entries; strict mypy now checks AWS integrations without import suppressions.
- Applied Ruff formatting to 34 existing Python files and fixed four import blocks. Removed the unused frontend risk-label map.
- Regenerated the 108-path OpenAPI contract and frontend types; a second export confirmed the contract is stable.
- Corrected browser assertions to wait for post-login project data before clicking and to inspect the queued analysis operation and saved comparison separately. This prevents matches against unrelated earlier runs.

Earlier changes in this working session fixed stale search results, creation-error recovery, dashboard mobile overflow/contrast, keyboard access to scrollable tables, breadcrumb labeling, and task/milestone mutation refresh races. Existing unrelated working-tree changes were preserved.

## Validation evidence

Commands ran from the repository root with the existing Python environment. Browser ports were explicitly isolated from the normal development server.

| Check | Command / method | Result |
| --- | --- | --- |
| Backend suite | `.venv/Scripts/python.exe -m pytest -q -ra` | 244 passed, 13 skipped, 24 warnings; 190.53 seconds |
| Python lint | `.venv/Scripts/python.exe -m ruff check apps/api scripts` | Passed |
| Python format | `.venv/Scripts/python.exe -m ruff format --check apps/api scripts` | 210 files formatted |
| Strict typing | `.venv/Scripts/python.exe -m mypy` | Passed, 105 source files |
| Dependency lock | `uv lock --check` | Passed, 70 packages |
| Frontend lint | `pnpm.cmd --filter @deliverygap/web lint` | Passed without the previous unused-map warning |
| Frontend typing | `pnpm.cmd --filter @deliverygap/web typecheck` | Passed |
| Production build | VS Code `Web: build` task, running `pnpm build` | Passed |
| Contract | `.venv/Scripts/python.exe scripts/export_openapi.py`; `pnpm.cmd api:types` | 108 API paths; stable re-export |
| Evaluation fixtures | `pnpm.cmd fixtures:validate` | 15 synthetic cases, five anchors; structural validation only |
| Browser suite | `PLAYWRIGHT_WEB_PORT=3101 PLAYWRIGHT_API_PORT=8002 pnpm.cmd --filter @deliverygap/web exec playwright test` | 58 passed, 4 failed initially; focused rechecks described below |
| Storage configuration regression | `pytest apps/api/tests/test_neon_object_storage_config.py -q` | 4 passed |
| Actual pgvector ranking | `RUN_PGVECTOR=1`, dedicated test module through a wrapper supplying the configured direct URL | 2 passed; temporary session tables, rollback, no application row changes |

The backend suite covers authentication/session expiry, CSRF/origin checks, project isolation and membership revocation, immutable sources, parsing limits, retry/idempotency, grounded citations, lexical/vector fusion, baseline scope, evidence revision checks, recovery approvals, simulations, evaluation records, and frozen reports. SQLite coverage does not substitute for PostgreSQL constraints or concurrency.

The 13 default-suite skips comprise five infrastructure acceptance cases, four live-provider opt-ins, one Windows directory-symlink case, one PostgreSQL vector opt-in, and two PostgreSQL concurrency cases. The vector opt-in was separately exercised successfully. Warnings include the Starlette/httpx adapter deprecation and SQLite migration/reflection warnings; these were not suppressed.

The browser suite exercises the UI/API chain from login and project setup through sources, approved baselines, analysis, evidence, delivery findings, risks, scenarios, recovery, evaluations, inspector, reports, and lifecycle changes. Its providers and queue processing are synthetic; it does not establish external-provider availability.

The initial full browser run took 15.6 minutes and had four failures: an evidence-discovery API timeout, an activity-page connection reset during the responsive route sweep, an onboarding click before project-page readiness, and an analysis selector matching multiple runs. A fresh-server `playwright test --last-failed` passed the first three (including the complete route sweep); the analysis assertion needed its saved-finding section distinguished from its operation diagnostics. The final `playwright test --last-failed` passed the remaining case (1 passed, 19.4 seconds). All 62 cases therefore have passing evidence across the full run and focused rechecks; this is **not** a single clean 62-test full-suite run. The timeout and connection reset were not reproducible on the fresh server; their root cause was not established.

Earlier focused axe checks found no violations in the tested main content on projects, reports, assistant, and dashboard at desktop and mobile widths. This is not a whole-application WCAG certification.

## Real services and live AI

Read-only configured-service checks confirmed PostgreSQL connectivity, installed pgvector **0.8.6**, current database migration **0042**, Redis `PING`, and authenticated storage `HeadBucket` **200** after the configuration fix. Reachability does not prove bucket privacy or conditional-write semantics. Original objects were not changed.

Bounded live tests used only synthetic text, isolated SQLite persistence, filesystem originals, and in-process workers:

1. Upload/parse/extract plus 1,024-dimensional embedding probe passed. Two draft requirements retained exact source quotes.
2. Grounded change analysis and project assistant succeeded in both combined runs. The change analysis classified EUR/GBP checkout against an approved USD-only requirement as `CONFLICT`, with valid exact citations and separate lexical, semantic, and fused rankings.
3. The initial combined run failed recovery acceptance after a truncated 2,000-token response. An independent recovery attempt also encountered HTTP 429. Both produced labeled deterministic fallback without bypassing approval.
4. After the output-budget change, the independent recovery test passed: AI-generated recommendations, draft approval state, execute-before-approval rejected with HTTP 409, and zero tasks created.
5. The combined workflow recheck still failed recovery acceptance because model output failed validation. That failure remains visible; the acceptance assertion was not weakened. Successful individual calls do not establish dependable recovery quality.

Commands: `RUN_LIVE_AI=1 pytest apps/api/tests/test_live_inference.py apps/api/tests/test_live_product_acceptance.py`; `RUN_LIVE_RECOVERY_AI=1 pytest apps/api/tests/test_live_recovery_acceptance.py`. Reports are retained under `artifacts/evaluation/live-*.json`; these contain synthetic test records, not production source material.

Google documents that reasoning shares the output-token limit: [Gemini thinking and token limits](https://ai.google.dev/gemini-api/docs/generate-content/thinking?hl=en). The budget increase remains bounded and does not relax output validation.

## Security and release boundaries

Targeted code inspection and existing tests confirm hashed session tokens, Argon2 password verification, session revocation, CSRF tokens plus origin checks for mutations, server-side project authorization, explicit portfolio-assistant access, no-store API responses, sanitized server error logging, immutable original writes, and approval before recovery execution. The checked source searches found no raw HTML/eval or disabled TLS verification sinks. This is targeted verification, not a penetration test or certification.

Outstanding gates:

- Run the dedicated Linux PostgreSQL/Redis/MinIO acceptance stack, including killed-worker recovery and queue outages. Docker is unavailable on this host; WSL has no usable installed distribution.
- Supply a disposable PostgreSQL test database with its required test extension schema, then run the full suite, real concurrency tests, migration upgrade/check/downgrade/upgrade. The configured application's database was not used for destructive migration tests.
- Verify private access and conditional original writes on a disposable object-storage branch/bucket before release.
- Resolve live recovery output reliability and quota availability; repeat the combined workflow successfully.
- Obtain human-reviewed evaluation labels and a held-out quality assessment. Fifteen structurally valid development fixtures are not a measured accuracy result.
- Validate deployment TLS/session settings, backups/restoration, load, and operational monitoring in the intended deployment environment.

No deployment, public publication, external messages, or human business approvals were performed.
