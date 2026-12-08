# Reviewer demonstration — 2026-11-03

Use the **simulated provider demonstration** while Gemini quota is exhausted. No AI operation is currently guaranteed to succeed live. Historical live successes are evidence, not a promise of current availability. Existing project records must remain untouched.

## Launch

Run PowerShell from `E:\PureLogics\final project`. Dependencies are already installed in the verified workspace. For a fresh checkout only, run `uv sync --frozen` and `pnpm.cmd install --frozen-lockfile`.

For the Neon-backed application, configure `.env.local` with the pooled and
direct Neon URLs and start the stack:

```powershell
docker compose --env-file .env --env-file .env.local up --build -d
```

The app persists to Neon PostgreSQL. Sign in with an existing account on the
selected Neon branch. Migrations are never applied by ordinary startup; review
the target branch and migration history before explicitly running them. Use a
disposable Neon branch for a synthetic walkthrough.

Stop with `docker compose --env-file .env --env-file .env.local down`.

The separate Playwright fixture adapter below is for automated testing only.
It uses temporary SQLite and synthetic accounts; it is not an application
runtime or a substitute for testing the selected Neon branch.

```powershell
Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
& '.venv\Scripts\python.exe' scripts\serve_smoke_api.py
```

In terminal 2, from the same repository root:

```powershell
$env:INTERNAL_API_URL='http://127.0.0.1:8001'
$env:NEXT_DIST_DIR='playwright-build'
pnpm.cmd --filter @deliverygap/web dev --port 3100
```

Open http://127.0.0.1:3100. Choose local-account login and use `admin@example.com` / `smoke-only-password`. These credentials are for the disposable test adapter only. For the 10–15-minute product walkthrough below, create a fresh named project; for the five-minute AI Engineering demo, use the pre-seeded ShopFlow Checkout project described later. Stop both terminals with Ctrl+C when finished. The adapter owns a temporary SQLite database, in-memory original storage and an in-process job executor. This is not the standalone production worker, PostgreSQL, Redis/RQ or private S3 acceptance. Data lasts only for that adapter session.

To replay the verified journey automatically, stop those two fixture terminals first, then:

```powershell
& 'apps\web\node_modules\.bin\playwright.cmd' test --config apps\web\playwright.config.ts --grep 'one arbitrary project completes' --headed
```

Playwright owns and stops its servers. Do not run another fixture server or test run concurrently on ports 8001/3100.

## 10–15 minute sequence

State first: “This run uses controlled provider fixtures. The application still performs ingestion, persistence, validation and approval checks; model quality is not being demonstrated.”

| Time | Action and point to show |
| --- | --- |
| 0–2 min | Create a new project with an arbitrary name. Enable AI consent in this isolated fixture environment. Upload a Markdown file containing `Checkout accepts USD payments only.` Open its parsed passage and original. |
| 2–4 min | Extract drafts, inspect the quotation, approve the requirement, select its revision and publish the baseline. Approved scope is a versioned snapshot. |
| 4–6 min | Submit `Add EUR and GBP checkout.` Run scope analysis against the baseline, inspect source support and confirm the proposal. A finding is a proposal until reviewed. Missing evidence is not proof of missing implementation. |
| 6–8 min | Add a test evidence record with description `USD checkout rejected` and state `failed`. Discover evidence, accept the proposed link on the Evidence page, then Analyze Delivery and confirm the supported finding. |
| 8–10 min | Refresh risks. Draft recovery. Show that execution is unavailable before approval; approve, reload, execute once, and inspect the created internal task. No client message is sent. |
| 10–12 min | Ask “What currency was approved for this project?” Open the answer's citation, then AI Inspector and its operation/provenance details. |
| 12–15 min | Show Evaluation Lab's dataset authoring and review controls. Treat any labels entered in this fixture demo as scripted synthetic examples, not human-review evidence; quality metrics stay unavailable unless the actual review gates are satisfied. Generate an executive report, download it, then reload to show persistence. |

Use the above narrow currency example because it matches the controlled fixtures, not because the product is restricted to that domain. Do not represent arbitrary fixture answers as genuine inference. Allow for first-page compilation before the presentation.

## Technical explanation supported by code

DeliveryGap helps delivery leads, reviewers and engineering teams compare approved promises, client changes and recorded delivery evidence. It preserves human decisions instead of silently treating generated findings as facts.

- **Architecture/persistence:** Next.js provides the UI and API proxy; FastAPI owns domain rules and project authorization. SQLAlchemy models and Alembic migrations persist source versions, baseline revisions, decisions, operations and report snapshots. Local SQLite acceptance does not prove PostgreSQL constraints or concurrency. See [API](../apps/api/app/main.py), [migrations](../apps/api/alembic/env.py).
- **Ingestion/extraction:** private originals are parsed into source passages; extraction proposes requirements with quotations for human approval. See [source jobs](../apps/api/app/jobs/source_jobs.py), [extraction](../apps/api/app/domains/sources/extraction.py).
- **Retrieval/classification:** BM25 lexical ranking and embedding similarity are fused with reciprocal rank fusion, then bounded candidates ground LLM classification. Retrieval scores are not confidence probabilities. See [grounded analysis](../apps/api/app/grounded_analysis.py).
- **Validation:** the gateway requests JSON with the supplied schema; services validate Pydantic outputs and source quotations/record membership. Partial completions fail closed. HTTP success alone is not valid inference. See [gateway](../apps/api/app/ai_gateway.py), [recovery service](../apps/api/app/domains/recovery/recovery_service.py).
- **Background work and safeguards:** persisted operations execute in workers, with retry/cancellation and consent checks. Recovery approval is separate from internal task execution; financial concurrency and project permissions are server-enforced. Local startup uses [the polling worker](../scripts/local_worker.py); this demo does not validate Redis/RQ recovery.
- **Assistant/Evaluation/Inspector:** [Assistant](../apps/api/app/assistant_service.py) retrieves project records with citations; [Evaluation](../apps/api/app/domains/evaluation/evaluation.py) compares retrieval/classification on labeled cases; [Inspector](../apps/api/app/domains/inspector/inspector_service.py) exposes sanitized provenance. Synthetic scores are not product-quality measurements.

## Evidence for all 15 AI-labelled features

| Feature | Genuine provider evidence | Presentation mode now |
| --- | --- | --- |
| 1. Requirement extraction | Historical bounded live extraction/embeddings passed | Fixture |
| 2. Requirement quality | No successful live evidence recorded | Fixture |
| 3. Change decomposition | Historical live response passed | Fixture |
| 4. Scope classification | Historical product probe passed; later quota blocked | Fixture |
| 5. Impact interpretation | No successful live evidence recorded | Fixture explanation; deterministic dependencies |
| 6. Evidence discovery | No successful live evidence recorded | Fixture |
| 7. Delivery intelligence | Historical bounded product probe passed | Fixture |
| 8. Risk interpretation | No successful live evidence recorded | Deterministic signals; fixture explanation |
| 9. Commercial explanation | No successful live evidence recorded | Deterministic arithmetic; fixture explanation |
| 10. Scenario explanation | No successful live evidence recorded | Deterministic simulation; fixture explanation |
| 11. Recovery Copilot | Historical gateway validation failed; retry blocked by quota | Fixture proposal; explicitly labeled fallback on failure |
| 12. RAG Assistant | Historical bounded product probe passed | Fixture |
| 13. Evaluation Lab | No complete accepted live quality run | Fixture; withhold quality claims |
| 14. AI Inspector | Historical sanitized live diagnostics exist | Inspect fixture operations or recorded live artifacts; not an inference feature itself |
| 15. Executive report | No successful live narrative evidence recorded | Persisted report workflow with fixture-backed AI inputs; not proof of live generation |

The [acceptance report](FUNCTIONAL_ACCEPTANCE_REPORT.md) links the historical artifacts. No new Gemini calls were made. The recovery failure occurred before typed-plan validation; the old diagnostics cannot distinguish truncation from missing/malformed content. The 2000-token recovery budget remains bounded and unchanged: insufficient evidence exists to claim a larger budget fixes the historical issue. New diagnostics distinguish `MAX_TOKENS` truncation, blocked completion and malformed response. Strict schema/citation validation remains intact; quota errors do not retry and transient retries remain capped at three attempts.

## Five-minute AI Engineering demo

This is a guided run of the existing smoke adapter, separate from the arbitrary-project workflow above. Start it in two PowerShell terminals from the repository root:

1. Terminal 1:

   ```powershell
   Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
   & '.venv\Scripts\python.exe' scripts\serve_smoke_api.py
   ```

2. Terminal 2:

   ```powershell
   $env:INTERNAL_API_URL='http://127.0.0.1:8001'
   $env:NEXT_DIST_DIR='playwright-build'
   pnpm.cmd --filter @deliverygap/web dev --port 3100
   ```

3. Open http://127.0.0.1:3100. Sign in as `admin@example.com` with password `smoke-only-password`. These are disposable test credentials in the isolated adapter only. The pre-seeded ShopFlow Checkout project already has an approved baseline with requirement `REQ-003`, “USD-only checkout,” sourced from `Checkout accepts USD payments only.` No manual setup or live provider access is needed.

| Time | Demonstration |
| --- | --- |
| 0:00–0:45 | Open ShopFlow Checkout → Evaluation Lab. Create a project dataset from the approved baseline; add the synthetic request `Add EUR checkout payments.`, label it `CONFLICT`, and select the USD-only requirement as relevant. Acknowledge the blind-review prompts and freeze the development dataset. State clearly that this is synthetic test data. |
| 0:45–1:30 | Open Analysis → AI Evaluation Lab, select the frozen dataset, choose all classification evidence methods, authorize the fixture evaluation, and run the retrieval comparison. Point out lexical/BM25, semantic/embedding, and hybrid/RRF results; these are fixture outputs, not live inference or quality evidence. |
| 1:30–2:30 | In Evaluation Lab, select the run and case. As `admin@example.com`, enter the independent `CONFLICT` judgment, rationale, and relevant requirement before revealing model predictions. Save blind labels, then reveal predictions and record the semantic-support judgments. |
| 2:30–3:30 | Open a second private/incognito browser, sign in as `reviewer@example.com` with the same smoke-only password, and open the same run/case. Confirm the prediction reveal control is absent before saving. Record an independent `AMBIGUOUS` classification and rationale. These are **simulated test participants and scripted test judgments**, not actual independent human reviewers. |
| 3:30–4:15 | Return to the first browser. Freeze a review snapshot. Show the disagreement/adjudication flag and that classification and retrieval metrics remain unavailable; do not report the scripted labels as human-reviewed scores. Repeat snapshot freeze only if demonstrating immutable snapshot history. |
| 4:15–5:00 | Open Analysis and run `Add EUR and GBP checkout.` against the approved baseline. Open AI Inspector: show the successful operation's evidence, request-decomposition stage timings, and citation validation. To inject the controlled failure from a third PowerShell terminal, run the snippet below, then queue the same analysis once more and show `temporarily_unavailable` in failure diagnostics. This is an injected fixture failure, not an actual provider outage. |

```powershell
New-Item -ItemType Directory -Force '.cache' | Out-Null
$hook = Join-Path '.cache' 'playwright-provider-fault.json'
$temp = "$hook.tmp"
Set-Content -Path $temp -Value '{"kind":"analysis","action":"fail"}' -NoNewline
Move-Item -Force $temp $hook
```

To run the complete browser journey automatically, stop the manually started API/UI terminals first, then run from the repository root:

```powershell
& 'apps\web\node_modules\.bin\playwright.cmd' test --config apps\web\playwright.config.ts --grep 'synthetic AI engineering demo preserves blind reviewer disagreement' --headed
```

Playwright starts and stops its own isolated fixture services. The test scripts both reviewer accounts and the controlled Inspector failure; it is verification, not actual human participation.

For provider-free replay of the saved synthetic artifacts, run in a third terminal (or after shutting down the two UI terminals):

```powershell
& '.venv\Scripts\python.exe' scripts\summarize_saved_ai_experiments.py
```

The script recomputes summaries from the checked-in saved artifacts and makes **zero live provider calls**. It reports synthetic, pending-human-review retrieval results; classification F1 is withheld. Do not pass an output path unless you intend to create/replace a summary file. Stop both demo terminals with Ctrl+C. The adapter uses temporary SQLite and in-memory storage, and its seeded accounts, labels, provider outputs, and injected failure are all simulated. This does not establish real-human agreement, live-provider success, PostgreSQL migration validity, or Redis/RQ behavior.

## Presentation blockers and limits

Gemini quota, historical unverified recovery inference, PostgreSQL/pgvector, Redis/RQ, S3/MinIO and successful external GitHub integration remain blocked or unverified. Do not click live integration sync or promise live AI. See the acceptance report for other known gaps and test skips. This demonstration is not full-suite or production-infrastructure acceptance; no 100% acceptance claim is warranted.

Verification snapshot (2026-11-03): the focused synthetic reviewer/Inspector Playwright journey passed; 7 annotation and migration tests passed; frontend typecheck and production build passed. ESLint reported no errors and one unrelated existing unused-variable warning in `project-risks.tsx`. PostgreSQL validation remains outstanding because no isolated PostgreSQL environment was available. No complete suite, live Gemini run, or actual human review is claimed. Keep the presentation machine awake and allow first-page compilation time; stop all manually launched demo terminals after use.
