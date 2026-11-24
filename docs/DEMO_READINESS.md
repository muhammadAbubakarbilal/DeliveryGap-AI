# Demo readiness

## Current local status (2026-11-24)

The Windows host launcher supports FastAPI, the local polling worker, and
Next.js against configured Neon PostgreSQL and private S3. During this check,
the existing API and web processes were already running, so they were not
restarted or stopped. No worker process was found. SQLite is used only for
disposable tests. This is a local demonstration setup, not evidence of
production readiness.

| Area | Verified in the current environment | Not established |
|---|---|---|
| Startup | Existing API readiness and `/login` returned HTTP 200; ports 3000/8000 were occupied and 8001 was not listening; no worker process was found | Full startup/worker execution and Docker/Compose |
| Database | Configured development Neon branch is at `0047 (head)`; `alembic check` found no model drift | Local PostgreSQL/pgvector behavior, concurrency, and production readiness |
| Source workflow | Authenticated API returned the seeded document and 12 spans; original download returned HTTP 200 with integrity validation | Upload/recovery behavior and storage permission testing |
| Authentication | Existing configured administrator login, profile, and project listing returned HTTP 200; no account was seeded or changed during this synchronization | SMTP password recovery |
| External sources and AI | No Jira or Drive connection is present in the database; no live provider request was made | OAuth authorization, synchronization, AI consent, and live inference |
| Regression checks | Backend 339 passed/13 skipped; Ruff, mypy (117 files), TypeScript, ESLint, production build, and 10 isolated Playwright tests passed | Five Linux infrastructure checks, four live-AI opt-ins, one Windows symlink check, one pgvector opt-in, and two PostgreSQL concurrency checks remain skipped |

Use the [supervisor walkthrough](SUPERVISOR_DEMO.md) and
[company presentation runbook](COMPANY_PRESENTATION.md) for current commands.
The detailed SQLite results below are historical only.

## Historical SQLite demo verification (not the current runtime)

These measurements describe an earlier SQLite/filesystem demonstration. They
must not be presented as evidence for the current Neon/S3 configuration.

| Area | Implemented | Automated tests | Verified against local services | Fixture-only / not verified |
|---|---|---|---|---|
| Windows startup and shutdown | PowerShell starts/stops FastAPI, Next.js, and the DB-polling worker | Startup/worker regression tests | Services started; API readiness and web login returned HTTP 200; browser login worked | Docker/Compose intentionally not used |
| Local persistence and source storage | Isolated SQLite and private filesystem storage; immutable originals | Storage, migration, traversal, and worker tests | ShopFlow persisted in `.cache/deliverygap-demo.db`; local source handling was exercised in the demo | PostgreSQL/pgvector, Redis/RQ, S3 are not validated by this mode |
| Login and project access | Local account sessions, project creation, membership roles and server-side authorization | Backend and browser access tests | Local administrator signed in and opened ShopFlow | Multi-user/external identity-provider configuration is not part of local sign-in |
| Project and member management | Create/search projects; add existing workspace users; assign lead/member/reviewer roles | API and browser tests | Existing ShopFlow project was opened in the browser | Fresh account invitation by email is not supported; account must already exist |
| Documents | PDF, DOCX, UTF-8 TXT, Markdown, manual text, source passages, versioning, original download | Parser, upload/download, retry, and authorization tests | Local upload, parse, source inspection, and original download were exercised | Object-store recovery/S3 is not tested |
| Requirements and baselines | Cited drafts, approval/rejection, revisions, split/merge, immutable published baselines | Requirement and browser workflow tests | ShopFlow REQ-003 and B1 are persisted; approval and baseline flow exercised locally | Provider-backed extraction is not live-verified |
| Manual change proposals and findings | Manual proposals, supported classifications, citations, reviewer decision history | Analysis and browser tests | Local manual proposal and decision workflow was exercised | Deterministic fixture is a single exact currency-conflict case only |
| Provider-backed AI analysis | Consent-gated extraction/analysis, bounded jobs, hybrid retrieval, structured validation, citation checks; Neon and Gemini adapters; evaluator supports gated classification and lexical/dense/hybrid retrieval metrics | Synthetic-provider and pipeline tests, including both adapters, retrieval ablations, and metric-gating tests | Live Gemini ShopFlow evaluation produced 3/15 predictions with valid citations; 8 cases received HTTP 429 and 4 HTTP 503; Neon remains HTTP 403; quality metrics withheld because labels are pending review | Resolve Gemini quota/availability for complete coverage; verify extraction and five end-to-end scenarios; review labels and provide a human-reviewed held-out family |
| Delivery evidence and traceability | Manual task/test/PR artifacts; CSV preview/commit; proposed and reviewed links; coverage/stale-link views | API and browser tests | Local artifact, import, link review, and coverage flow was exercised | External task tracker integrations are not provided |
| Dashboard and reports | Baseline coverage overview and immutable report jobs with Markdown/CSV downloads | Report, isolation, snapshot, and browser tests | Local coverage/report generation and downloads were exercised | PostgreSQL-specific consistency/concurrency behavior is not verified |
| Full local ShopFlow seed | `--complete` adds five cited requirements, all proposal categories, scripted decisions, evidence links, and frozen report; retains B1 | Real API integration verifies repeatability, 2/5 coverage, report downloads, outsider denial | Existing account sign-in required to populate its local showcase | Manual synthetic proposals are not AI; project-scoped reset remains unavailable |

## Start the current Windows local application

From the repository root in PowerShell:

```powershell
uv sync --frozen
pnpm.cmd install --frozen-lockfile
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\scripts\start-local.ps1
```

Configure the pooled `DATABASE_URL`, direct `DATABASE_URL_UNPOOLED`, and
private storage settings in ignored `.env.local`. The launcher checks
connectivity and migration head but does not apply migrations. Review the
selected Neon branch and pending migration before running:

```powershell
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe heads
# Only after reviewing the pending revision and selected branch:
.\.venv\Scripts\alembic.exe upgrade head
```

The local polling worker does not require Redis. Sign in with the configured
workspace administrator. If it has not been created, bootstrap it from the
local seed settings without changing an existing account:

```powershell
$env:PYTHONPATH = "$PWD\apps\api;$PWD"
uv run --env-file .env.local -- python -m app.seed
Remove-Item Env:PYTHONPATH
```

The seed requires `SEED_ADMIN_EMAIL`, `SEED_ADMIN_NAME`, and a
`SEED_ADMIN_PASSWORD` of at least 12 characters in `.env.local`. It creates an
administrator only when that email is absent; otherwise it leaves the account
unchanged. Add fictional ShopFlow data with the command in
[the supervisor walkthrough](SUPERVISOR_DEMO.md). Stop the processes started
by the launcher with `.\scripts\stop-local.ps1`; this does not delete database
records, source objects, or logs.

For the click-by-click workflow and optional Jira/Drive setup, see
[the supervisor walkthrough](./SUPERVISOR_DEMO.md).

## What is verified and what is not

### Verified locally

- The API readiness endpoint and web login route returned HTTP 200.
- A live API session signed in as the configured administrator, confirmed the
  authenticated profile, and logged out successfully.
- The configured development Neon database accepted a connectivity check and
  reports migration revision `0047`; no migration was pending.
- The configured S3 bucket passed a read-only HEAD check.
- The complete synthetic seed completed through the live API and reported the
  ShopFlow source, cited requirement, B1 baseline, five-item B2 showcase,
  scripted findings/evidence, and frozen report. A direct read-only query
  confirmed Neon persistence: 1 document/version, 12 source spans, 5
  requirements, 2 baselines, 5 findings, 7 artifacts, 6 evidence links, and
  1 report snapshot. Seeded findings and delivery records are synthetic, not
  live AI or real delivery results.
- No live Google Drive/Jira authorization, source synchronization, or
  provider-backed AI request was performed.

Historical SQLite browser evidence is retained above and is not current Neon
acceptance. Synthetic browser tests likewise do not prove live provider access.

### Current automated checks

- Backend: **335 passed, 13 skipped** with
  `.\.venv\Scripts\python.exe -m pytest -q`.
- Frontend typecheck, lint, and production build passed.
- Full Playwright regression suite: **73 passed**. It uses a disposable
  synthetic test API; it does not exercise the configured Neon account or
  prove live provider access.
- The 13 backend skips comprise 5 Linux PostgreSQL/Redis/MinIO stack checks,
  4 explicit live-inference opt-ins, 2 real-PostgreSQL concurrency checks, 1
  opt-in pgvector check, and 1 unavailable Windows directory-symlink check.
  Skips are not counted as external integration acceptance.

### Not verified / incomplete

- Jira/Drive OAuth and synchronization: provider credentials/configuration do
  not equal an authorized account; no integration connection is present.
- Live AI extraction or analysis: no request was made. A project lead must
  explicitly enable external-AI consent before selected source text or change
  requests are sent to the configured provider.
- AI output quality against human-reviewed, held-out data.
- PostgreSQL/pgvector behavior beyond the configured Neon connectivity and
  migration checks; Redis/RQ recovery is not part of the local polling-worker
  path.
- SMTP password recovery; use the configured demo administrator credentials
  or provision an account through the existing workflow.
- End-to-end binary upload/download and object recovery against S3.

The local deterministic currency fixture and synthetic-provider tests
demonstrate code paths only. They are not live AI, do not support arbitrary
requests, and must not be presented as model-generated outcomes.

## Re-run checks

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check apps\api scripts
pnpm.cmd --filter @deliverygap/web typecheck
pnpm.cmd --filter @deliverygap/web lint
pnpm.cmd --filter @deliverygap/web build
pnpm.cmd --filter @deliverygap/web exec playwright test
pnpm.cmd fixtures:validate
```

The browser harness uses isolated synthetic test data and does not establish
live provider access. Never describe fixture outputs as live provider results.
