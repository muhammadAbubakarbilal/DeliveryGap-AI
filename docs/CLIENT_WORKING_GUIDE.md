# DeliveryGap AI — client working guide

## Purpose

DeliveryGap AI helps a project team keep its agreed scope connected to later
requests, human review decisions, and delivery or test evidence.

The normal working chain is:

**Project → source documents → reviewed requirements → published baseline →
change proposals → human decisions → delivery evidence → report**

The application does not make contractual decisions. A finding is a proposal
to review, and an evidence gap means that evidence is not recorded or accepted
in the application; it does not prove that work was not implemented.

This guide describes the current application flow and the remaining
implementation gates. Demonstrations use a selected Neon branch and synthetic
ShopFlow data.

## Before you begin

For the company presentation, use the
[Neon-backed presentation runbook](./COMPANY_PRESENTATION.md). Use a
disposable Neon branch for synthetic data and follow the runbook's explicit
seed step if you want the complete showcase. The seed writes to the selected
branch and does not enable provider consent.

### Start the Neon-backed application

The app database must be Neon PostgreSQL. SQLite is reserved for isolated
automated tests, not interactive application use. Configure both Neon URLs in
`.env.local`; see [Neon setup](./neon-setup.md).

From the repository root in PowerShell:

```powershell
uv sync --frozen
pnpm.cmd install --frozen-lockfile
docker compose --env-file .env --env-file .env.local up --build -d
```

The app uses the selected Neon branch for persistent application records and
private original-document storage. Redis runs as a local supporting service.
Sign in with an existing account on that branch. Migrations are not
automatically applied; review the
branch schema and run them only as an explicit approved operation.

- Web application: `http://localhost:3000`
- API: `http://localhost:8000`
- Background worker: processes jobs through the configured Redis/RQ services
- Application data: Neon PostgreSQL on the selected branch
- Private source storage: the selected Neon branch's private Object Storage bucket

To stop the app and supporting services without deleting Neon data or local
volumes:

```powershell
docker compose --env-file .env --env-file .env.local down
```

Docker is required for this documented full-stack path. If Docker is
unavailable, do not switch to a local SQLite or PostgreSQL application
database; use isolated test fixtures only for tests.

### Open ShopFlow

The selected Neon branch may already contain **ShopFlow — E-commerce Platform
Development**. Open it from **Projects**. If it is not present, explicitly seed
the synthetic project into that branch:

```powershell
docker compose --env-file .env --env-file .env.local --profile tools run --rm -it seed-demo
```

This writes synthetic records to Neon. Review the selected branch before
running it. The seed leaves external-AI consent unchanged.

## Who can do what

| Role | Typical work |
|---|---|
| Workspace administrator | Create projects, manage workspace users, and access project administration. |
| Project lead | Manage project access/settings; approve or reject requirements; publish baselines; review findings and evidence links. |
| Project member | Add sources, prepare requirement drafts, submit change proposals, record artifacts, import CSVs, and link evidence. |
| Read-only reviewer | Inspect project records and reports without changing them. |

To add someone to a project, first make sure they have a workspace account.
Open the project, select **Members**, enter the existing user's email, choose
a role, and select **Add member**. The application does not currently send a
new-user invitation from this screen.

## Working flow

### 1. Create or open a project

**Where:** **Projects** in the left navigation.

An administrator can select **New project**, enter a project name and optional
description, and create it. Use project search to find an existing project.
Open the project card to reach its work areas:

- **Documents and sources**
- **Review requirements and baselines**
- **Delivery evidence and traceability**
- **Change findings**
- **Overview**, **Members**, and (for leads/admins) **Settings**

Start with a project that has a clear purpose and only add the people who need
access.

### 2. Add source documents

**When:** at project start, or when a new scope version, clarification, or
change request arrives.

**Where:** **Documents and sources**.

1. Enter a title and select the document purpose: scope, change request,
   meeting notes, or other.
2. Either upload a PDF, DOCX, UTF-8 TXT, or Markdown file (up to 10 MB), or
   select **Enter manual text instead** and paste the text.
3. Select **Upload source** or **Save manual source**.
4. Open the document from the library to see its processing status and parsed
   source passages. Use **Download original** when you need the immutable
   uploaded file.

Parsing makes text and source passages available. It does **not** create or
approve requirements. If parsing fails, read the error and retry when the
retry action is offered. Scanned PDFs/OCR and arbitrary file formats are not
supported as part of this demo.

### 3. Turn agreed scope into reviewed requirements

**When:** after adding the initial scope, or when approved scope needs a new
revision.

**Where:** **Review requirements and baselines**.

#### Create a source-cited draft manually

1. Select **Create draft**.
2. Enter a short title and one clear requirement statement.
3. In the evidence picker, select the source version and exact source passage.
4. Check that the displayed quote supports the requirement, then select **Save
   draft**.
5. A project lead reviews the text and citation. The lead selects **Approve**
   or **Reject**.

If an existing requirement needs editing, use **Create revision**. This adds a
new draft revision; it does not rewrite a previously published baseline.

#### Optional AI extraction

The **Extract requirement drafts** workflow can propose requirements from a
source. It is separate from document parsing. A lead must first enable
**External AI processing** in project **Settings**, and a working provider
configuration and worker must be available. The selected source text can be
sent to the configured AI provider. Every result remains a draft that a person
must inspect, correct, and approve.

Live provider-backed extraction has not been verified for this demonstration.
Use manual source-cited drafting when demonstrating the workflow without a
live provider.

### 4. Publish an approved baseline

**When:** after the lead approves the requirement versions that represent the
current agreement.

**Where:** **Review requirements and baselines**.

1. For each approved revision intended for this scope snapshot, select
   **Include this revision in the next baseline**.
2. Confirm the selected count and check that you have selected no more than
   one version of each requirement.
3. Select **Publish baseline**.
4. Refer to the resulting baseline by its identifier, such as `B1`.

A baseline is an immutable snapshot of specific approved requirement
revisions. A later edit or new approval does not change `B1`. To publish
updated scope later, approve the new revisions and publish another baseline,
such as `B2`.

### 5. Compare a new request with the baseline

**When:** a client or stakeholder asks for something new, clarifies a request,
or describes a change.

**Where:** **Change findings**.

There are two separate ways to record a comparison:

#### Manual proposal — available without AI

1. In **Record a manual change proposal**, select the published baseline.
2. Enter the requested change.
3. Select a proposed classification and write the reasoning.
4. Where the classification depends on baseline support, select the cited
   approved requirement and exact supporting quote.
5. Select **Save manual proposal**.

The person submitting the proposal supplies the classification and reasoning;
this workflow is not an AI result. Use the supported terms carefully:

- `IN_SCOPE`: the approved baseline supports the requested behavior.
- `CONFLICT`: the request explicitly conflicts with an approved condition.
- `POTENTIAL_SCOPE_ADDITION`: the request appears to extend the cited scope;
  other provisions may still cover it.
- `AMBIGUOUS`: the request needs clarification before a useful comparison can
  be made.
- `INSUFFICIENT_EVIDENCE`: the available approved evidence does not support a
  reliable conclusion.

These are proposal labels, not contractual determinations.

#### Provider-backed analysis — conditional

The **Analyze a change request** form queues asynchronous analysis against a
published baseline. It needs a lead's explicit external-AI consent, an
available provider, and the worker. If enabled, do not submit confidential
material unless its use with that provider is authorized.

After queueing, inspect job status, each decomposed request segment, retrieved
baseline candidates, and validated citations. A failed or partial job needs
review; retry it only after checking the displayed error. Retrieval ranks are
not confidence scores.

Live analysis against an actual model has not been verified for the current
demo. Do not describe a fixture or manually entered proposal as live AI.

#### Deterministic fixture — exact test case only

The **Synthetic demonstration only** section can replay the exact request
**“Add EUR and GBP checkout.”** against a baseline containing only
**“Checkout accepts USD payments only.”** This creates a labeled fixture
proposal for that test case. It is not a general classifier or a model
response; do not use it for other inputs.

### 6. Review a finding and record the human decision

**When:** after a change proposal or analysis is saved.

**Where:** **Change findings**, below the submission panels.

Read the submitted change, finding classification and reasoning, and both
sides of the evidence: the change-request quote and any approved-baseline
quote. A project lead then selects one of:

- **Confirm proposal**
- **Dismiss proposal**
- **Request clarification**

The choice is persisted as a reviewer decision with history. A reviewer
decision is separate from the original analysis; rerunning analysis does not
make an earlier proposal a human decision.

### 7. Record delivery and test evidence

**When:** as implementation tasks are planned, completed, or tested.

**Where:** **Delivery evidence and traceability**.

#### Add an artifact manually

1. Choose **Task**, **Test**, or **Pull request**.
2. Enter a unique external identifier, title, and status/result. Add a
   description or URL if useful.
3. For a test, include execution time and test environment when known.
4. Select **Save artifact**.

Use **View recent history** to inspect recorded revisions. Revise a manual
artifact when its information changes; imported CSV artifacts are updated by
previewing and importing an updated CSV.

#### Import tasks or tests from CSV

1. Select the task or test CSV kind.
2. Download the corresponding template and fill it with project evidence.
   Task headers include `external_id,title,description,status`; test headers
   include `test_id,name,result,executed_at`.
3. Select the CSV file and choose **Preview CSV**. If your column names differ,
   open **Map custom CSV headers** and enter the exact headers in your file.
4. Review row-level errors and the valid/rejected counts.
5. If some rows are invalid, correct the file and preview again. Only select
   **Import valid rows even if some rows are rejected** when partial import is
   intentional.
6. Select **Confirm import**, then wait for the import job under **Recent
   jobs** to finish. Check the job result before relying on the imported data.

CSV rows can propose requirement links, but importing does not automatically
accept those links.

### 8. Link evidence and review coverage

**Where:** **Delivery evidence and traceability**.

1. Select the **Published baseline** you want to inspect.
2. To link an artifact, choose its requirement version and artifact, then
   select **Link evidence**. A lead can explicitly accept the link at creation;
   otherwise, it remains proposed.
3. Review each link against the artifact revision recorded. A lead can
   **Accept** or **Reject** proposed links, or select multiple links and use
   **Accept selected links**.
4. Use **Evidence coverage** to view all requirements, requirements with
   accepted current evidence, requirements without accepted current evidence,
   or stale links.

If the artifact changes after acceptance, its old link is not silently treated
as current: it is shown as stale and needs review. A gap means there is no
accepted current evidence recorded for that baseline requirement; it does not
prove that the feature is absent or unimplemented.

### 9. Check the project overview and produce a report

The project **Overview** recommends a next action using saved project data.
It shows source and requirement totals, the latest published baseline,
accepted-evidence coverage, pending proposals, and changed evidence links.
Setup milestones show whether sources, requirements, and a baseline have been
recorded; they are not a delivery completion score. For another baseline,
open **Delivery evidence** and select that agreement in Traceability or Reports.

To create a report:

1. Open **Reports** in the project workflow navigation and select the intended
   **Report baseline**. This also selects the scope shown in Traceability.
2. Optionally expand **Customize report findings (optional)** to select
   analysis runs, classifications, and review states. Empty filters include
   all matching items. Imports and change analysis are not prerequisites.
3. Select **Generate frozen report**.
4. Wait for the report in **Import and report activity** to complete.
5. Select **Preview snapshot**, **Download Markdown**, or **Download CSV**.

The report is a snapshot of persisted data at generation time. Later decisions
or evidence changes do not alter it; generate a new report to capture updated
state.

## When a workflow is unavailable or fails

- **A project or document is missing:** confirm you opened the intended
  workspace/project and that your user has project access.
- **A write or review action is unavailable:** read-only reviewers cannot
  change records; baseline publication and review decisions require a lead or
  administrator.
- **A document is still processing:** allow the local worker to finish. If
  processing fails, read the error and use **Retry parsing** if offered.
- **A CSV preview rejects rows:** inspect the row diagnostics; correct required
  fields, status values, identifiers, timestamps, and column mapping before
  importing.
- **An import or report is queued:** check **Recent jobs** for `succeeded` or
  `failed`. Do not assume that queueing means the operation finished.
- **AI controls are disabled:** external-AI consent is not enabled, or there is
  no published baseline. A lead can review consent in **Settings**; provider
  access must also be configured.
- **An AI job fails:** inspect its safe error, provider availability, consent,
  and retry limit. Use the manual proposal flow if no live provider is
  available.
- **A session expires:** sign in again. Mutations are authorized by the API;
  frontend visibility alone does not grant access.

## What is currently ready

### Working application flows

- Local account sign-in/sign-out, project creation/listing, membership roles,
  and project-scoped access.
- Private document upload or manual text entry; asynchronous PDF, DOCX, TXT,
  and Markdown parsing; source passages; original download; and retry states.
- Source-cited manual requirement drafts, lead approval/rejection, revisions,
  immutable baselines, and source-grounded split/merge workflows.
- Manual change proposals and lead review decisions.
- Manual delivery artifacts; task/test CSV preview, validation, mapping,
  import confirmation, artifact history, evidence links, link review, and
  coverage gaps.
- Baseline-scoped overview counts and frozen Markdown/CSV report generation,
  preview, and download.
- A Neon-backed Compose runtime with Redis/RQ background jobs and
  S3-compatible private source storage.
- A grounded retrieval pipeline for queued analysis: it scopes source material
  to approved requirements in the selected baseline, caches embeddings, ranks
  with BM25 and dense cosine similarity, combines ranks with reciprocal-rank
  fusion, and validates citations before saving proposals.

## What remains in the implementation

The product has a connected core workflow but is **not fully release-accepted
or production-ready**. The following items remain open:

### Provider-backed AI acceptance

- Provider integration now supports Gemini and Neon. To use Gemini, first
  revoke any API key that was pasted into chat and create a replacement. Put
  the replacement only in the ignored `.env.local` file (never in source
  control, command history, or chat), for example:
  ```dotenv
  AI_PROVIDER=gemini
  GEMINI_API_KEY=<new-key>
  GEMINI_COMPLETION_MODEL=gemini-2.5-flash
  GEMINI_EMBEDDING_MODEL=gemini-embedding-001
  ```
  Restart the API and worker after changing provider settings. A live synthetic
  Gemini evaluation ran: 3 of 15 cases produced validly cited predictions;
  8 cases received HTTP 429 and 4 received HTTP 503. Full coverage and live
  extraction still need verification.
- The previously authorized Neon evaluation returned HTTP 403 before
  predictions. Neon users still need to verify plan/credits, model access, and
  local `NEON_AI_GATEWAY_BASE_URL`, `NEON_AI_GATEWAY_TOKEN`, and
  `NEON_EMBEDDING_MODEL` settings.
- Run actual model-backed requirement extraction and change analysis with
  explicit project consent and synthetic data.
- Verify the five requested ShopFlow cases: new scope, existing scope,
  conflict, ambiguity, and insufficient evidence.
- Human-review the development labels, then create/freeze a separate
  synthetic held-out project family. The evaluation tooling now supports
  per-class classification metrics and BM25/dense/hybrid retrieval metrics
  only after these review gates are satisfied.
- Run that held-out evaluation with live predictions and report metrics,
  failures, and sample limitations. Existing fixture tests do not establish
  model quality.

### Database, worker, and storage acceptance

- Verify migrations, vector search, constraints, and concurrency behavior
  against a disposable Neon PostgreSQL branch with pgvector available. SQLite
  tests are fixtures only and do not establish this acceptance.
- Run Redis/RQ and private S3-compatible storage failure/recovery tests using
  the disposable infrastructure harness.
- Rehearse a clean full-stack start and a tested backup/restore procedure.

### Product completeness and release quality

- The complete ShopFlow seed now creates findings, delivery tasks, fictional test
  evidence, reviewed traceability links, and reports through application APIs.
  Repeatability, report downloads, and outsider access denial are integration-tested.
  Running it writes synthetic data to the selected Neon branch; review the target
  branch before seeding.
- Add a safe reset scoped to only the synthetic demo project. Until then, do
  not delete volumes or Neon data to clear demo records.
- Complete broader cross-role/security, accessibility, keyboard/contrast,
  performance, and recovery verification.
- Implement optional P1 roadmap items: read-only GitHub pull-request import,
  advanced source highlighting/comparison, optional reranking, and associated
  polish. These are not required to use the current manual core workflow.

## Current verification and boundaries

The following dated records document earlier verification runs. In particular,
the Docker-free runs used SQLite and do not describe the current supported
application runtime, which requires Neon PostgreSQL.

### Company presentation preparation — 2026-10-26

- Backend suite: **117 passed, 8 skipped**; Ruff and mypy pass.
- Complete browser suite: **16 passed**, including source-to-report and role checks.
- A separate source-to-report run with explicit hydration-warning detection passed.
- Complete-seed integration verifies two runs without duplicates, retained B1,
  five-item showcase baseline, five manual proposal categories, 2/5 accepted
  evidence coverage, Markdown/CSV reports, and outsider access denial.
- OpenAPI and frontend API types regenerated from the running application schema.
- Frontend typecheck/lint and production build pass. The production-mode local
  startup was rehearsed with existing accounts/data preserved.
- Docker is not installed on this host; the real-service infrastructure tests
  remain unavailable. The complete seed has not yet been applied to the existing
  presentation account because administrator sign-in is still required.
- Live provider quality, PostgreSQL/Redis/S3 acceptance, and agency multi-tenancy
  remain outside these local demonstration results.

### Stabilization update — 2026-10-26

The corrupted extraction component was recovered from its committed implementation.
The evaluation worker test double now accepts and checks the worker's continuation
callback; no production worker change was needed. The retrieval comparison table's
TypeScript narrowing was repaired, and generated Playwright build output is excluded
from source linting.

Verification: **116 backend tests passed, 8 skipped**; **10 focused scope browser
tests passed**; frontend typecheck, lint, and production build passed. The skipped checks
require the disposable PostgreSQL/Redis/MinIO stack (5), PostgreSQL concurrency
configuration (2), or Windows directory-symlink support (1). Browser tests used
synthetic providers and emitted a hydration warning that remains to be investigated.
Live AI and production infrastructure acceptance remain open.

The following records describe the earlier demonstration verification:

The local services were started without Docker. API readiness and the web login
page returned HTTP 200; a browser signed in and opened the existing ShopFlow
project and its Documents, Requirements, Change findings, and Delivery
evidence screens. The local database contains persisted ShopFlow requirements,
B1, analysis runs, and findings.

Recorded checks include **105 backend tests passed, 8 skipped**, the focused
browser scope suite (**9 passed**), and frontend typecheck, lint, and
production build. Gemini adapter tests use mocked HTTP responses; browser and
provider fixtures use synthetic data and are not live AI inference.

That historical local app used SQLite and filesystem storage. It did not prove
PostgreSQL/pgvector, Redis/RQ, S3 recovery, live provider output, or AI quality.
The deterministic currency fixture is one exact test case and must be labeled
as such in any client presentation.

For the RAG evaluation rubric and safe live-evaluation command, see
[Evaluation](./evaluation.md). For technical verification detail, see
[Demo readiness](./DEMO_READINESS.md).
The product requirements and planned milestones remain in the
[Implementation Plan](../IMPLEMENTATION_PLAN.md).
