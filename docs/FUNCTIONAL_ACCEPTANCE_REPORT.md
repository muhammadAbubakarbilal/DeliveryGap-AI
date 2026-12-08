# Functional acceptance — continued 2026-10-29

## Reviewer-readiness continuation

The existing 49-scenario / 199-backend-pass / 13-skip baseline is preserved; this continuation does not claim a new comprehensive run. Control counts remain **146 PASS, 1 BLOCKED, 311 NOT TESTED**. See the concise [reviewer walkthrough and startup commands](REVIEWER_WALKTHROUGH.md).

- **PASS:** the complete arbitrary-project browser journey reran successfully (1/1), including uploaded Markdown, extraction, baseline approval, change analysis, evidence discovery and review, delivery analysis, risk refresh, approval-controlled recovery execution, assistant citation navigation, Inspector, evaluation and persisted report download. Providers were explicitly simulated. [Result](../.cache/reviewer-journey.json), [individual actions](../.cache/reviewer-journey-actions.json).
- **PASS:** fresh SQLite migrations, real FastAPI and Next.js processes, login through the frontend proxy, new project creation, and a separate polling worker parsing a persisted source job. The temporary environment was stopped and removed; no existing database or external provider was contacted. The first probe omitted the required Origin header and correctly received 403; correcting the probe produced 200 login. [Sanitized readiness results](../.cache/reviewer-readiness.json).
- **FAIL → PASS (DG-06):** malformed Gemini candidates (`null` or string) escaped as `AttributeError`, bypassing controlled provider failure handling. A type check now rejects them through nonretryable validation failure. Offline regression preserves strict validation and verifies no response/input text leaks into diagnostics. Completion observations now distinguish truncated output, blocked completion and malformed response, and record the configured output budget. [Gateway/test](../apps/api/tests/test_ai_gateway.py).
- **PASS:** final focused backend regression: **39 passed, 1 skipped** (Windows directory symlink privilege), covering gateway retry/quota/partial-response handling, recovery validation/approval and local storage/worker behavior. No new live request or full backend suite was run. [Result](../.cache/reviewer-targeted.xml).
- **PASS after unchanged retest:** final browser failure/retry/cancellation scenario passed. The financial/client-permissions scenario initially stopped before its assertions with Chromium `ERR_NETWORK_IO_SUSPENDED` during navigation; the unchanged scenario passed in 9 seconds on rerun. The interruption is retained in [first-run results](../.cache/reviewer-final-regression.json) and [scenario history](functional-scenario-results.json); [retest results](../.cache/reviewer-permissions-retest.json) establish the latest pass. No assertions or timeouts were changed. Browser/host suspension remains a presentation interruption risk.
- **BLOCKED:** current live inference remains quota-limited. Historical recovery diagnostics still cannot prove truncation versus malformed/missing content. No schema incompatibility has been established; the 2000-token recovery cap and strict schema/citation checks remain unchanged. PostgreSQL, Redis/RQ, S3 and successful external integrations retain their prior limitations.

No known unresolved critical application defect was identified within this exercised scope. This is not exhaustive acceptance.

## Latest critical-control acceptance

Continued from 46 browser scenarios, 195 backend passes and 118 individually mapped controls. Existing records were preserved; browser writes used the disposable SQLite smoke environment. No live Gemini calls, production database access or external communications were performed in this continuation. No product features, architecture, request schemas or AI validation rules changed.

**Current evidence:** 49 distinct browser scenarios have latest passing results (46 preserved plus three new). The final targeted regression passed **6/6**: the three new scenarios plus financial decisions, evidence/report immutability, and ownership/membership/archive regressions. This is targeted verification, not a fresh full 49-scenario run. [Targeted browser results](../.cache/critical-controls-final.json), [scenario/action history](functional-scenario-results.json).

The full backend suite passed **199 tests, with the same 13 explained skips**: original 195 plus one authorization regression and three offline recovery diagnostics. [Full backend results](../.cache/critical-backend-full.xml), [29 focused backend passes](../.cache/critical-backend-focused.xml). TypeScript and lint passed; lint retains the existing unused `kindLabel` warning. Editor diagnostics found no errors in changed Python/test files. No OpenAPI fields changed. The referenced [Alembic environment](../apps/api/alembic/env.py) was inspected and left unchanged; no migration targeted the configured remote database.

Control declarations now record **146 PASS, 1 BLOCKED, 311 NOT TESTED**: 28 additional declarations were operated and their specific outcomes verified. No controls were promoted from page rendering or an unrelated workflow. Dynamic declarations have only the tested values/branches accepted; for example report classifications cover CONFLICT here, not every classification. These counts are not exhaustive rendered-control coverage or a 100% acceptance claim.

| Business/security priority | Action and observable result | Status |
| --- | --- | --- |
| P1: client association and project permissions | Reproduced a lead clearing an admin-owned client association through the API (HTTP 200). Fixed authorization for both setting and removing associations. Lead removal now returns 403 without changing client/revision; admin UI removal succeeds. A role downgrade blocks an already-open financial form with 403; reviewer task creation is denied. | FAIL before fix → PASS after fix (DG-05) |
| P1: financial lost updates | Two browser tabs edit the same saved plan. First saves 1400.50; stale second save returns 409 and cannot overwrite it with 900.00. Client, start/target dates, assignee, task status, duration, due date and acceptance criteria match saved API records. | PASS |
| P1: citations, approved scope and AI selection | Selected passage 26 on a second page, returned to the first page and retained the exact quote. Invented quote rejected with no draft created; genuine quote/version/type persisted. Baseline check/uncheck published exactly the retained approved revision, preserving the original baseline. Clearing two quality selections then selecting one produced a one-requirement quality run. | PASS (quality execution uses fixture provider) |
| P2: stakeholder exports and imported evidence | Report run/classification/review selections survived baseline switching. Snapshot filters and finding IDs matched the selected confirmed conflict, and excluded the pending proposal. Preview and CSV matched. Test CSV import preserved canonical result `pass` and environment; inspecting the persisted import left the frozen report unchanged. | PASS |
| External integrations and infrastructure | Successful GitHub sync, real PostgreSQL constraints/concurrency, Redis/RQ process recovery and private S3/MinIO still require safe dedicated services/credentials. Existing rejected-credential paths remain passed. | BLOCKED |
| Remaining declarations/branches | 311 declarations remain individually unverified, including unused field options, other pagination/refresh paths, display controls and conditional branches. They retain NOT TESTED even when their surrounding scenario passes. | NOT TESTED |

DG-05 is a server-side authorization defect: the previous condition guarded only a truthy new client ID, allowing `client_id: null` to bypass the administrator check. The shared planning service now authorizes any change in client association. Lead financial edits retaining the association remain allowed. [Failing reproduction](../.cache/critical-client-before.xml), [passing planning regression](../.cache/critical-planning-after.xml), [service](../apps/api/app/domains/planning/planning_service.py), [regression test](../apps/api/tests/test_planning.py). No known unresolved critical application defect was found in the exercised scope; untested/infrastructure/live-provider paths remain outside that conclusion.

Initial browser failures were test issues, retained in the scenario history: exact label locators did not match populated nested controls; the route announcer made an unscoped alert locator ambiguous; a login redirect raced the next navigation; and the test initially expected `passed` rather than the importer's documented canonical `pass`. Corrections use accessible roles, scoped alerts, completed navigation, and the verified normalization contract. Persisted-value, permission and snapshot assertions were retained.

### Recovery diagnosis without live retries

The historical sanitized artifact still records HTTP 200 and `AI recommendations unavailable (validation_failed)`, not the typed-plan warning. Three new offline HTTP transport cases exercise the real gateway and recovery worker: (1) `MAX_TOKENS`, (2) STOP with missing candidate content, (3) STOP with complete text containing an invalid typed plan. Cases 1 and 2 reproduce the historical gateway warning; case 3 produces `AI recommendations failed output validation`. All preserve explicit fallback provenance, reject execution before approval with 409, and create zero tasks. They also verify outgoing JSON MIME type, supplied object schema and the unchanged 2000-token limit. [Offline test cases](../apps/api/tests/test_recovery.py), [passing evidence](../.cache/critical-backend-focused.xml).

This confirms that the recorded historical failure occurred before typed recovery-plan validation. It does **not** distinguish partial completion from missing/malformed candidate content: the historical finish reason and raw response were not retained. Truncation remains plausible from the recorded token usage, not proven. No request-construction defect or provider schema incompatibility has been demonstrated. Live recovery remains **FAIL**, with reproduction **BLOCKED** by the last observed Gemini quota exhaustion. No live requests were repeated and strict validation was preserved.

## Previous continuation (46-scenario baseline)

The original 37 passing scenarios and four application fixes remain in place. The continuation targets individually unverified mutation, approval, financial, cancellation and integration controls. Existing project data was not used or modified. All new browser mutations use the disposable test database. No external communications were sent.

Individual declaration coverage now records **118 PASS, 1 BLOCKED and 339 NOT TESTED**, out of 458 source declarations. PASS applies only to the mapped scenario and runtime branch, not every input combination. The blocked declaration is successful GitHub synchronization; its credential-rejection path passed. Scope and recovery controls additionally carry separate live-provider FAIL / retest BLOCKED evidence. These totals do not claim 100% acceptance. Remaining NOT TESTED entries include unmapped inputs, navigation, conditional empty-state controls, pagination, refresh and display-only interactions; they are not silently promoted by a passing route sweep.

The full continuation Chromium run completed with **45 passed, 1 failed** in 7.2 minutes: [JSON results](../.cache/continuation-regression.json), [console evidence](../.cache/continuation-browser-console.log), [failure trace/context](../.cache/continuation-regression-failures/). The final walkthrough had been loaded before its pagination-search correction was applied. Its corrected [focused retest passed](../.cache/continuation-ux-retest.json). **All 46 distinct browser scenarios now have a latest passing result: the original 37 plus nine new scenarios.** This full-run result is not rewritten as a clean run.

The full backend suite again passed **195 tests**, with **13 skips**: the original twelve plus a new independent opt-in recovery probe. [Current backend evidence](../.cache/continuation-backend.xml). The new probe was also explicitly attempted separately and failed live-provider acceptance, as described below. TypeScript passed; lint has no errors (the existing project-risk warning remains). A final Chromium regression is recorded in the continuation evidence below; historical results remain separately identified.

New checks cover ownership transfer and restoration, membership removal, archive/restore, direct account creation without project access, client edits, financial revisions and unknown values, proposal clarification/dismissal, requirement rejection, delivery rejection/request for evidence, recovery rejection without execution, artifact revision/staleness and frozen report preservation, milestone edits, task dependency-cycle rejection, GitHub connection updates, failed-operation retries, and cancellation of running extraction/analysis without committed output.

Additional parser/simulation checks preserve malformed-PDF original bytes across failed parsing retries and verify that resolve-blocker, remove-deliverable and add-capacity simulations do not modify saved tasks. Running evaluation cancellation also persists without publishing classification-quality results.

Financial observations: eight hours at internal cost 40 and billing rate 100, with approved change fee 900, produced cost 320, billable exposure 800 and margin 580. Clearing hours and fee restored unknown values after reload. Rejected recovery plans created no task. Changed artifact evidence required a new explicit review; previously downloaded report bytes remained identical.

No new reproducible product defect has been established by these continuation checks. Test corrections address accessible labels/display formatting and an invalid fixture assumption: non-UTF-8 text is rejected at upload validation, so a malformed PDF is needed to reach a parser failure. The long journey also exposed nondeterministic fixture selection: equal embedding vectors allowed a test artifact to be the first retrieved record, while the test requires a scope citation. The fixture now selects an available retrieved scope record; it does not invent evidence or change production retrieval. The original citation assertion remains unchanged. Controlled provider failures are confined to the disposable smoke server; they are not live-provider evidence or production shortcuts.

An intermediate regression was stopped after two test-assumption failures: the citation fixture above and a seeded-project lookup that assumed the project was on page one. The larger suite legitimately pushed it beyond the first page. Test setup now uses the existing project search, retaining the original product assertions. Interrupted-run [failure evidence](../.cache/continuation-interrupted-regression/) is retained; it is not counted as a passing full run.

### Live AI diagnosis

| Path | Observed evidence | Classification and remaining uncertainty |
| --- | --- | --- |
| Scope, original attempt | Three HTTP 503 responses at decomposition | Provider availability/service response, not a locally detected schema validation failure. Exact upstream cause cannot be established from status codes alone. |
| Scope, continuation | Decomposition returned HTTP 200 with STOP; embeddings succeeded; classification returned HTTP 429 `quota_exhausted` | Current blocker is provider quota. The same decomposition path succeeded, arguing against a persistent malformed decomposition request. End-to-end scope acceptance remains failed/blocked. |
| Recovery, historical | HTTP 200, gateway `validation_failed`, deterministic fallback; 1709 thinking and 277 candidate tokens under a configured 2000-token cap | Gateway rejection preceded the application's structured-plan validation branch. Truncation is plausible, but historical finish reason was not recorded; schema incompatibility or another response defect cannot be conclusively excluded. This is not a successful AI plan. |
| Recovery, independent continuation | HTTP 429 `quota_exhausted`; fallback draft retained, execute-before-approval HTTP 409, zero tasks | Provider quota blocks reproducing the historical HTTP 200 validation failure. Approval gate passes; live generation does not. |

Sanitized evidence: [scope continuation](../artifacts/evaluation/live-scope-a17f9ebc714b44569df6b36bfed435f4.json), [independent recovery](../artifacts/evaluation/live-recovery-f767c8bbbf044eb19246a10531fb01e0.json), [scope and gateway JUnit](../.cache/acceptance-continuation-live-before.xml), [recovery JUnit](../.cache/acceptance-recovery-before.xml). Further live calls stopped after quota exhaustion. Request schemas, response validation and generation budgets were not weakened or changed. The gateway now records only a whitelisted finish-reason enum; its existing partial-completion rejection test verifies `MAX_TOKENS` remains rejected. All 21 gateway tests passed.

Request-construction review confirms the Gemini adapter sends `responseMimeType: application/json`, the supplied `responseJsonSchema`, temperature 0 and the caller's output limit. Recovery still validates the returned plan with its typed schema and retains the approval gate. The historical warning came from the gateway-exception branch, rather than the later typed-plan validation branch. Available evidence establishes an upstream response-envelope/completion validation failure, but does not distinguish a partial completion from missing/malformed candidate content. No reproducible request-construction or recovery application-logic defect was demonstrated.

The token-limit hypothesis follows [Gemini thinking documentation](https://ai.google.dev/gemini-api/docs/generate-content/thinking?hl=en), which explains that output limits include thinking tokens. It is a hypothesis about the historical response, not an observed root cause. A quota-restored recovery run with the new finish-reason diagnostic is still required.

### Original twelve backend skips

| Tests | Specific dependency preventing execution |
| --- | --- |
| Infrastructure: private originals/Redis outage; killed parsing worker; missing-object retry; killed import worker; killed report worker (5) | Explicit `RUN_INFRASTRUCTURE_ACCEPTANCE=1`; dedicated Linux PostgreSQL/pgvector, Redis at `redis://redis:6379/0`, MinIO at `http://minio:9000`, and process-group SIGKILL support. Host is Windows, Docker/Podman unavailable, and no dedicated `TEST_DATABASE_URL` is configured. These tests deliberately disrupt services and cannot target shared infrastructure. |
| Live upload/parse/extract (1) | `RUN_LIVE_AI=1`, provider credential/model and available quota. Historical explicit run passed; not repeated after current quota exhaustion. |
| Live product inference (1) | `RUN_LIVE_AI=1`, provider credential/model and available quota. Historical recovery validation failure remains unresolved; current quota blocks completion. |
| Live scope inference (1) | `RUN_LIVE_SCOPE_AI=1`, completion and embedding provider availability/quota. Explicit continuation reached classification then failed HTTP 429. |
| Filesystem symlink escape (1) | Windows account cannot create the symlink required by this fixture. The attempted platform setup skipped; symlink escape protection was not demonstrated here. |
| Real pgvector ranking/scope (1) | `RUN_PGVECTOR=1` and dedicated PostgreSQL with vector support. This test uses application `database_url` directly, so it must first be overridden to a disposable database; enabling it against the configured remote application URL is unsafe. |
| Concurrent PostgreSQL project creation, both variants (2) | Dedicated `TEST_DATABASE_URL` and PostgreSQL/pgvector test-extension schema. No disposable URL supplied. SQLite passes do not prove PostgreSQL race/constraint behavior. |

The thirteenth default skip is the new `RUN_LIVE_RECOVERY_AI=1` probe, explicitly attempted separately with the quota result above. [Environment evidence](../.cache/continuation-safe-environment.json) records dependency presence without credentials/hosts. The configured remote database was not contacted. [Alembic environment](../apps/api/alembic/env.py) selects the unpooled URL when supplied and supports an injected connection for isolated tests; no migration was run against the configured remote URL.

Real Redis/RQ process recovery, private S3/MinIO, PostgreSQL constraints/concurrency and successful GitHub synchronization remain **BLOCKED**. Browser job execution is in-process. GitHub rejection/update checks used synthetic fingerprints and made no external request; no safe test repository and credential were supplied for successful synchronization.

## Historical acceptance results — 2026-10-28

This report separates observed browser behavior, automated backend checks, fixture-backed AI, live-provider probes, and untested controls. Existing application records were preserved. Browser scenarios use a disposable SQLite database, memory storage, fixture providers, and in-process operation dispatch; they do not establish production PostgreSQL, Redis/RQ, or S3 acceptance.

## Verification

| Check | Result |
| --- | --- |
| Full backend suite | 195 passed, 12 skipped; [JUnit evidence](../.cache/functional-pytest.xml) |
| Four focused browser regressions | 4 passed: failure boundaries, split/merge, arbitrary-project journey, evaluation revisions/comparison |
| Complete Chromium suite | 32 passed, 3 failed; all three passed on corrected focused retest. [Full run](../.cache/functional-browser-final.json), [retest](../.cache/functional-browser-retest.json). This is not a clean single-run result. |
| Additional control scenarios | Source-version/risk-state scenario passed; CSV partial import/bulk review passed after correcting its coverage-filter selector. 37 distinct browser scenarios have a latest passing result across runs. |
| Production build / lint / TypeScript | Passed; lint has one existing unused `kindLabel` warning in project risks |
| Editor diagnostics | No errors reported |
| Live extraction and embeddings | 1 passed; [JUnit evidence](../.cache/functional-live.xml) |
| Live product and scope probes | 2 failed acceptance probes; details below |

The 12 backend skips comprise five disposable infrastructure cases, three opt-in live-provider cases (subsequently attempted separately), one Windows symlink case, one PostgreSQL retrieval case, and two PostgreSQL concurrency cases. Docker is unavailable and no disposable PostgreSQL test URL was configured. The configured remote application database was not used for testing.

## Defects corrected and regression evidence

| Defect | Correction | Observed retest |
| --- | --- | --- |
| DG-01 / P1: Removing a chosen split child removed the last child instead | Stable child identities; remove the selected identity | PASS: three children entered, first removed, remaining values retained; split and merge saved and reloaded; baseline content unchanged |
| DG-02 / P1: Selecting comparison snapshot A overwrote the evaluation-run selection | Separate comparison snapshot and evaluation-run state | PASS: annotate run, freeze two snapshots, compare, confirm selected run unchanged, freeze a third snapshot |
| DG-03 / P2: Frozen project datasets had no UI path to add a case and create their supported next revision | Permit adding a case after freezing, explaining revision creation | PASS: revision 2 persisted with two cases; revision 1 remained frozen with one case |
| DG-04 / P3: Six project screens rendered duplicate workflow navigation | Use the project layout's shared navigation | PASS: final route sweep asserts one workflow navigation per project subroute |

Test repairs include opening collapsed project navigation before selecting links, selecting controls by accessible role, isolating the scope test's project data, matching the current evaluation fixture contract, and correcting live-provider observation wrappers. These repairs are distinguished from product defects. The split baseline assertion compares immutable identity/content instead of SQLite's timezone serialization. The contradictory-delivery journey expects the authoritative failed-test explanation, which correctly overrides a generic model explanation.

## Cross-feature journey

A new project, Orchard currency delivery journey, was created through the UI. It enabled AI consent, uploaded a source, read parsed content, extracted and reviewed a requirement, dismissed a quality proposal, approved and published a baseline, analyzed a change, confirmed a proposal, and generated impact and commercial explanations. It then recorded a failed acceptance test, discovered and accepted an evidence link, confirmed the contradictory delivery finding, refreshed risks twice without duplication, drafted and approved recovery, executed one task after reload, and simulated that task.

The same project asked a grounded assistant question, followed a citation, inspected execution provenance, authored and froze a human-labeled evaluation dataset, completed an evaluation run, generated and downloaded a Markdown report, signed out, signed in, and verified persisted report/recovery/evaluation state. This passed with explicit fixture adapters. It does not establish live model quality.

The failure-boundary scenario also passed: unsupported upload rejected without adding a document; saved token cleared from the form; missing token disables synchronization; a mismatched token is rejected before a GitHub network request; another user receives 404 for eleven project resources and cannot configure its GitHub connection.

## AI feature coverage — current evidence classification

The recorded browser scenarios contain the following feature-specific assertions. No live provider calls were made in the latest critical-control continuation. Successful historical probes establish bounded evidence only, not full model quality or feature signoff. Fixture-backed acceptance must not be presented as live inference.

| Feature | Fixture-backed/browser acceptance exercised | Recorded live-provider evidence |
| --- | --- | --- |
| 1. Document understanding | Upload, source bytes, parsing, extraction, source-grounded drafts and reload | Extraction and embeddings passed |
| 2. Requirement quality | Provider finding, review, provenance and unchanged requirement | Not tested live |
| 3. Client change decomposition | Atomic requests, no-action input and partial failures | Successful product probe and later scope decomposition HTTP 200/STOP; earlier scope probe exhausted HTTP 503 retries |
| 4. Scope classification | Grounded proposal, reviewer decision and reload | Successful product probe; latest scope continuation failed HTTP 429 quota exhaustion; held-out accuracy not established |
| 5. Impact/dependencies | Saved assessment and provider explanation | Not tested live |
| 6. Semantic evidence discovery | Cited proposal, persistence and human link review | Not tested live |
| 7. Promise-to-delivery | Provider interpretation, decisions, authoritative failed-test contradiction | AI-assisted product probe completed |
| 8. Silent risk intelligence | Deterministic signal, provider explanation, review and reload | Not tested live |
| 9. Scope creep/profit leak | Commercial assessment and explanation without inventing unknown rates | Not tested live |
| 10. Delivery scenarios | Saved simulation and provider explanation | Not tested live |
| 11. Recovery copilot | Provider proposal, approval gate, reload/single execution; offline malformed/partial responses stay fallback and cannot bypass approval | FAIL: historical gateway response validation failure; latest live probe hit quota. Successful AI generation remains BLOCKED |
| 12. Project RAG assistant | Retrieved citations, persisted answer, consent failure state | Product probe succeeded |
| 13. Evaluation lab | Fixture comparison, project dataset, reviewer annotation, frozen snapshots, comparison and new revision | No live held-out evaluation established |
| 14. Execution inspector | Persisted provenance and operation status | Live probes emitted sanitized execution artifacts; this is diagnostic evidence, not live UI acceptance |
| 15. Executive reporting | Fixture provider narrative; deterministic filtered snapshots, previews, downloads and immutability | Not tested live |

Live artifacts: [product probe](../artifacts/evaluation/live-product-4b4a073368614c0f94aba01af84e9e6e.json), [scope probe](../artifacts/evaluation/live-scope-f05666db735e47b08d3e476b432ee5e4.json), and [failed-probe JUnit](../.cache/functional-live-workflows.xml). The scope probe received three HTTP 503 responses. Recovery used the safe deterministic fallback with `validation_failed`; this is a failed live-AI acceptance criterion, even though fallback behavior worked.

## Inventory and remaining acceptance

Six browser scenarios were added: failure boundaries/project isolation, split/merge preservation, the arbitrary-project cross-feature journey, responsive route coverage, source versions plus risk review states, and CSV partial import plus bulk evidence review. Existing evaluation acceptance was extended to cover annotations, frozen snapshot comparison and revision creation. Existing scenarios were repaired without removing their business assertions.

[Source control inventory](functional-control-inventory.json) lists 458 JSX declaration sites across 27 page files, including conditional and repeated controls. Continuation evidence now maps selected individual declarations to passing scenarios, intended purpose and observed persisted outcomes. Unmapped declarations remain NOT TESTED; one declaration can render many runtime instances, so these counts are not exhaustive runtime coverage. [Runtime inventory](../.cache/functional-surface/route-controls.json) records rendered controls from 24 authenticated route instances at desktop, tablet and mobile widths. [Scenario and interaction evidence](functional-scenario-results.json) preserves exercised Playwright actions, failed attempts and subsequent retests; scenario assertions establish outcomes, not the click itself. Filled values are omitted.

The route sweep checks headings, absent main-content errors, overflow at 1440/768/390px, mobile screenshots, browser exceptions, duplicate workflow navigation and expired-session redirection. It is a rendering check, not a full accessibility audit or proof that every control works. The mobile Evaluation Lab screenshot was also visually inspected after removing duplicate navigation.

Source-version acceptance additionally exercised opening/closing version upload, reading/exact-text modes, adding a second version, selecting the original after reload, and comparing original download bytes. Risk review exercised acknowledge, reopen, resolve, reopen and dismiss, verifying saved state after each reload.

CSV acceptance downloaded a template, mapped a custom header, previewed a valid and invalid row, verified preview writes no artifacts, rejected commit without partial consent, imported only the valid row after consent, accepted the proposed link in bulk, filtered accepted coverage, rejected it in bulk, filtered missing coverage, and verified the rejected link and single imported artifact after reload.

Control totals: 458 discovered declaration sites; current status totals are in the inventory's `acceptanceSummary`. PASS is restricted to the named scenario and tested runtime branch. This is not a deduplicated count of every rendered instance. Successful external synchronization is BLOCKED despite its passing failure-path check. No 100% success rate is reported.

Exhaustive control-by-control acceptance remains incomplete. Unmapped declaration sites, every possible validation combination, all keyboard/focus/contrast behaviors, Firefox/WebKit, real GitHub synchronization, production storage/queue recovery, PostgreSQL constraints/concurrency and all fifteen features using a live provider are not signed off. No production-readiness or all-controls-pass claim is made.

SQLite migration warnings about unnamed CHECK constraints and the HTTPX/Starlette deprecation remain visible in test output; PostgreSQL migration behavior still needs the disposable infrastructure suite.
