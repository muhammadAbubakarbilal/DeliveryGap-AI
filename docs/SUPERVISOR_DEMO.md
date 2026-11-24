# DeliveryGap AI — local supervisor demo

## What you can do

For the timed presentation, see the [company presentation
runbook](./COMPANY_PRESENTATION.md). This guide documents the local Windows
process launcher and a complete synthetic workflow.

DeliveryGap AI keeps approved requirements connected to change proposals,
reviewer decisions, and delivery evidence. Findings are proposals for human
review. Missing evidence is not proof that work was not implemented.

From the project UI, you can:

- create and find projects, and manage project membership and roles;
- upload or author source documents, inspect parsed passages, and download
  immutable originals;
- write source-cited requirement drafts, create revisions, approve or reject
  drafts, and publish immutable baselines;
- submit a manual change proposal without AI, or queue provider-backed
  extraction and analysis when configured and explicitly consented;
- review proposal evidence and record a lead's decision;
- record tasks, tests, and pull requests manually or import tasks/tests from
  CSV;
- link evidence to requirements, inspect pending/stale links and coverage, and
  accept or reject links;
- generate a frozen report, preview it, and download Markdown or CSV.

## Start the local demonstration

The Windows launcher runs FastAPI, Next.js, and the polling worker directly on
the machine. Application data goes to the Neon branch selected by
`.env.local`; uploaded originals use its private S3-compatible bucket unless
`SOURCE_STORAGE_BACKEND=filesystem` is explicitly selected. The local polling
worker runs durable jobs without Redis. Use a disposable Neon branch for a
presentation so demo records do not mix with unrelated work.

Install dependencies and configure the pooled `DATABASE_URL`, direct
`DATABASE_URL_UNPOOLED`, and private storage credentials in ignored
`.env.local`. Set `.env` from the example if needed. From the repository root:

```powershell
uv sync --frozen
pnpm.cmd install --frozen-lockfile
.\scripts\start-local.ps1
```

Startup checks database connectivity, migration head, storage availability,
API readiness, and the login route. It does not apply migrations. If the
launcher reports a revision mismatch, inspect the configured target and run
an explicit migration only after reviewing the pending revisions:

```powershell
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe heads
# After reviewing the pending revision and selected branch:
.\.venv\Scripts\alembic.exe upgrade head
```

The configured Neon branch must match the migration history before continuing.
The local polling worker does not need Redis. The current environment was
verified at migration `0047`; startup itself never applies migrations.

### Prepare a demo administrator

The local `.env.local` should contain `SEED_ADMIN_EMAIL`, `SEED_ADMIN_NAME`,
and `SEED_ADMIN_PASSWORD` (at least 12 characters). The password is not
committed or printed. If the configured account does not exist, bootstrap it
with the existing non-destructive seed command:

```powershell
$env:PYTHONPATH = "$PWD\apps\api;$PWD"
uv run --env-file .env.local -- python -m app.seed
Remove-Item Env:PYTHONPATH
```

The command creates an administrator only when the configured email is
absent; if it already exists, it changes neither its password nor its
permissions. Sign in at the printed local URL using the configured email and
password. SMTP recovery is not configured in this demo environment.

Stop only the launcher-owned processes with:

```powershell
.\scripts\stop-local.ps1
```

This stops local services; it does not delete database records, source objects,
or logs.

## Prepare ShopFlow

The selected Neon branch may already contain ShopFlow. If it does, open the
existing project and continue to the walkthrough below. Otherwise, create a
fresh synthetic project through the authenticated local API:

```powershell
$env:PYTHONPATH = "$PWD\apps\api;$PWD"
uv run --env-file .env.local -- python .\scripts\seed_supervisor_demo.py --complete
Remove-Item Env:PYTHONPATH
```

The seeder uses the same configured administrator credentials. It reuses the
single matching synthetic demo and its original idempotency namespace, creates
one only when none exists, and refuses to proceed if multiple matches make
the target ambiguous. It writes fictional records through the application API,
does not enable external AI consent, and does not call a provider.

The seed source is
[`datasets/synthetic_project/scope.md`](../datasets/synthetic_project/scope.md).
The key requirement is “Checkout accepts USD payments only.”

## Optional live Jira and Google Drive

The configured database currently has no Jira or Drive connection. OAuth
client configuration alone does not authorize either provider. To demonstrate
live synchronization, use an account and test project/file set you are
authorized to access, configure the provider credentials and exact callback
URLs described in [the integration operator guide](jira-drive-implementation.md),
then connect from the project **Integrations** page. Confirm the provider
identity and selected Jira project/Drive files before starting sync. Imported
material remains unapproved source/evidence and does not become an approved
baseline automatically. Do not claim a live connector demo until the OAuth
callback and a persisted sync have both succeeded.

The provider workflows and synthetic browser coverage do not establish that
the current account can authorize, browse, or sync external data.

## Complete UI walkthrough

### 1. Open the project and understand access

On **Projects**, open **ShopFlow — E-commerce Platform Development**. The
project page links to Documents, Requirements and baselines, Delivery evidence
and traceability, and Change findings.

An administrator can create a project with **New project**. In a project, open
**Members** to add an existing workspace user and assign a role. Leads manage
project settings and review requirements, findings, and evidence links.
Members can contribute sources, drafts, proposals, artifacts, and imports.
Reviewers have read-only project access. A user must already have a workspace
account before being added to a project.

### 2. Add and inspect source documents

Open **Documents and sources**:

1. Enter a document title and choose its purpose: scope, change request,
   meeting notes, or other.
2. Upload a PDF, DOCX, UTF-8 TXT, or Markdown file up to 10 MB. Alternatively,
   select **Enter manual text instead** and paste synthetic or authorized text.
3. Select **Upload source**. Parsing runs in the background; the list shows
   processing, ready, or failed status.
4. Open the document to inspect the parsed source passages and processing
   history. Use **Download original** to retrieve the preserved original.

Uploading and parsing do not extract, approve, or change requirements. If
processing fails, inspect the displayed error and use the retry action where
available. Never use real client documents for external AI without written
authorization.

### 3. Draft, review, and publish approved scope

Open **Review requirements and baselines**.

**Create a manual source-cited draft:**

1. Select **Create draft**, enter the requirement title and text.
2. Select the source document version and exact passage in the evidence picker.
   Check that the displayed quote actually supports the proposed wording.
3. Select **Save draft**.
4. A lead reviews the requirement and citation, then selects **Approve** or
   **Reject**. Use **Open cited source evidence** to jump to the exact source
   version and passage. Contributors can prepare drafts; approval is a lead
   decision.

To revise an existing requirement, choose **Create revision**. A revision is
saved as a new draft; a published baseline continues to refer to the exact
versions it originally included. Leads can select approved revisions and use
**Publish baseline** to create a new immutable baseline. To form a later
baseline, select its approved revisions explicitly.

Optional lead actions include splitting one requirement into multiple
source-grounded drafts or merging selected requirements into a draft. Existing
published baselines remain unchanged.

**AI extraction is optional.** It requires an available configured provider and
external-AI consent enabled by a project lead in **Settings**. Extraction sends
selected source text to that provider. Returned drafts still require citation
review and human approval; they are not automatically approved. Live provider
inference is not verified for this local demo.

For an AI engineering walkthrough, start with the synthetic scope source, run
provider-backed extraction only after deciding to transmit that source, inspect
the exact quotes, and have a lead approve the drafts and publish a baseline.
Continue to **Change findings** and submit a synthetic request against that
baseline. The completed job's **AI run inspector** exposes each atomic request,
BM25-only and vector-only rankings, hybrid RRF results, retrieved excerpts,
classification, citation validation, prompt/config hashes, model metadata, and
measured processing times. A lead then reviews and records the finding decision.

The **Retrieval experiment comparison** runs only the checked-in synthetic
fixture. A project lead must both enable project provider consent and confirm
the fixture will be sent for that specific run. The comparison uses identical
cases for BM25, vector, and hybrid retrieval, with hybrid-only classification.
The current ShopFlow labels are pending human review; therefore quality metrics
remain withheld. This is a reproducible experiment workflow, not evidence of
model quality until human-reviewed held-out data exists.

### 4. Record and review change proposals

Open **Change findings** and select a published baseline.

**Manual proposal (works without AI):**

1. In **Record a manual change proposal**, select the baseline and describe the
   requested change.
2. Select a proposed classification and provide the reasoning.
3. For a supported classification, cite the relevant approved requirement and
   exact supporting quote. If evidence is unavailable, do not claim a conflict
   or scope addition; use **INSUFFICIENT_EVIDENCE** or request clarification.
4. Select **Save manual proposal**.
5. A lead reviews the request and evidence, then selects **Confirm proposal**,
   **Dismiss proposal**, or **Request clarification**. The decision is saved
   with the finding history.

The supported terms are `IN_SCOPE`, `CONFLICT`, `POTENTIAL_SCOPE_ADDITION`,
`AMBIGUOUS`, and `INSUFFICIENT_EVIDENCE`. They describe a proposal, not a final
product or delivery decision.

**Provider-backed change analysis is gated.** A lead must enable external-AI
consent in project settings, and the worker and provider must be available.
The request is decomposed into atomic requests, compared with approved
baseline evidence using BM25 and semantic retrieval, then validated before
findings are saved. Inspect each request segment, retrieved candidate, and
source quote. Retrieval ranks are ordering signals, not confidence scores.
Failed jobs show their status and may be retried within the configured limit.
Do not enable consent unless you intend to transmit the submitted request and
approved passages to the configured provider.

Completed provider-backed jobs include the **AI run inspector** described
above. Earlier saved jobs may not contain detailed timings or all three ranked
lists; those missing diagnostics are reported as unavailable.

**Fixture-only demonstration:** the clearly labeled **Synthetic
demonstration only** section replays exactly “Add EUR and GBP checkout.”
against a baseline containing only “Checkout accepts USD payments only.”
It is a deterministic test fixture, not live AI, not a general classifier, and
not suitable for arbitrary requests.

### 5. Record delivery evidence and traceability

Open **Delivery evidence and traceability**.

**Record one artifact:** choose Task, Test, or Pull request; enter an external
identifier, title, status/result, and any useful description or URL. For a
test, include execution time and environment. Select **Save artifact**.

**Import tasks or tests from CSV:**

1. Download the task or test CSV template from the import form.
2. Fill it with your evidence. Standard task headers are
   `external_id,title,description,status`; standard test headers are
   `test_id,name,result,executed_at`. The UI lists optional columns.
3. Choose the CSV kind, select the file, and select **Preview CSV**. For custom
   headers, expand **Map custom CSV headers** and enter the matching source
   header names.
4. Inspect valid and rejected rows. Choose **Import valid rows even if some
   rows are rejected** only if you deliberately want a partial import.
5. Select **Confirm import**. The local worker processes the persisted job;
   check **Recent jobs** for completion or an error.

CSV requirement references create proposed links; they do not automatically
become accepted evidence. To link an artifact, choose the published baseline,
select the requirement and artifact, then select **Link evidence**. A lead can
accept at creation or review the proposed link afterward with **Accept** or
**Reject**. Leads can select multiple links and bulk-accept them. If an artifact
changes after a link was inspected, the link is stale and should be reviewed
again.

Use **Evidence coverage** to view all requirements, accepted current evidence,
requirements without accepted current evidence, or stale links. No accepted
link means evidence is not currently recorded; it does not prove that work is
missing.

### 6. Review coverage and generate a report

In the same page, choose a **Published baseline**. The overview shows
requirement count, accepted current evidence, missing current evidence, stale
links, and pending finding proposals.

Under **Baseline overview and frozen reports**, optionally filter by analysis
runs, finding classifications, and reviewer states. Leave selections empty to
include all matching findings. Select **Generate frozen report**. The worker
creates a snapshot from persisted data; check **Recent jobs** until it
succeeds. Then select **Preview snapshot**, **Download Markdown**, or
**Download CSV**.

A report is an immutable snapshot of the selected baseline and data at
generation time. Generate a new report to include later decisions or evidence
changes.

### 7. Finish the session

Use **Sign out** in the left navigation. Project data remains in the selected
Neon database for the next session.

## AI, fixture, and database boundaries

- Manual source, requirement, baseline, manual proposal, evidence,
  traceability, import, and report workflows do not need live AI.
- Live extraction and analysis support configured Gemini or Neon providers,
  an enabled worker, and explicit project consent. A live synthetic Gemini
  evaluation in a prior run returned 3/15 predictions with valid citations;
  other cases received HTTP 429/503, and a Neon evaluation returned HTTP 403.
  Those historical responses are not a current provider check. No live AI
  request was made during the current local-startup verification. AI quality
  still requires human-reviewed held-out data.
- The experiment comparison is synthetic-only and has a second per-run
  confirmation. Real source content must not be sent until the exact
  project and source are explicitly approved; project consent remains required.
- Evaluation includes measured timing, but latency is an observation of the
  current provider/runtime setup and is not a quality or confidence score.
- The synthetic currency fixture and automated browser-provider fixtures are
  deterministic test aids, not general AI or quality evaluation.
- The runtime uses Neon PostgreSQL. SQLite is limited to disposable automated
  test fixtures. Neon connectivity and migration revision were checked; the
  configured S3 bucket passed only a read-only HEAD check. Full S3 object
  lifecycle and PostgreSQL/pgvector behavior need separate acceptance.
- The local launcher uses a database-polling worker without Redis. This does
  not verify Redis/RQ recovery behavior.
- Do not delete local volumes or Neon data as a reset operation. A
  project-scoped demo reset is not currently available.

## Verification record

The authenticated API returned HTTP 200 for login, profile, project listing
and details, source, requirements, baselines, artifacts, and report retrieval.
The configured Neon branch reports migration `0047`. The existing synthetic
demo was read without reseeding: 12 source spans, 5 requirements, 2 baselines,
7 artifacts, and 1 report were returned. Its original download and report
preview/export returned HTTP 200. No project, credentials, or external
integration settings were changed during these checks.

The latest backend run passed **339 tests with 13 skipped** and 31 warnings.
The skips were 5 Linux PostgreSQL/Redis/MinIO infrastructure checks, 4
explicit live-AI opt-ins (kept disabled), 1 Windows symlink check, 1 pgvector
opt-in, and 2 PostgreSQL concurrency checks requiring a separate
`TEST_DATABASE_URL`. Ruff lint/format, mypy (117 files), frontend typecheck,
ESLint, and production build passed. Ten Playwright tests passed against an
isolated smoke API; they do not exercise Neon. No external AI inference or
integration operation was made.

## Checks

From the repository root:

```powershell
uv run pytest -q
uv run ruff check apps/api scripts
uv run mypy
pnpm.cmd typecheck
pnpm.cmd lint
pnpm.cmd build
pnpm.cmd --filter @deliverygap/web exec playwright test tests/scope.spec.ts
```
