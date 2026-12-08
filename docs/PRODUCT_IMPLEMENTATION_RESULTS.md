# Product implementation and demonstration

> Historical implementation record. Some demonstrations below used the
> retired SQLite runtime launcher. They document what was tested at that time;
> they are not current startup instructions. The supported application runtime
> now requires Neon PostgreSQL; see [Neon setup](neon-setup.md).

Date: 2026-10-26. This report covers the product-first implementation following the earlier AI audit. Historical measurements in [AI verification](AI_VERIFICATION_RESULTS.md) and existing evaluation artifacts remain unchanged.

## Promise-to-delivery intelligence — 2026-10-27

Added the flagship **Delivery Intelligence** workflow. It records delivery evidence types (task, pull request, test, deployment, and manual artifact), compares accepted evidence against a published baseline, flags failed tests as authoritative contradictions, reports missing evidence without inferring missing implementation, and stores append-only human decisions. The optional AI draft is bounded to the selected baseline/evidence inventory and rejects invented IDs; provider failures remain visibly deterministic rather than being shown as AI success.

Routes and UI: `/projects/{id}/delivery-intelligence`, `POST /delivery-intelligence/analyze`, run listing/detail, and finding decisions. Migration [0021](../apps/api/alembic/versions/0021_delivery_intelligence.py) adds run, finding, and decision tables and expands evidence kinds. Focused API coverage now verifies contradiction detection, missing evidence, authorization, and decision reload; the focused browser route check passes. Full browser verification after the workflow expansion: existing suite passed except one parallel source-reader timing flake that passed in focused reruns after bounded polling; the analysis warning remains documented below.

## Continuation verification — 2026-10-27

Fixed a source-reader polling race: if parsing completed between the document, source-span and job requests, the completed job could stop polling while the displayed document/text remained stale. The reader now polls while either the document or job is active. A deterministic browser regression reproduced the failure before the fix and passed afterward. The upload test also explicitly waits for document navigation before checking extracted text, accommodating development-server route compilation.

- Full backend suite: **144 passed, 10 skipped** (87.13 seconds). Skips: five Linux infrastructure cases, two PostgreSQL concurrency cases, one pgvector opt-in, one live-model opt-in and one Windows symlink case. The historical PostgreSQL result above was not rerun.
- Full browser suite after the fix: **18 passed** (2.6 minutes), using disposable SQLite and injected AI fixtures. The initial run had one upload-navigation timeout; the separate polling regression failed before the fix.
- TypeScript, ESLint, Ruff, strict mypy (57 source files), production build and edited-file diagnostics passed.
- Rebuilt and restarted the local API, polling worker and production frontend with existing accounts/data. API readiness returned `ready`; the login page returned HTTP 200 and opened in the integrated browser at `http://localhost:3000/login`.
- Docker is not installed/available on PATH, so Linux PostgreSQL/Redis/MinIO acceptance remains unverified. No new live inference was attempted; the last recorded provider quota failure remains historical evidence, not a fresh availability check.
- An intermittent analysis-screen `<details open>` hydration warning appeared in browser server output despite passing assertions. Its cause remains unverified; do not claim a warning-free browser run.

Changed application/test files: [source workspace](../apps/web/src/components/source-workspace.tsx) and [scope browser tests](../apps/web/tests/scope.spec.ts). No schema or API changes in this continuation.

## What changed

The existing app already had source ingestion, requirement revisions, baseline publication, grounded change analysis, evidence review, and snapshot reports. The missing connected agency experience was addressed through these slices:

| Area | Implemented behavior | Main sources |
| --- | --- | --- |
| Navigation | Dashboard, Clients, Projects, Requests & approvals, Project AI, Reports and Settings; explicitly authorized portfolio administrators also see Portfolio AI; project navigation labels its assistant as project-scoped | [Shell](../apps/web/src/components/shell.tsx), [project navigation](../apps/web/src/components/project-navigation.tsx) |
| Dashboard and approvals | Authorized record counts, pending requirement/finding/evidence actions, proposed scope risks, dated milestones, recent actor/time activity; links open existing review workflows | [Workspace service](../apps/api/app/domains/workspace/workspace_service.py), [workspace UI](../apps/web/src/components/workspace-overview.tsx) |
| Clients and projects | Create/edit clients, contact validation, project association, start/target dates, owner reassignment to an active lead, optimistic concurrency; existing project/member/status editing retained | [Planning services](../apps/api/app/domains/planning/planning_service.py), [project routes](../apps/api/app/routes.py), [clients screen](../apps/web/src/app/(workspace)/clients/page.tsx) |
| Delivery planning | Task creation/editing, assignee, priority/status, due date, acceptance criteria, milestone and dependency; dependency cycle checks; edits preserve artifact revision history and stale-link behavior | [Planning models](../apps/api/app/planning_models.py), [delivery planning](../apps/web/src/components/delivery-planning.tsx) |
| Change impact | Current accepted evidence links identify related tasks/milestones. Managers save append-only advisory assessment revisions. No automatic estimates or contractual approvals | [Impact service](../apps/api/app/domains/planning/impact_service.py), [impact UI](../apps/web/src/components/change-impact.tsx) |
| Project assistant | Queued read-only model questions; BM25 retrieval over selected approved requirements, project findings and artifacts; bounded corpus, strict JSON, exact record-citation validation, saved independent question history, cancellation/access fences, observed provider failures | [Assistant service](../apps/api/app/assistant_service.py), [assistant UI](../apps/web/src/components/project-assistant.tsx) |
| Reports | Existing immutable Markdown/CSV reports now freeze client association, task planning and milestones alongside requirements, findings and traceability | [Report service](../apps/api/app/domains/reporting/report_service.py) |
| AI reliability | Bounded connection/status retries with jitter; Retry-After; transient vs quota/configuration failures; partial/invalid output rejection; cancellation checks and sanitized diagnostics | [Gateway](../apps/api/app/ai_gateway.py), [extraction](../apps/api/app/domains/sources/extraction.py), [analysis](../apps/api/app/grounded_analysis.py) |
| AI inspection | Source/model/retrieval/validation details and observed attempts; cost and unavailable usage remain unknown. Evaluation Lab is an expandable advanced view | [Inspector](../apps/web/src/components/grounded-analysis.tsx), [Lab](../apps/web/src/components/experiment-comparison.tsx) |

Five additive tables: `agency_clients`, `project_plans`, `project_milestones`, `task_plans`, `impact_reviews`. Migrations [0019](../apps/api/alembic/versions/0019_agency_planning.py) and [0020](../apps/api/alembic/versions/0020_impact_reviews.py) preserve existing rows. Tasks deliberately reuse delivery artifacts and existing evidence/review APIs instead of creating a competing task database. Model and output contracts are exported to [OpenAPI](openapi.json) and [generated web types](../apps/web/src/lib/api-types.ts).

Lifecycle controls use migration [0041](../apps/api/alembic/versions/0041_reversible_lifecycle_controls.py): projects can be active, completed/delivered, or archived; clients, tasks, and milestones support revision-checked archive and restore. Client-to-project associations and task artifact revisions/evidence links are retained. Completed/archived projects are read-only until reopened; physical deletion is intentionally not exposed.

## Verification and boundaries

- New API tests exercise client visibility, project isolation, repeat requests, optimistic conflicts, assignment validation, dependency cycles, artifact history, advisory revision history, report immutability, assistant citation rejection, quota errors, cancellation and duplicate execution.
- Browser verification uses disposable SQLite and clearly injected AI fixtures. It proves UI/API/persistence wiring, not model quality or genuine human approval.
- SQLite migration upgrade/downgrade and metadata comparison passed. PostgreSQL cosine-ranking oracle passed using temporary tables. Full PostgreSQL migrations/concurrency, Redis recovery and S3 integration are separate optional checks; do not infer they passed from SQLite tests.
- The production frontend built successfully. Local startup migrated the existing demo database from 0018 to 0020 after a SQLite backup and no active queued/running operations were found. Existing administrator credentials were not reset.
- Final backend run: **145 passed, 9 skipped** (`RUN_PGVECTOR=1`, 181.47 seconds). Skipped checks require opt-in live/provider or external infrastructure; they are not passes.
- Full Playwright suite: **17 passed** (3.3 minutes), including agency/client/task persistence, project access, source-to-report review, responsive source reader, and AI fixture/retry workflows. The final source-to-report test also checked for hydration errors.
- Strict mypy: **57 source files, no issues**. TypeScript, ESLint, Ruff and production build passed. Editor diagnostics reported no errors in the API/app and web source paths. Existing dependency deprecation warnings remain.

### Live inference evidence

The latest [immutable live probe](../artifacts/evaluation/live-inference-1bfe82c1fc194cdc8a2c4e53438e2bdf.json) used real Gemini calls in an isolated API/worker harness, not the browser deployment:

| Stage | Actual result |
| --- | --- |
| Upload and parsing | 2 source spans; 196.396 ms |
| Requirement extraction | `gemini-2.5-flash`, HTTP 429, `quota_exhausted`, non-retryable; one physical provider attempt (563.268 ms); worker-stage elapsed 1432.349 ms |
| Embedding | `gemini-embedding-001`; 1 vector, 1024 dimensions; 1349.405 ms |
| Human review and complete live chain | Not completed; no extracted proposals; approvals were not impersonated |

Historical standalone classification succeeded for 13/27 cases and is preserved in the earlier report. This is not evidence that the new assistant or the complete upload-to-decision chain succeeded live. No fresh calls were made to evade the exhausted quota. Human-reviewed model-quality/semantic-support metrics and measured monetary cost remain unavailable.

Current limitations: impact suggestions are explicit link-based advisory analysis, not a validated AI effort estimator. The assistant is BM25-based record RAG, independently scoped questions, maximum 500 records and 12 retrieved records; it does not claim complete answers across arbitrary large projects or semantic citation correctness. Milestone lists are bounded at 200; action inbox at 100, recent activity at 50. Client selection currently shows the first 50 authorized clients. Client roles remain the existing read-only project reviewer role; contractual client signing/change-order management was not added.

## Start locally on Windows

Run from the repository root. The app is already running at `http://localhost:3000` with a local polling worker.

```powershell
# Restart existing accounts and data in production UI mode:
& .\scripts\stop-local.ps1
& .\scripts\start-local.ps1 -SkipAdminSeed -Production

# First-time setup instead prompts securely for an administrator password:
& .\scripts\start-local.ps1 -Production
```

This launcher uses `.cache/deliverygap-demo.db`, filesystem source originals and the real job handlers without Docker. It does not demonstrate PostgreSQL runtime retrieval: analysis reports `python_exact_sqlite` in this local mode. The configured PostgreSQL deployment path still uses database pgvector retrieval.

## Seed or reset a synthetic demonstration

```powershell
& .\.venv\Scripts\python.exe .\scripts\seed_supervisor_demo.py --complete --agency

# Repeating the seed reuses the same synthetic demo:
& .\.venv\Scripts\python.exe .\scripts\seed_supervisor_demo.py --complete --agency
```

The command prompts for the existing administrator password. Set `SEED_ADMIN_EMAIL` if using a different account. It reuses the single matching synthetic demo and its idempotency namespace, creates one only if none exists, and refuses ambiguous matches. It creates fictional requirements, scripted reviews, manual proposals, evidence, a report, a client, a milestone and tasks. It does **not** generate live AI results or genuine human approvals.

## 12–15 minute product walkthrough

1. **Problem (1 minute):** agencies need one evidence trail from agreement through changes to delivery. Open Dashboard and explain that counts are actual authorized records.
2. **Client and project (2 minutes):** create a client; open ShopFlow; set owner/members, client association and target dates. Reload to show persistence.
3. **Scope (3 minutes):** open the original synthetic document and exact source spans. Show AI extraction status. If quota is exhausted, show the recorded failure and explicitly switch to the labeled seeded scope. Review requirements and baseline history; only the presenter makes new real review decisions.
4. **Changes (3 minutes):** submit a request against a selected baseline. Show evidence quotations and business classifications, then expand technical retrieval details if asked. Distinguish seeded manual proposals from actual model results. Record a genuine reviewer decision only after inspection.
5. **Delivery (2 minutes):** create/edit a task, assign a milestone, inspect linked requirements and evidence. Open advisory impact and save the presenter's assessment. Missing evidence is not proof of missing implementation.
6. **Assistant/report (2 minutes):** show the read-only question flow and source-reference contract. Provider failure is a valid demonstrated state. Export an immutable report; show its task and scope snapshot.
7. **Limitations (1 minute):** acknowledge current provider quota, pending independent quality review, fixture-based browser AI, and local SQLite versus PostgreSQL deployment mode.

When quota is restored, use [the low-volume verification command](../scripts/verify_live_workflow.py) with `--stage extract --project-id <id> --email <email> --send-synthetic-data`. It stops for human review. After genuinely publishing a baseline, use `--stage analyze --baseline-id <id>` with the same project/email and synthetic-data flag. `--stage verify --operation-id <id>` checks persisted decisions without creating them. Do not claim the complete chain until that run and a genuine human decision exist.
