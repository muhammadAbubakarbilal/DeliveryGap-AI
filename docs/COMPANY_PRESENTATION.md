# DeliveryGap AI — company presentation

## Start here

Run from the repository root in PowerShell. Configure the pooled and direct
Neon URLs plus private-storage settings in ignored `.env.local` first; use a
disposable Neon branch for the presentation:

```powershell
uv sync --frozen
pnpm.cmd install --frozen-lockfile
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\scripts\start-local.ps1
```

The launcher starts the API, Next.js, and local database-polling worker without
Docker or Redis. It checks the configured database revision and private source
storage and never applies migrations automatically. If a revision is pending,
inspect `.\.venv\Scripts\alembic.exe current` and `heads`, then apply only a
reviewed migration with `.\.venv\Scripts\alembic.exe upgrade head`. Open the
printed local URL and sign in with an existing workspace administrator.

If the configured demo account is absent, create it from the local seed
settings. This command does not change an existing account:

```powershell
$env:PYTHONPATH = "$PWD\apps\api;$PWD"
uv run --env-file .env.local -- python -m app.seed
Remove-Item Env:PYTHONPATH
```

Set `SEED_ADMIN_EMAIL`, `SEED_ADMIN_NAME`, and a password of at least 12
characters in `.env.local`; do not paste credentials into chat or documentation.

To create a fresh synthetic showcase without deleting existing records, run:

```powershell
$env:PYTHONPATH = "$PWD\apps\api;$PWD"
uv run --env-file .env.local -- python .\scripts\seed_supervisor_demo.py --complete
Remove-Item Env:PYTHONPATH
```

The seeder uses the configured administrator credentials. Synthetic seed
records are fictional, and the seed makes no live AI calls or provider consent
changes.
Stop the local processes with `.\scripts\stop-local.ps1`.

The local script creates a separate synthetic project and never deletes old
records or real customer data. The seed includes cited synthetic sources,
approved requirements, a published baseline, scripted proposals, fictional
delivery artifacts, and a frozen report. Scripted examples are not live AI or
real delivery results.

Open **ShopFlow — E-commerce Platform Development**. Use the five-requirement
showcase baseline (normally **B2**) throughout this walkthrough. The command prints
its actual number and project URL. Existing unrelated projects remain untouched.

## Ten-minute walkthrough

| Time | Screen and action | What to say |
|---|---|---|
| 0:00–1:00 | Project overview | “Teams lose the connection between the original agreement, later requests, and delivery evidence. DeliveryGap keeps that chain reviewable.” |
| 1:00–2:00 | Documents → fictional scope → source passages | “These are preserved source passages. Every requirement points back to evidence; parsing alone does not approve scope.” |
| 2:00–3:00 | Requirements → five-item baseline | “A lead approves requirement revisions and publishes an immutable agreement snapshot. B1 remains unchanged when later scope is published.” |
| 3:00–5:00 | Analysis → Findings | “Here are five manually prepared synthetic examples: in-scope, conflict, potential addition, ambiguous, and insufficient evidence. These are proposals, not contractual decisions.” Show the USD-only quote beside the EUR/GBP request. |
| 5:00–6:00 | Pending SMS proposal → review | Explain why the cited email requirement may not cover SMS. Record a decision live. “The lead's decision is separate from the proposal.” |
| 6:00–7:30 | Delivery evidence → five-item baseline | Show accepted USD/email test links and three evidence gaps. “A gap means accepted evidence is absent here; it does not prove that implementation is missing.” |
| 7:30–8:30 | Import the cart test CSV | Select test CSV, preview, confirm, wait for success, then accept its proposed link. Coverage should move from 2/5 to 3/5 on an untouched seed. |
| 8:30–9:15 | Reports → select showcase baseline → generate | Preview and download Markdown/CSV. “This is a frozen snapshot. Later decisions do not rewrite this report.” |
| 9:15–10:00 | Architecture and limitations | Explain the boundaries below, show test results, then invite questions. |

CSV files for the live import:

- [Cart delivery task](../datasets/synthetic_project/presentation-tasks.csv)
- [Cart test evidence](../datasets/synthetic_project/presentation-tests.csv)

These CSVs contain fictional results, not claims of real test execution. Their
requirement links start as proposals; the presenter explicitly accepts the test
link in the application. Repeated presentations may already include that evidence.
Use the displayed current coverage instead of promising a fixed starting count.

## AI demonstration, when available

The real pipeline supports configured Gemini/Neon providers, source-grounded
extraction, atomic change requests, BM25 and dense retrieval, reciprocal-rank
fusion, citation validation, and saved model/configuration metadata. Provider
processing requires a project lead's consent and sends the selected text externally.

If you have verified provider access before the meeting, use **only synthetic
material**, explicitly enable consent in project Settings, and queue one request:
“Add EUR and GBP checkout.” Inspect the completed job's citations and retrieval
diagnostics. Every resulting requirement or finding still requires human review.

If the provider is unavailable, continue with the manual examples. The advanced
currency fixture works only with the one-item B1 and exact request; identify it
as a deterministic fixture. Never present seeded proposals or fixtures as live AI.
The checked-in evaluation labels are not a human-reviewed held-out benchmark;
they do not establish model accuracy.

## Architecture

```mermaid
flowchart LR
    U[Browser: Next.js] --> A[FastAPI: sessions, roles, domain rules]
    A --> D[(Database: projects, immutable revisions, decisions)]
    A --> S[Private source storage]
    D --> W[Background worker]
    W --> P[Document parsing]
    W --> M[Optional configured AI provider]
    W --> R[Frozen reports and imports]
    P --> D
    M --> D
    R --> D
```

The local Windows presentation runtime uses Neon PostgreSQL, private
S3-compatible storage, and the DB-polling worker. Docker and Redis/RQ are not
required for this path. The Compose runtime remains a separate option; SQLite
is limited to disposable automated test fixtures.

## Questions you should be ready to answer

- **Does AI approve scope?** No. It produces cited proposals; a lead reviews them.
- **What if a request has no supporting evidence?** The system can abstain or
  request clarification. Missing evidence is not proof of new scope.
- **Can later edits alter the agreed baseline?** No. Baselines reference specific
  approved revisions; later changes need a new baseline.
- **Can everyone see every project?** API project membership/role checks enforce
  access. Agency-level multi-tenant SaaS isolation is a separate unfinished roadmap.
- **Is this production-ready?** The connected local workflow is demonstrable.
  Local startup, administrator API sign-in, and synthetic seeding have been
  verified; the complete browser workflow, live AI, external integrations, and
  production infrastructure recovery still require separate acceptance.

## Recovery during the meeting

If a page fails, reload once and check sign-in. If a job fails, show its safe error;
use the already-saved findings and frozen report to finish the story. Restart the
local services with `.\scripts\stop-local.ps1` followed by
`.\scripts\start-local.ps1`; Neon records remain intact. Do not delete the
database or source storage. The seeder reuses one matching synthetic project,
creates one only when none exists, and refuses ambiguous matches.

For technical evidence and remaining limits, see the
[client working guide](./CLIENT_WORKING_GUIDE.md#current-verification-and-boundaries).
