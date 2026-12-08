# DeliveryGap AI

An internal workspace for approved requirements, change proposals, human decisions, and delivery evidence. The project is under development; [completion status](docs/completion-work.md) records the remaining work. Findings are proposals, and missing evidence is not proof of missing implementation.

## Local supervisor demo

Run the API, Next.js UI, and database-polling worker as local Windows
processes. Application records use the configured Neon PostgreSQL database;
uploaded originals use configured private S3 storage or, if explicitly
selected, the local filesystem. The local polling worker does not require
Redis. Keep pooled `DATABASE_URL` and direct `DATABASE_URL_UNPOOLED` in the
ignored `.env.local` file; do not copy credentials into source control.

```powershell
uv sync --frozen
pnpm.cmd install --frozen-lockfile
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\scripts\start-local.ps1 -NoWorker
```

Startup verifies database connectivity, the applied migration revision,
private storage, API readiness, and the web login route. It will not apply
migrations automatically. If the database is behind, inspect the target and
revision first, then explicitly run:

```powershell
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe heads
# Only after reviewing the pending migration and selected Neon branch:
.\.venv\Scripts\alembic.exe upgrade head
```

For a new demo project, create it through the application while started with
`-NoWorker`, copy its project ID from the project URL, stop the services, then
restart with `.\scripts\start-local.ps1 -WorkerProjectId <project-id>`. For an
existing dedicated demo project, start directly with that ID. The local worker
fails closed without an explicit project scope and dispatches, recovers, and
executes only jobs for that project.

Stop only the processes started by the local launcher with
`.\scripts\stop-local.ps1`. Logs and process IDs are stored under the ignored
`.cache\deliverygap-local` and `.cache\local-services.json` paths. The
Neon-backed Compose setup remains available for users with Docker; it is not
required for the Windows supervisor demo. SQLite remains limited to disposable
automated test fixtures.

To run the repeatable fictional project seed against the local API, sign in
with an existing workspace administrator and use:

```powershell
$env:PYTHONPATH = "$PWD\apps\api;$PWD"
$env:SEED_ADMIN_EMAIL = "your-existing-admin@example.com"
& .\.venv\Scripts\python.exe .\scripts\seed_supervisor_demo.py --complete
Remove-Item Env:SEED_ADMIN_EMAIL
```

The seed prompts for the password without echoing it, reuses the single
matching synthetic demo, and creates one only when none exists. It refuses to
proceed if multiple matches make the target ambiguous. It does not delete
existing data, call an AI provider, or connect external Jira/Drive accounts.
See the [supervisor
walkthrough](docs/SUPERVISOR_DEMO.md) for credentials, integration setup, the
complete click sequence, and troubleshooting.

For Neon configuration, migration safety, and the precise verification
boundaries, see [Neon setup](docs/neon-setup.md), [the supervisor demo](docs/SUPERVISOR_DEMO.md),
and [demo readiness](docs/DEMO_READINESS.md).
For a client-facing, click-by-click explanation of what users can do and what
implementation work remains, see the [client working guide](docs/CLIENT_WORKING_GUIDE.md).

See [imports, extraction, and reports](docs/imports-and-reports.md) for workflow limits, queue behavior, and verification boundaries. AI extraction and RAG analysis support the configured Neon gateway or Gemini API; provider access and live model output must be verified separately.
For the local supervisor walkthrough, startup commands, and verified versus
unverified gates, see [the supervisor demo](docs/SUPERVISOR_DEMO.md)
and [demo readiness](docs/DEMO_READINESS.md).
Synthetic ShopFlow bootstrap uses the authenticated API and writes to the
database configured for that API. Run it only when you intend to add those
records to the selected Neon branch.

## AI engineering showcase

The existing analysis workflow exposes grounded extraction and hybrid retrieval
diagnostics in the project UI: atomic request spans, BM25 and vector rankings,
RRF fusion, evidence quotes, citation validation, prompt/config hashes, model
metadata, and measured processing time. Project leads can run a synthetic
BM25/vector/hybrid evaluation comparison; the evaluator reports latency and
coverage while withholding quality metrics until labels are human-reviewed and
held out by project family. See [evaluation methodology and limitations](docs/evaluation.md)
and the [end-to-end supervisor walkthrough](docs/SUPERVISOR_DEMO.md).

## Checks

```powershell
uv run pytest -q
uv run ruff check apps/api scripts
uv run mypy
pnpm typecheck
pnpm lint
pnpm build
pnpm --filter @deliverygap/web exec playwright test
```

Browser fixtures use a disposable database, test-only storage/executor, and synthetic data. Real PostgreSQL checks can be run with `scripts/test_neon_postgres.py`; set `TEST_DATABASE_URL` to a separate direct Neon test branch or database with `deliverygap_test_extensions.vector` provisioned. The script refuses to reuse the configured application database and creates disposable test schemas only on the explicit test target. Real Redis/S3 recovery and production release acceptance remain separate gates.

## Functional submission

The functional workflow is ready for demonstration against the selected Neon
branch: sign in, create a project, upload or author sources, review and publish
requirements, analyze a change request, review findings, import evidence,
inspect traceability, and download a frozen report. Use a disposable Neon
branch for destructive or schema-changing experiments.

## Optional infrastructure reference

Use the [release runbook](docs/release-runbook.md) for Neon-backed full-stack
startup, seed replay, the synthetic demonstration, and backup/restore rehearsal.
The [isolated infrastructure harness](docs/infrastructure-acceptance.md)
exercises real queue/storage failure paths when a Linux Docker runner is available.

Authentication uses FastAPI email/password sessions. See [signup approval and super-admin management](docs/authentication.md).

For hosted deployment, use [Vercel and Railway deployment](docs/VERCEL_RAILWAY_DEPLOYMENT.md).

The optional cross-project management assistant requires the additional `PORTFOLIO_ADMIN_EMAILS` allowlist and per-project external-AI consent. See [the management assistant guide](docs/management-assistant.md) before enabling it.
