# DeliveryGap AI product acceptance — 2026-10-27

## Acceptance outcome

The integrated product has working core workflows, but the complete AI specification is **not fully accepted**. Earlier completion reports overstated the breadth of coverage. This report distinguishes product functionality, offline tests, and live inference. It does not present passing tests as human approval or model-quality metrics.

## Corrections implemented

- Commercial impact called an incorrect nested API path. Corrected the endpoint and added a browser save/reload check.
- Project costs and billing rates existed only in the API. Added editable financial inputs to Tasks & delivery, preserving unknown values as blank.
- Task durations were not editable from the product. Added duration input and browser scenario persistence coverage.
- Removing a task severed its upstream dependency. The simulator now reconnects the remaining dependency chain and rejects empty task graphs.
- Recovery selected closed risks in some cases, showed success as an error, and invented a local execution timestamp. It now selects an open risk, shows a success message, and reloads authoritative saved plans.
- Evaluation review accepted invented case IDs and could throw after a successful save. It now selects persisted runs/cases, validates case membership, captures the form before awaiting, and supplies the existing revision when editing a label.
- Delivery Intelligence hard-coded the Neon adapter instead of the configured provider. It now uses the shared provider abstraction, configured model, bounded evidence context and measured inference provenance.
- Task-only delivery claims now remain partial evidence. Stale evidence links are excluded, failed tests stay authoritative, and model output cannot change assessments or invent/cross-assign evidence references.
- Inspector nested configuration could disclose prompt templates. Recursive redaction now removes sensitive fields and includes persisted Delivery Intelligence provenance.
- GitHub sync now includes bounded issue and default-branch check metadata, preserves failed check conclusions, uses repository-specific IDs, saves valid artifact revision snapshots and does not revise unchanged evidence.
- New workflow mutation controls respect project role/status. The advanced analysis disclosures use explicit buttons and state to prevent native pre-hydration disclosure changes.
- Authentication browser tests wait for logout navigation before starting another sign-in.

## Capability status

| Capability | Verified behavior | Remaining limitation |
|---|---|---|
| Authentication, clients, dashboard | Existing API-backed navigation, account lifecycle and project access browser tests | Existing-account walkthrough on localhost:3000 requires the user to sign in; credentials were not reset |
| Documents and extraction | Parser/worker and source citations; live Gemini extraction created two drafts | Live test used an isolated synthetic API/worker harness, not a supervisor's browser session |
| Scope and baseline review | Persisted immutable baselines, review and change workflows in browser tests | Test approvals are synthetic fixture actions, not genuine human sign-off |
| Change analysis | Strict provider schemas, source-span/citation checks, project isolation, human decision; safe stage/condition diagnostics and malformed-span/schema regressions | Latest bounded live run received HTTP 429 at request decomposition; no retrieval/classification ran. Earlier Gemini 200 output had a unique exact quote of length 25 with `start=0,end=24`; code canonicalizes only that uniquely matching span. A separate legacy failure has no provider observations, so its exact stage remains unknown. No successful live scope finding is claimed. |
| Delivery Intelligence | Authorized unlinked evidence candidate discovery, configured-provider relevance assessment, ranked proposed links, reviewer acceptance/rejection; failed-test safeguards and provenance retained | Mocked integration verified, including persisted reviewer acceptance and rejection; no live semantic-discovery run claimed |
| Silent risks | Persisted deterministic signals and review | No model-generated risk explanations |
| Commercial impacts | Recorded assumptions and deterministic arithmetic; queued configured-provider explanation is separate and cannot change calculations | Mock-verified only; fee entry is an assumption, not contractual approval |
| Scenarios | Recorded task durations, dependency paths and persisted comparisons; queued configured-provider explanation is separate from results | Mock-verified only; single-parent graph and explicit days-reduction capacity assumption, not workforce optimization or ML |
| Recovery | Queued AI recommendations, structured action proposals, validated references, deterministic fallback, explicit approval, idempotent internal task execution and logs | Mock-verified AI; bounded live recovery call received HTTP 429 and used fallback. Client updates remain drafts only. |
| Project assistant | Live provider answer with validated citations to project records | Bounded BM25 corpus; not unrestricted database querying |
| Evaluation Lab | Revisioned reviewer annotations, immutable metric snapshots, classification/per-class and reviewed retrieval/grounding/citation/abstention/completion metrics | Metrics are unavailable when reviewer data is insufficient. Test fixtures are not real human annotations. |
| Inspector | Project-scoped sanitized provider/model/prompt version, candidate rankings, structured summaries/citations, provider observations, usage, latency, safeguards and review state | Raw prompts, source content, credentials and provider response bodies remain excluded; not a raw-database browser |
| Reports | Frozen exports and download path in browser suite | Existing report contents do not aggregate every newer module |
| GitHub | Configuration, PR/issue/check ingestion, provenance/history and authorization tested with mocked HTTP | No credentials supplied for live GitHub; bounded first pages and default-branch HEAD checks only |

## Live AI observations

Configured provider in this acceptance pass: Gemini; completion model `gemini-2.5-flash`, embedding model `gemini-embedding-001`.

The earlier opt-in extraction harness saved two cited drafts; assistant and Delivery Intelligence explanations also succeeded in an isolated synthetic API/worker harness. Historical Gemini HTTP 200 responses included a decomposition segment whose source was 25 characters, `start=0`, submitted `end=24`, and exact quote length 25. This verified exclusive-end mismatch is now safely corrected only when the exact quote occurs once and begins at the supplied start; ambiguous and invented spans remain rejected. The diagnostic records offsets and correction status, not the quote or prompt.

A separate legacy run failed validation in 28.7 ms without provider observations or stage diagnostics, so its cause cannot be established retrospectively. The latest bounded real-provider run received one HTTP 429 on `request_decomposition`; quota responses are non-retryable, and no decomposition, retrieval, classification, or findings followed. No further live request, including recovery, was made after that response. No successful live scope finding or live recovery proposal is claimed.

See the timestamped `live-inference-*.json`, `live-product-*.json`, and [bounded scope attempt](../artifacts/evaluation/live-scope-4f754f57aee44ea090ef1bc023ece826.json) in [evaluation artifacts](../artifacts/evaluation/). All contain synthetic data. These artifacts are harness evidence, not proof that a person approved the resulting drafts.

### Acceptance classification

- **Live verified:** Gemini extraction/embeddings, assistant response and Delivery Intelligence explanation in bounded synthetic harnesses. These do not prove live scope analysis, semantic evidence matching, or an AI-generated recovery proposal.
- **Mock verified:** Scope schema/span/citation failure paths; evidence discovery and reviewer acceptance/rejection; recovery proposal/reference/approval/fallback behavior; evaluation snapshots; Inspector redaction; scenario/commercial explanations; and GitHub evidence ingestion.
- **Deterministic:** Scenario calculations, commercial arithmetic, failed-test safeguards, recovery fallback, project authorization, evidence provenance, and reviewer approval gates.
- **Still incomplete:** Successful live grounded scope analysis and persisted findings; live recovery review/approval; live semantic candidate assessment; real reviewer-labeled evaluation; existing-account browser walkthrough using the user's own signed-in project.
- **External blockers:** Gemini quota exhausted with HTTP 429 on the bounded scope attempt; no authorized GitHub credentials were supplied. No further provider calls were made after quota exhaustion.

## Windows startup and demo preparation

The following dated acceptance results are historical. The Docker-free SQLite
launcher referenced by the original runbook is retired; use Neon PostgreSQL
for all application records. Configure `.env.local` and run from the repository
root:

```powershell
docker compose --env-file .env --env-file .env.local up --build -d
```

Normal startup does not apply schema migrations. Review and approve the target
Neon branch before running the migration tool. Do not use the disposable smoke
API as the presentation database.

```powershell
docker compose --env-file .env --env-file .env.local --profile tools run --rm -it seed-demo
```

The seed command writes synthetic records to the selected Neon branch. Review
the branch before running it. These records are fixtures, not human decisions
or live AI results.

## 14-minute supervisor script

| Time | Product action | Suggested explanation |
|---|---|---|
| 0:00–1:00 | Open dashboard and ShopFlow | “We need to know whether delivery evidence supports the client commitment. This is a fictional project.” |
| 1:00–2:30 | Open original source and its exact passages | “Every requirement can be traced back to what was agreed.” |
| 2:30–4:00 | Run extraction or inspect the timestamped real run; review drafts | “The model proposes requirements. I inspect citations before approving. This baseline is either a labeled fixture or my explicit review.” |
| 4:00–5:30 | Submit a new currency request against the selected baseline | “Retrieval finds relevant approved scope. Classification proposes an assessment. If validation fails, the product reports it and saves no invented finding.” |
| 5:30–7:00 | Open password-reset task, PR and failed email test; analyze delivery | “Task completion cannot override a failed acceptance test. An evidence gap also does not prove missing implementation.” |
| 7:00–8:15 | Refresh risks and open commercial impact | “These risks are deterministic signals. Costs come from the displayed assumptions: 10 hours at 40/hour gives 400 cost exposure; no fee is approved by this calculation.” |
| 8:15–9:30 | Run a two-day delay scenario | “This is a dependency calculation with recorded estimates, not trained forecasting.” |
| 9:30–11:00 | Draft recovery, inspect proposed action, explicitly approve and execute | “Only this internal task action can execute. Approval and execution are separate persisted steps. No message is sent to the client.” |
| 11:00–12:15 | Ask the assistant about checkout commitments; open citation | “The answer is read-only and grounded in this project's records. Insufficient evidence is an acceptable answer.” |
| 12:15–13:15 | Open AI Inspector | “Here are the actual provider, model, prompt version, usage and failures. These are measurements, not invented confidence scores.” |
| 13:15–14:00 | Show evaluation review and report download | “Labels must be entered by reviewers. We do not claim benchmark accuracy without reviewed ground truth. Reports preserve a review snapshot.” |

If a provider fails, show its saved error and the labeled deterministic inventory. Do not replay a fixture as though it were a live model answer. GitHub can be shown as a configuration/mock-tested integration until actual credentials are available.

## Test evidence

- Latest complete backend pytest after AI-gap continuation: **178 passed, 12 skipped**. Includes SQLite migration roundtrip tests and persisted evidence-review acceptance/rejection. PostgreSQL/Redis/S3 deployment checks were not established by this pass.
- Follow-up GitHub, risks and demo-seed checks after final changes: **9 passed**.
- Ruff check and formatting: passed. Strict mypy: passed across **89 application files**.
- Frontend TypeScript and ESLint: passed.
- Final production build: passed for all project routes.
- Latest complete Playwright suite: **21 passed in 3.6 minutes**. The recovery assertion was updated to match the actual persisted-action success notice; the rerun passed. A transient proxy ECONNRESET was logged during one retry path, but all browser tests passed.
- Live extraction/embedding opt-in: **1 passed**. Artifact: [live extraction evidence](../artifacts/evaluation/live-inference-523900da4b6747b1b5187faec6cb1d0f.json).
- Latest bounded live scope opt-in: **1 failed after one provider attempt** with HTTP 429 at `request_decomposition`; no retries, retrieval, classification or findings. See [live scope attempt](../artifacts/evaluation/live-scope-4f754f57aee44ea090ef1bc023ece826.json). No recovery call was made in that run after quota exhaustion. A separate earlier product harness recorded recovery HTTP 429 and deterministic fallback; no successful live recovery proposal is claimed.

The earlier browser runs exposed test-origin/logout-navigation defects and a decimal-format assertion mismatch; these were corrected before the final complete passing run. Existing-account browser acceptance and running the enhanced seed against the user's persistent project still require login. No credentials were reset and no human review was impersonated.

```powershell
& '.venv\Scripts\python.exe' -m pytest -q
& '.venv\Scripts\python.exe' -m ruff check apps/api scripts
& '.venv\Scripts\python.exe' -m mypy
pnpm.cmd --filter @deliverygap/web typecheck
pnpm.cmd --filter @deliverygap/web lint
pnpm.cmd --filter @deliverygap/web build
pnpm.cmd --filter @deliverygap/web exec playwright test
```

## Integration references

GitHub ingestion follows the official [issues API](https://docs.github.com/en/rest/issues/issues) and [check runs API](https://docs.github.com/en/rest/checks/runs). Issues are filtered to avoid duplicating PRs; checks are stored as evidence rather than automatically approving requirements.
