# Complete application test matrix

Started 2026-11-14 (Asia/Karachi). Execution complete for the defined disposable environment. Scope comes from the supplied interactive QA assignment. Existing reports are historical evidence, not current passes.

All project routes below start `/projects/{id}` and API endpoints start `/api/v1`. Prerequisite: disposable smoke API, synthetic accounts, temporary SQLite database, in-memory originals, synthetic AI/integration adapters. These tests do not validate PostgreSQL, Redis/RQ, S3, or live providers.

| Workflow | Role | UI entry / API | Prerequisite and expected persisted result / next action | Existing coverage | Final workflow assessment / additional boundary |
|---|---|---|---|---|---|
| Authentication | All | `/login`; `/auth/login`, `/auth/logout` | Valid account; session accepted/revoked, refresh retains authorized access | login, foundation | PARTIAL: login/logout/revocation PASS; actual timed expiry NOT TESTED |
| Accounts | Admin | `/admin/users`; `/admin/users` | Synthetic signup; enable/reset/disable changes access | login, ai-workflows | PASS: executed local scenario assertions |
| Projects and roles | Admin, lead, member, reviewer | `/projects`, project overview; `/projects`, `/members` | Create project, assign role, persist lifecycle; enter sources | foundation, project-guidance, ai-workflows | PASS: executed local scenario assertions |
| Cross-project access | Member/reviewer | Project routes and scoped APIs | Unauthorized IDs rejected without data | ai-workflows, backend scope tests | PASS: executed local scenario assertions |
| Jira | Admin/contributor | `/integrations`; scoped integration endpoints | Assigned fixture project; synchronize revisioned artifacts; inspect evidence | integrations | PARTIAL: fixture journey PASS; live sandbox BLOCKED |
| Drive | Admin/contributor | `/integrations`; scoped integration endpoints | Selected fixture files; import immutable originals; inspect documents | integrations | PARTIAL: fixture journey PASS; live sandbox BLOCKED |
| Document ingestion | Lead/member | `/documents`; `/documents`, `/documents/manual` | Upload PDF/DOCX/TXT/manual; ready spans or actionable failure; inspect source | scope, ai-workflows | PASS: PDF/DOCX/TXT/manual, malformed and oversized checks |
| Requirements | Lead/member | `/requirements`; `/requirements` | Ready source; draft, citations, review revisions; publish selected approvals | scope, ux-journey, ai-workflows | PASS: DG-QA-001 resolved; citation pagination, draft/review, approval, and baseline assertions pass |
| Baselines | Lead | `/requirements#baselines`; `/baselines` | Approved revisions; immutable snapshot; analyze request | scope, ai-workflows | PASS: executed local scenario assertions |
| Change analysis | Lead/member | `/analysis`; scoped analysis routes | Published baseline; saved proposals and human decisions | scope, ai-workflows | PASS: executed local scenario assertions |
| Evidence/imports | Lead/member | `/evidence`; scoped artifacts/import/link routes | Baseline plus artifacts; accepted/rejected revision-aware links | scope, ai-workflows | PASS: executed local scenario assertions |
| Delivery Intelligence | Lead/member/reviewer | `/delivery-intelligence` | Baseline/evidence; persisted findings and review | delivery-intelligence, ai-workflows | PASS: executed local scenario assertions |
| Risks/impact/scenarios | Lead/member | `/risks`, `/scenarios`, `/analysis` | Evidence and assumptions; saved deterministic results and review | recovery, scope, ai-workflows | PASS: executed local scenario assertions |
| Recovery | Lead | `/recovery` | Risks; draft generation then explicit approval/execution; internal tasks | recovery, ai-workflows | PASS: executed local scenario assertions |
| Project assistant | Member | `/assistant` | Consent and scoped evidence; cited answer/history | ai-workflows | PARTIAL: synthetic PASS; live inference BLOCKED |
| Portfolio assistant | Allowlisted admin | `/management-assistant`, `/dashboard` | Eligible projects; persisted conversations/citations | ai-workflows | PASS: synthetic assertions only |
| Reports | Lead/member | `/evidence#reports`, `/reports` | Baseline; frozen snapshot, preview, Markdown/CSV download | ux-journey, ai-workflows | PASS: executed local scenario assertions |
| Inspector/evaluation | Lead/reviewer | `/ai-inspector`, `/evaluation-lab` | Operations/datasets; provenance, freeze, blind/semantic review | ai-workflows | PASS: executed local scenario assertions |
| Operations | Lead | Workflow progress / `/operations` | Queued work; failure/cancel/retry guards and no late writes | ai-workflows, lifecycle backend tests | PARTIAL: synthetic PASS; real worker death BLOCKED |
| Layout/navigation | All | All existing workspace destinations | Desktop/tablet/mobile; labels, keyboard, visible feedback | functional-surface, information-design, foundation | PASS: rendering/navigation assertions only; not full accessibility certification |
| Performance | Admin | Login/dashboard/project/lists/reports | Observe local durations, request failures and counts | Existing profiler | PARTIAL: local measurements collected; production load NOT TESTED |

Workflow rows summarize coverage and are not added to scenario totals. The ledger below is the counting unit. PASS means the named assertions executed, not every possible behavior of the feature.

## Executed scenario ledger

Each scenario links to its executable expected-result assertions. Actual result is those assertions satisfied, except the explicitly recorded failure. Routes and role prerequisites are mapped in the workflow matrix above; API fixture setup and mocked read models are distinguished in the browser report.

| ID | Scenario / expected behavior | Actual result | Status | Evidence |
|---|---|---|---|---|
| E01 | agency dashboard, clients, delivery plan and task edits persist | Named assertions satisfied | PASS | [agency.spec.ts:3](../../apps/web/tests/agency.spec.ts#L3); 21989 ms |
| E02 | lifecycle controls archive and restore clients tasks and milestones and complete projects | Named assertions satisfied | PASS | [ai-workflows.spec.ts:15](../../apps/web/tests/ai-workflows.spec.ts#L15); 7909 ms |
| E03 | critical controls: report filters and test imports preserve selected evidence | Named assertions satisfied | PASS | [ai-workflows.spec.ts:85](../../apps/web/tests/ai-workflows.spec.ts#L85); 9472 ms |
| E04 | portfolio assistant is explicitly granted and distinguishes deterministic counts from AI consent | Named assertions satisfied | PASS | [ai-workflows.spec.ts:135](../../apps/web/tests/ai-workflows.spec.ts#L135); 6936 ms |
| E05 | super admin completes a multi-project management conversation and reopens its evidence | Named assertions satisfied | PASS | [ai-workflows.spec.ts:183](../../apps/web/tests/ai-workflows.spec.ts#L183); 12490 ms |
| E06 | latest portfolio investigation appears below the composer with sanitized provider failure | Named assertions satisfied | PASS | [ai-workflows.spec.ts:272](../../apps/web/tests/ai-workflows.spec.ts#L272); 1772 ms |
| E07 | new portfolio answer scrolls into view while remaining after the question panel | Named assertions satisfied | PASS | [ai-workflows.spec.ts:368](../../apps/web/tests/ai-workflows.spec.ts#L368); 2247 ms |
| E08 | portfolio fallback clearly distinguishes recorded metrics from AI interpretation | Named assertions satisfied | PASS | [ai-workflows.spec.ts:516](../../apps/web/tests/ai-workflows.spec.ts#L516); 1797 ms |
| E09 | critical controls: client assignment financial concurrency and contributor permissions | Named assertions satisfied | PASS | [ai-workflows.spec.ts:620](../../apps/web/tests/ai-workflows.spec.ts#L620); 8398 ms |
| E10 | critical controls: exact citations pagination and baseline selection preserve approved scope | Page 2 passage ID/quote saved; existing published baseline unchanged | PASS | [ai-workflows.spec.ts:701](../../apps/web/tests/ai-workflows.spec.ts#L701); full suite 7.5s |
| E11 | continuation: running evaluation cancels without publishing comparison results | Named assertions satisfied | PASS | [ai-workflows.spec.ts:755](../../apps/web/tests/ai-workflows.spec.ts#L755); 5507 ms |
| E12 | continuation: parsing retry preserves invalid originals and simulations never modify tasks | Named assertions satisfied | PASS | [ai-workflows.spec.ts:782](../../apps/web/tests/ai-workflows.spec.ts#L782); 11304 ms |
| E13 | continuation: provider failures retry and running AI operations cancel without saved outputs | Named assertions satisfied | PASS | [ai-workflows.spec.ts:815](../../apps/web/tests/ai-workflows.spec.ts#L815); 20791 ms |
| E14 | continuation: evidence revisions invalidate acceptance and frozen reports stay unchanged | Named assertions satisfied | PASS | [ai-workflows.spec.ts:871](../../apps/web/tests/ai-workflows.spec.ts#L871); 9953 ms |
| E15 | continuation: milestone edits task dependency cycles and GitHub updates enforce boundaries | Named assertions satisfied | PASS | [ai-workflows.spec.ts:920](../../apps/web/tests/ai-workflows.spec.ts#L920); 7870 ms |
| E16 | continuation: direct account creation and client edits persist without granting project access | Named assertions satisfied | PASS | [ai-workflows.spec.ts:973](../../apps/web/tests/ai-workflows.spec.ts#L973); 5230 ms |
| E17 | continuation: owner transfer membership removal and archive preserve project records | Named assertions satisfied | PASS | [ai-workflows.spec.ts:999](../../apps/web/tests/ai-workflows.spec.ts#L999); 6552 ms |
| E18 | continuation: manual decisions financial revisions and unknown values persist | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1041](../../apps/web/tests/ai-workflows.spec.ts#L1041); 8174 ms |
| E19 | continuation: negative requirement delivery and recovery decisions never execute work | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1091](../../apps/web/tests/ai-workflows.spec.ts#L1091); 18299 ms |
| E20 | CSV partial import validates rows and bulk evidence decisions persist | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1127](../../apps/web/tests/ai-workflows.spec.ts#L1127); 10304 ms |
| E21 | source versions preserve originals and risk decisions persist through every review state | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1168](../../apps/web/tests/ai-workflows.spec.ts#L1168); 13261 ms |
| E22 | invalid upload and GitHub credentials fail safely and project access remains isolated | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1205](../../apps/web/tests/ai-workflows.spec.ts#L1205); 4915 ms |
| E23 | split removes the chosen child and merge preserves the original baseline | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1241](../../apps/web/tests/ai-workflows.spec.ts#L1241); 4301 ms |
| E24 | one arbitrary project completes the source-to-recovery-to-evaluation-to-report journey | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1272](../../apps/web/tests/ai-workflows.spec.ts#L1272); 45705 ms |
| E25 | promise-to-delivery analysis uses the provider, persists review, and reloads | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1472](../../apps/web/tests/ai-workflows.spec.ts#L1472); 2954 ms |
| E26 | semantic evidence discovery persists a cited proposal for human review | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1511](../../apps/web/tests/ai-workflows.spec.ts#L1511); 5929 ms |
| E27 | project assistant answers from retrieved records and inspector reloads provenance | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1562](../../apps/web/tests/ai-workflows.spec.ts#L1562); 5245 ms |
| E28 | assistant explains consent-disabled state and links project leads to AI settings | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1612](../../apps/web/tests/ai-workflows.spec.ts#L1612); 5438 ms |
| E29 | silent risk interpretation reloads without changing its reviewed signal | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1639](../../apps/web/tests/ai-workflows.spec.ts#L1639); 4897 ms |
| E30 | scenario explanation is provider-backed without changing the saved simulation | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1668](../../apps/web/tests/ai-workflows.spec.ts#L1668); 5887 ms |
| E31 | recovery copilot waits for provider output, human approval, and reload before execution | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1703](../../apps/web/tests/ai-workflows.spec.ts#L1703); 6781 ms |
| E32 | evaluation lab persists a provider-backed synthetic comparison without claiming quality | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1728](../../apps/web/tests/ai-workflows.spec.ts#L1728); 6989 ms |
| E33 | synthetic AI engineering demo preserves blind reviewer disagreement | Named assertions satisfied | PASS | [ai-workflows.spec.ts:1760](../../apps/web/tests/ai-workflows.spec.ts#L1760); 15706 ms |
| E34 | Delivery Intelligence exposes the approved-baseline workflow | Named assertions satisfied | PASS | [delivery-intelligence.spec.ts:10](../../apps/web/tests/delivery-intelligence.spec.ts#L10); 2130 ms |
| E35 | Project risks exposes deterministic review controls | Named assertions satisfied | PASS | [delivery-intelligence.spec.ts:24](../../apps/web/tests/delivery-intelligence.spec.ts#L24); 2098 ms |
| E36 | project creation retries a lost response without duplicating the project | Named assertions satisfied | PASS | [foundation.spec.ts:3](../../apps/web/tests/foundation.spec.ts#L3); 2181 ms |
| E37 | authenticated project setup, settings, membership and logout | Named assertions satisfied | PASS | [foundation.spec.ts:41](../../apps/web/tests/foundation.spec.ts#L41); 5361 ms |
| E38 | read-only reviewer sees real data but no management controls | Named assertions satisfied | PASS | [foundation.spec.ts:81](../../apps/web/tests/foundation.spec.ts#L81); 3115 ms |
| E39 | mobile workspace navigation is compact, keyboard operable, and preserves routes | Named assertions satisfied | PASS | [foundation.spec.ts:110](../../apps/web/tests/foundation.spec.ts#L110); 1482 ms |
| E40 | every workspace route renders for an arbitrary project at desktop tablet and mobile sizes | Named assertions satisfied | PASS | [functional-surface.spec.ts:5](../../apps/web/tests/functional-surface.spec.ts#L5); 29033 ms |
| E41 | first-time guidance and project sections stay readable on mobile | Named assertions satisfied | PASS | [information-design.spec.ts:5](../../apps/web/tests/information-design.spec.ts#L5); 15714 ms |
| E42 | authorized Jira and Drive fixture connections import project-scoped source snapshots | Named assertions satisfied | PASS | [integrations.spec.ts:3](../../apps/web/tests/integrations.spec.ts#L3); 36362 ms |
| E43 | password rejection stays on the form without a provider selector | Named assertions satisfied | PASS | [login.spec.ts:3](../../apps/web/tests/login.spec.ts#L3); 775 ms |
| E44 | signup approval, password reset, and disabling are controlled by super admin | Named assertions satisfied | PASS | [login.spec.ts:19](../../apps/web/tests/login.spec.ts#L19); 4171 ms |
| E45 | project guidance respects lead access and published scope | Named assertions satisfied | PASS | [project-guidance.spec.ts:4](../../apps/web/tests/project-guidance.spec.ts#L4); 4499 ms |
| E46 | project guidance respects member access and published scope | Named assertions satisfied | PASS | [project-guidance.spec.ts:4](../../apps/web/tests/project-guidance.spec.ts#L4); 4739 ms |
| E47 | project guidance respects reviewer access and published scope | Named assertions satisfied | PASS | [project-guidance.spec.ts:4](../../apps/web/tests/project-guidance.spec.ts#L4); 4389 ms |
| E48 | portfolio review labels stay within a narrow viewport | Named assertions satisfied | PASS | [project-search.spec.ts:3](../../apps/web/tests/project-search.spec.ts#L3); 1467 ms |
| E49 | projects search hides stale results and recovers from a failed query | Named assertions satisfied | PASS | [project-search.spec.ts:26](../../apps/web/tests/project-search.spec.ts#L26); 1470 ms |
| E50 | reports search hides stale results and recovers from a failed query | Named assertions satisfied | PASS | [project-search.spec.ts:26](../../apps/web/tests/project-search.spec.ts#L26); 1438 ms |
| E51 | assistant search hides stale results and recovers from a failed query | Named assertions satisfied | PASS | [project-search.spec.ts:26](../../apps/web/tests/project-search.spec.ts#L26); 1839 ms |
| E52 | project creation failures keep the draft and offer the correct retry action | Named assertions satisfied | PASS | [project-search.spec.ts:58](../../apps/web/tests/project-search.spec.ts#L58); 1140 ms |
| E53 | risk review and approved recovery execution survive reload | Named assertions satisfied | PASS | [recovery.spec.ts:3](../../apps/web/tests/recovery.spec.ts#L3); 3590 ms |
| E54 | requirement quality review and AI executive report persist, reload, and retain provenance | Named assertions satisfied | PASS | [requirement-quality.spec.ts:10](../../apps/web/tests/requirement-quality.spec.ts#L10); 17822 ms |
| E55 | source upload parses and original download preserves its bytes | Named assertions satisfied | PASS | [scope.spec.ts:45](../../apps/web/tests/scope.spec.ts#L45); 3099 ms |
| E56 | source reader refreshes when parsing completes between its requests | Named assertions satisfied | PASS | [scope.spec.ts:88](../../apps/web/tests/scope.spec.ts#L88); 4596 ms |
| E57 | scope, impact, and commercial assessments persist through provider explanations and reload | Named assertions satisfied | PASS | [scope.spec.ts:113](../../apps/web/tests/scope.spec.ts#L113); 19349 ms |
| E58 | reviewer can inspect requirements but cannot create or publish | Named assertions satisfied | PASS | [scope.spec.ts:261](../../apps/web/tests/scope.spec.ts#L261); 1321 ms |
| E59 | background extraction creates cited drafts for human review | Named assertions satisfied | PASS | [scope.spec.ts:270](../../apps/web/tests/scope.spec.ts#L270); 5396 ms |
| E60 | failed extraction retry preserves its idempotency key after a lost response | Named assertions satisfied | PASS | [scope.spec.ts:286](../../apps/web/tests/scope.spec.ts#L286); 10236 ms |
| E61 | queued change analysis saves grounded findings for review | Named assertions satisfied | PASS | [scope.spec.ts:335](../../apps/web/tests/scope.spec.ts#L335); 6083 ms |
| E62 | non-actionable change note completes successfully without findings | Named assertions satisfied | PASS | [scope.spec.ts:384](../../apps/web/tests/scope.spec.ts#L384); 1805 ms |
| E63 | multi-action analysis displays successful and failed request segments | Named assertions satisfied | PASS | [scope.spec.ts:396](../../apps/web/tests/scope.spec.ts#L396); 5374 ms |
| E64 | failed analysis retry preserves its idempotency key after a lost response | Named assertions satisfied | PASS | [scope.spec.ts:414](../../apps/web/tests/scope.spec.ts#L414); 6845 ms |
| E65 | project progress guides a new manager and exposes every workflow destination | Named assertions satisfied | PASS | [scope.spec.ts:490](../../apps/web/tests/scope.spec.ts#L490); 2258 ms |
| E66 | a project manager completes the ShopFlow review from source to report | Named assertions satisfied | PASS | [ux-journey.spec.ts:5](../../apps/web/tests/ux-journey.spec.ts#L5); 12225 ms |
| E67 | PDF upload preserves original bytes and readable source after refresh | Named assertions satisfied | PASS | [document-formats.spec.ts:6](../../apps/web/tests/document-formats.spec.ts#L6); 2896 ms |
| E68 | DOCX upload preserves original bytes and readable source after refresh | Named assertions satisfied | PASS | [document-formats.spec.ts:6](../../apps/web/tests/document-formats.spec.ts#L6); 4049 ms |
| E69 | oversized upload is rejected without creating a source | Named assertions satisfied | PASS | [document-formats.spec.ts:32](../../apps/web/tests/document-formats.spec.ts#L32); 8028 ms |
| E70 | critical controls: delayed passage responses stay scoped to the current source and page | Loading disables selection; source switch and rapid paging do not expose stale passages | PASS | [ai-workflows.spec.ts:762](../../apps/web/tests/ai-workflows.spec.ts#L762); full suite 4.6s |
| E71 | reset password form submits a fragment token without retaining it in browser history | Fragment token renders the reset form, clears the URL fragment, and submits the exact token once | PASS | [login.spec.ts:75](../../apps/web/tests/login.spec.ts#L75); final suite 735 ms |
| E71 | Exploratory monthly source → approval → baseline → daily change → report → logout | Complete; report HTTP 200 and persisted decision after refresh | PASS | [Browser report](INTERACTIVE_BROWSER_REPORT.md), [telemetry](../../.cache/interactive-qa-2026-11-14/exploratory.json) |

## Unexecuted acceptance scenarios

[B01–B10 and N01–N03](INTERACTIVE_OPERATIONAL_LIMITATIONS.md) are part of this ledger: 10 BLOCKED and 3 NOT TESTED. Total 84: 71 PASS, 0 FAIL, 10 BLOCKED, 0 PARTIAL, 3 NOT TESTED. Grouped workflow rows above can be PARTIAL because they span multiple ledger cases. Backend test counts are reported separately and are not added to these 84.
