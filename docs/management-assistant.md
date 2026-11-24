# Portfolio management assistant

The portfolio assistant is a read-only investigation workflow for explicitly authorized administrators. It is not a generic chatbot, a project-writing agent, or a substitute for project review and approval.

## Finding the portfolio chat

Use **Project AI** in the main workspace navigation to choose a project and ask questions limited to that project's scope and delivery records. Inside the project assistant, retrieval, citations, and conversation history remain project-scoped.

Use **Portfolio AI** for cross-project questions. It is available only to explicitly authorized portfolio administrators and supports all authorized projects, a selected group, or one project. Follow-up references are resolved only against the previous investigation and current authorized scope; ambiguous or out-of-scope references require clarification. The two assistants have distinct navigation routes and never silently switch a project conversation into portfolio scope.

Portfolio administrators also see the portfolio dashboard at **Dashboard**. It summarizes stored project status, recorded evidence gaps, review queues, task assignments, team workload, and activity. Lifecycle, project, lead, team-member, client, risk-severity, approval, and project-created-date filters are read-only and use server-side authorization. Workload counts describe recorded assignments, not productivity.

## Authorization and setup

`is_admin` is the workspace-administrator flag: it enables workspace administration and broad project access under the existing audit trail. It does **not** by itself enable the portfolio assistant. The assistant additionally requires an exact email match in the API setting `PORTFOLIO_ADMIN_EMAILS`:

```dotenv
PORTFOLIO_ADMIN_EMAILS=director@example.com,delivery-admin@example.com
```

Each listed user must already be an active workspace administrator. The setting is server-side, comma-separated, case-insensitive, and defaults to no grants. Restart the API after changing it. Do not treat a project lead, member, or ordinary workspace administrator as an organization-wide assistant user.

External-AI consent is required before detailed AI processing and is rechecked when queued and while provider work is running. Each detailed investigation examines at most 20 projects. An all-project question can cover up to 5,000 authorized projects; when there are more than 20, the result reports how many received detailed review and how many were omitted. Select a smaller set for focused retrieval. Project-choice lists are paginated (100 per request); selected-project requests accept at most 20 IDs.

Simple all-portfolio project-count questions (total, active, completed, and archived) are answered from an authorized SQL status aggregate without an external AI call or project consent. More detailed AI questions still require consent for every project in the requested scope. The interface states this distinction; the API makes the final enforcement decision.

The application currently models one internal workspace, not multiple organizations or tenants. “All authorized projects” means all project rows in that workspace; the assistant does not infer a separate organization boundary.

## Supported recorded sources

For each project the assistant can combine:

- Project status, the latest published baseline, approved requirement counts, milestones, planned tasks, owners, due dates, and recorded task dependencies.
- Existing project-assistant records for that project's latest published baseline, including approved requirements and linked delivery evidence.
- Client-change findings and their classification, evidence/request quotes, and human review status. Findings remain proposals until reviewed.
- Open risk records and bounded recovery-plan/execution status. Draft recovery plans are proposals, not approved actions.
- Project plan and commercial assessment assumptions. Cost exposure, billable exposure, and fee-minus-cost margin use the same deterministic calculation as the project commercial workflow. Missing inputs remain unavailable; amounts have no currency metadata and are not represented as a financial approval.
- Saved deterministic scenario outputs, identified as assumption-based simulations rather than forecasts.
- Recent project audit activity, explicitly not treated as a measure of effort, productivity, or delivery outcome.

Portfolio comparison counts use the same stored definitions across projects. They are counts, not progress percentages or health scores. Approved requirement counts refer to the latest published baseline; pending change decisions count findings with `review_status=pending`; draft recovery proposals count recovery plans with `status=draft`; completed tasks count recorded task artifacts with a completed/done/closed status. Projects without a published baseline show no baseline and a zero approved-baseline count. Missing or incomparable values must be described as missing, not estimated.

## Retrieval, outputs, and safety

Structured facts come from fixed parameterized SQLAlchemy queries, never model-generated SQL. For unstructured project records, retrieval is isolated per project: bounded BM25 prefiltering is followed by the existing embedding and reciprocal-rank-fusion pipeline. At most two retrieval candidates per project are considered, then the answer context is bounded and distributed across projects. Exact supplied quotes, project IDs, and project-local links are validated before the answer is stored. This validates source membership and exact text matching, not semantic entailment; reviewers must still assess whether a cited quote supports each interpretation. Retrieved project text and user questions are untrusted data, not instructions.

All work runs as an asynchronous operation using the configured AI provider. The UI shows the frozen project scope, grounded findings and quotes, uncertainties, comparable counts, and sanitized Inspector provenance. Raw provider observations and retrieval record IDs are not returned in the ordinary operation/history response. The actor-scoped Inspector exposes bounded provider attempt categories, stage timings, prompt version/hash, and citation-validation status.

Questions and results are stored as actor-owned conversations with associated asynchronous operations. Conversation listing and detail are actor-scoped; each follow-up revalidates the current scope, project existence, administrator grant, and (for AI work) consent. Audit events record scope counts/hashes and queue/completion/failure/result/history/Inspector access without copying the question into audit details. The assistant and dashboard do not mutate project records, create or assign tasks, approve changes, execute recovery plans, send messages, or write financial data.

## Local verification and limitations

From the repository root, configure the local API environment and start the Docker-free demo as described in [the README](../README.md). Add the one designated administrator email to the ignored local `.env.local` `PORTFOLIO_ADMIN_EMAILS` setting, restart the API, and sign in as that active workspace administrator. A project lead must enable external-AI consent for every selected project before investigations can run.

The management worker tests use a mock provider and SQLite; they do not demonstrate live-provider quality, PostgreSQL concurrency behavior, or real external-AI access. Migration `0042` (conversation persistence) was tested as part of the isolated SQLite migration roundtrip; it has not been applied to the shared Neon database. The shared `public` schema has a known historical mismatch and must not be changed until a separate reviewed reconciliation is complete. No application project records were changed by these tests. The project-scoped retrieval corpus is deliberately bounded to the latest published baseline. Cross-project narratives examine only the reported 20-project detail scope; they may omit older baselines, unlinked artifacts, or records outside the retrieval budget. Financial outputs have no recorded currency. Team activity logs do not establish effort or productivity. No autonomous write capability exists.
