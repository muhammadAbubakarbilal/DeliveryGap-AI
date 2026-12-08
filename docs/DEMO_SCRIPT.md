# DeliveryGap AI — Supervisor Demonstration Script

This local, synthetic-data walkthrough is designed for approximately 12–14
minutes. Complete setup before starting the timer. Do not use shared or
production data.

## Prerequisites
- Use a disposable local environment, database branch, and private storage
  configured as described in the README. Do not connect Jira, Google Drive, or
  another external integration for this walkthrough.
- Prepare a UTF-8 text file named `checkout-payment.txt` from the exact text in
  Step 2. It is synthetic demo content, not a client document.
- Have a workspace administrator account ready. For an empty local development
  database only, the initial admin setup may use `admin@example.com` /
  `smoke-only-password`. These credentials are for a disposable local seed only.
- A provider is not needed for manual source, scope, evidence, and delivery
  coverage steps. Steps 5, 6, 8, and 10 use hosted AI only when a provider is
  configured and a project lead/admin has enabled external AI processing.
  Delivery analysis may also request an AI-drafted explanation, and the
  optional investigation agent is provider-dependent; neither is needed for
  the deterministic coverage demonstration. Step 10 also requires per-run
  authorization to send the synthetic fixture.
- The running local database-polling worker is required for parsing uploaded
  sources and provider-backed background jobs.

## Starting the application
- Install dependencies and configure ignored `.env.local` for a disposable
  database branch and private source storage. The launcher checks the database
  migration head and storage; it does not apply migrations or seed data.
- From the repository root, run:
  ```powershell
  .\scripts\start-local.ps1 -NoWorker
  ```
- If an initial local administrator is needed, follow the non-destructive seed
  instructions in the local supervisor runbook against that disposable
  database. The FastAPI lifespan does not run seed functions automatically.
- Open the local URL printed by the launcher and sign in. Confirm the health
  check succeeds before starting the timed walkthrough.

## Step 1 — Create synthetic projects and prepare an isolation check (deterministic, ~1 min)
- On **Projects**, choose **New project**, then **Create project**. Name the
  primary project `Synthetic demo — payment delivery review` and describe it as
  synthetic local walkthrough data. Open its project card after creation; the
  project is not automatically opened.
- Create a second empty project named `Synthetic isolation check` the same way.
  Return to the primary project. The primary project should display the
  **Synthetic demo** badge.
- Copy the primary project ID from its URL. Stop the local services, then
  restart with `.\scripts\start-local.ps1 -WorkerProjectId <primary-project-id>`.
  The local worker requires this explicit project scope and will not poll or
  recover jobs from any other project.
- At Step 7, revisit the second project and confirm that the first project's
  requirements, evidence, and analysis are not displayed there. This is a
  UI spot-check, not a complete security assessment.

## Step 2 — Upload the synthetic scope source (deterministic, ~1.5 min)
- In the primary project, open **Sources**. Under **Add a document**, set
  **Document title** to `Synthetic checkout requirements`, leave **Document
  purpose** as **Scope**, select `checkout-payment.txt` under **Source file**,
  and choose **Upload source**.
- Open the source from the **Document library**. Wait until parsing is
  **ready**; the local worker creates parsed passages for the requirement
  picker. If parsing fails, inspect the displayed error and use **Retry
  parsing**. Do not proceed as if passages exist while the source is queued,
  processing, failed, or needs manual input.
- The file must contain this exact text:

  ```text
  Checkout and Payment

  The checkout module must accept payment by credit card and debit card.
  Payments must be processed within 3 seconds of submission.
  The system must display a confirmation screen after successful payment.
  Failed payments must show a clear error message and allow retry.
  All payment data must be encrypted in transit using TLS 1.3 or higher.
  Refund requests submitted within 30 days must be processed automatically.
  The checkout flow must work on mobile and desktop browsers.
  ```

## Step 3 — Draft and approve source-cited requirements (deterministic, ~2 min)
- Open **Agreed scope** and choose **Create draft**. Manually create drafts
  from these three statements in the uploaded source:
  - Payments must be processed within 3 seconds of submission.
  - The system must display a confirmation screen after successful payment.
  - Failed payments must show a clear error message and allow retry.
- For each draft, choose the ready **Document version**, select its exact
  **Source passage**, check the **Exact quote**, and choose **Save draft**.
  Parsing makes passages selectable; it does not automatically create
  requirements.
- As the project admin/lead, review each draft and citation, choose **Approve**,
  then select **Include this revision in the next baseline**. Approval is a
  human decision. If the source picker has not loaded its passage, wait or
  refresh rather than saving an uncited draft.

## Step 4 — Publish the agreed scope baseline (deterministic, ~30 sec)
- In **Publish selected scope**, confirm the three approved revisions are
  selected and choose **Publish baseline**. Note the baseline number, normally
  **B1** for this new project.
- The baseline freezes the selected approved revisions. Later edits create new
  drafts and do not rewrite this baseline. A published baseline records agreed
  scope; it does not prove implementation.

## Step 5 — Review a change request (manual, or provider-backed, ~1.5 min)
- Use this request in **Change reviews**:

  ```text
  Add support for PayPal as a payment method at checkout.
  ```

- **With project consent disabled:** **Queue change analysis** is unavailable
  and the page explains that AI assistance is off. If no provider is configured,
  do not queue an AI job even if consent is enabled; it can fail in the worker.
  In either case, use **Record a manual change proposal**, select B1, enter the
  request, choose a human-defensible proposed classification, add reasoning,
  and choose **Save manual proposal**. For example, **Insufficient evidence**
  can record that PayPal is not explicitly named in the approved text; it is a
  human proposal, not a system conclusion about implementation.
- **With a configured provider and explicit project consent:** select B1, enter
  the request under **Analyze a change request**, and choose **Queue change
  analysis**. This creates a saved operation. The local worker may show
  **queued**, **running**, **succeeded**, or **failed**; only a completed result
  has findings to inspect. Do not predict its classification.
- If the operation is still running after 20 seconds, choose **Cancel
  analysis** if available and report its actual status. A failed operation
  shows an error and may offer **Retry failed analysis**. Do not present an
  incomplete run as a result.

## Step 6 — Inspect provider claim verification (provider-dependent, ~30 sec)
- Open **More project tools** → **AI and evaluation tools** → **AI Inspector**.
  For a succeeded change-analysis operation, choose **View technical details**,
  expand **Human review state**, and choose **View claim verification** for a
  finding.
- **Without a provider, or if Step 5 used the manual path:** the manual proposal
  is not an AI operation, so there is no claim-verification panel for it. The
  AI operations list may be empty. Do not treat that absence as a failed manual
  workflow.
- **With a completed provider-backed operation:** inspect the saved
  provider/model provenance and verification when present. If the panel says
  **No claim verification was recorded**, report that state; structured claim
  verification is not guaranteed for every provider response. A verification
  is diagnostic evidence, not reviewer approval or proof of implementation.

## Step 7 — Compare synthetic delivery evidence with scope (deterministic, ~3 min)
- In **Delivery**, use **Record delivery evidence** to add two unmistakably
  synthetic records. Do not describe them as executed tests:
  - **Kind:** Test; **External identifier:** `SYN-DEMO-01`; **Title:**
    `Synthetic demo only — confirmation check (not executed)`; **Status or
    test result:** `pass`; **Description:** `Synthetic presentation record;
    no test was run.`
  - **Kind:** Test; **External identifier:** `SYN-DEMO-02`; **Title:**
    `Synthetic demo only — payment timing check (not executed)`; **Status or
    test result:** `failed`; **Description:** `Synthetic presentation record;
    no test was run.`
- In **Traceability**, select B1. Link the first record to the confirmation
  requirement and the second to the three-second requirement. As admin/lead,
  select **Accept this link when saving** for each. Leave the failed-payment
  requirement without a link.
- Open **More project tools** → **Delivery and planning** → **Compare delivery
  with scope**. Select B1 and choose **Analyze Delivery**.
- The persisted deterministic analysis can show **Evidence supports delivery**
  for the accepted `pass` record, **Contradictory evidence** for the accepted
  `failed` record, and **No linked evidence** for the unlinked requirement.
  These outcomes describe the entered synthetic records; they do not establish
  that any real test ran or that implementation is present or absent.
- With consent disabled, this analysis uses deterministic evidence rules. If
  project consent is enabled, the service may also request an AI-drafted
  explanation; deterministic assessments and evidence IDs remain authoritative,
  and provider failure or invalid output falls back to the deterministic
  explanation.
- Now open **All projects**, choose **Synthetic isolation check**, and inspect
  **Agreed scope**, **Change reviews**, and **Delivery**. Confirm the primary
  project's records are not shown; return to the primary project afterward.
- The separate **Delivery Investigation Agent** is a synchronous, provider-
  dependent advisory, not a background job. Its evidence search returns
  artifact details but not the artifact-to-requirement link associations, so
  do not rely on it to answer which requirement has no linked evidence. Use the
  deterministic coverage results above for that question. With no consent, the
  agent shows a consent notice and no run form. With consent but no provider,
  submitting it can return a provider error. A provider-backed investigation
  can take up to 90 seconds, is not saved as an AI operation, and its result is
  held in the current page; it is outside the timed path. Do not start it if
  that would exceed the 14-minute limit.

## Step 8 — Use adaptive retrieval in RAG Explorer (provider-dependent, ~1 min)
- Open **More project tools** → **AI and evaluation tools** → **AI Inspector**.
  In **RAG Explorer**, select B1, enter this **Retrieval query**, choose
  **Adaptive retrieval (classify query, select strategy)**, and choose
  **Retrieve evidence**:

  ```text
  payment confirmation and error handling
  ```

- **Without project consent:** the endpoint returns a consent-required response
  before provider-backed classification, rewriting, planning, or embeddings;
  no retrieval result is produced. With consent but no configured provider,
  do not expect a fallback ranking: query/document embeddings still need a
  provider, so the request can show a provider failure.
- **With a provider and explicit project consent:** the exact query is not
  covered by the deterministic classification rules, so adaptive mode may use
  the configured model for classification. Embedding retrieval is required;
  rewrite or multi-hop completion calls depend on the selected strategy. Review
  the displayed strategy, candidates, source provenance, and trace without
  inventing conclusions. Retrieval scores are ranks, not confidence
  probabilities.
- Project consent must already be enabled before this request. The adaptive
  endpoint checks authorization and consent before any provider-backed
  preprocessing. If the synchronous request does not return promptly, do not
  claim a completed search or wait beyond the overall demo time limit.

## Step 9 — Inspect extraction metadata for the same source (deterministic, ~30 sec)
- Return to **Sources**, open `Synthetic checkout requirements`, and expand
  **Document extraction** in the **Source viewer**.
- Review the displayed complete/partial status, text-processing steps,
  table/image counts, warnings, and OCR status. This is metadata about parsing,
  not a review of requirement meaning. If metadata is unavailable or partial,
  report that state rather than inferring extraction quality.
- This is the same uploaded source used in Step 3: its parsed passages support
  manual draft citations, but parsing does not automatically create or approve
  requirements. OCR and visual interpretation are not performed automatically.

## Step 10 — Run a bounded synthetic evaluation (provider-dependent, ~1.5 min)
- Open **More project tools** → **AI and evaluation tools** → **Evaluation Lab**.
  Use the bundled **Synthetic · clinic-v1** dataset; it is a separate synthetic
  evaluation fixture, not the payment project's source or delivery data.
- **With project consent disabled:** the page shows the consent notice and
  does not offer a runnable form. If consent is enabled but no provider is
  configured, do not submit; a queued job can fail in the worker. In either
  case, do not claim evaluation results.
- **With a configured provider and explicit project consent:** keep the
  configured completion model and prompt, leave the retrieval method at
  **RRF hybrid**, select **Retrieval only (no completion calls)**, authorize
  sending the selected synthetic fixture for this run, and choose **Run
  retrieval comparison**. This still requires provider embeddings, the local
  worker, and the per-run authorization checkbox.
- The saved operation shows queued/running/failed/succeeded status. If it is
  still running after 20 seconds, choose **Cancel experiment** if available and
  report the status; if it fails, show the error and do not retry during the
  timed demo. On success, note that this fixture is
  `pending_human_review`: classification quality is withheld, and any
  provisional retrieval measurements against proposed references are not
  human-reviewed quality scores or evidence of real-world performance.

## Troubleshooting
- **Startup fails:** use only the disposable local database branch and storage.
  The launcher does not migrate or seed; if migration heads differ, stop and
  follow the reviewed migration procedure in the README. Do not point the
  launcher at shared or production data.
- **Source remains queued/processing or fails:** confirm the local worker is
  running. Read the displayed error; retry parsing only when the UI offers it.
- **A provider step is unavailable:** check the configured provider and
  project consent. Use the manual proposal and deterministic delivery analysis
  instead; do not invent AI output.
- **An operation remains queued/running:** cancel when available, state the
  status, and continue only if the remaining steps fit the 14-minute limit.
  A cancelled, failed, or pending operation is not a completed result.
- **Integration question comes up:** this script uses no Jira or Google Drive
  integration and makes no claim that either connector is configured or
  working.
