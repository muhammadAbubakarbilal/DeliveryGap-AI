# DeliveryGap AI workflow refinement

Verification date: 12 November 2026. Scope: refine the existing product and verify its source-administration policy. This report distinguishes changes made in this task from functionality already present in the working tree.

## A. Current product experience

The application already had a coherent source → requirements → baseline → change/evidence review → report workflow. Project identity, team information, readiness aggregates, grouped navigation, optional advanced tools, failure displays, immutable baselines, citations, and saved report history were present. They were retained rather than replaced.

The reported Super Admin mismatch was already corrected in the working tree: OAuth start/callback, browsing, Jira assignment, Drive selection/removal, disconnection, and automatic-sync configuration enforce administrator access. Individual Drive deselection already retained originals and provenance. These required verification, not another authorization implementation.

The actual product is a single workspace with project memberships. Workspace administrators already have workspace-wide project access. Portfolio-assistant access additionally requires its existing allowlist. This task does not broaden either boundary.

### Screen and journey review

| Step | Screen / purpose | Actor, prerequisite and primary action | Result / next step and assessment |
|---|---|---|---|
| 1 | Login | Workspace account; sign in | Clear labels, error states and account-administration explanation; preserve. |
| 2 | Workspace dashboard / project list | Authorized project scope; open or create a project | Search, lifecycle grouping, empty guidance and retryable creation already exist; preserve. |
| 3 | Project overview | Current project, roles and saved read models | Identity, readiness, attention and one recommendation; corrected role and baseline guidance. |
| 4 | Project navigation | Accessible project routes | Primary workflow plus expandable advanced tools; fixed Reports footer self-navigation. |
| 5 | Jira / Drive integrations | Super Admin connects and assigns; contributors synchronize assigned sources | Existing server policy retained; clarify connected versus assigned, synchronized and processed. |
| 6 | Document ingestion / reader | Contributor, valid source; upload or paste, then inspect | Processing state, immutable originals, version selection and exact citations already present. |
| 7 | Requirement extraction | Ready permitted source and AI consent; queue extraction | Persisted draft results for human review; no automatic approval. |
| 8 | Requirement review | Member drafts; lead/admin approves | Source-backed revision review remains intact. Historical drafts no longer appear as current attention. |
| 9 | Baseline publication | Lead/admin; selected approved revisions | Publish immutable scope, then follow the explicit change-analysis link. Other drafts need not block publication. |
| 10 | Change requests / scope analysis | Published baseline; submit a request or manual proposal | Findings show request and scope evidence; lead decisions remain separate from baseline changes. |
| 11 | Delivery evidence / traceability | Published baseline and artifacts; propose/review links | Proposed versus accepted links and stale evidence remain distinct; missing evidence is not missing implementation. |
| 12 | Delivery Intelligence | Baseline, eligible evidence, consent; analyze | Assessment and evidence citations remain proposals for review; preserve. |
| 13 | Risks | Recorded evidence/assessment signals; refresh and review | Signals, explanations and recorded decisions remain visible; preserve. |
| 14 | Impact / scenarios | Saved findings or task estimates/dependencies | Manager impact review and deterministic scenarios stay distinct from predictions; preserve. |
| 15 | Recovery Copilot | Risk and saved draft; lead approves before execution | Existing approval boundary retained; ready drafts now surface on the overview. |
| 16 | Project Assistant | Authorized project, baseline and consent; ask | Cited read-only investigation with history; preserved approved requirements remain usable after external source removal. |
| 17 | Management dashboard | Existing authorized portfolio scope | Portfolio summaries, workload and investigations remain connected to recorded project data. |
| 18 | Management Assistant | Existing explicit portfolio grant; choose scope and ask | Private conversation and citations remain within authorized scope; no business decisions executed. |
| 19 | Reports | Baseline and saved review data; generate/download | Frozen report snapshots, preview and downloads preserved; footer now returns to overview. |
| 20 | Evaluation Lab / AI Inspector | Existing diagnostic permissions and saved operations | Advanced tools remain accessible through grouped navigation; synthetic results are not claims of model quality. |

Loading, empty, permission, error/retry, session expiry, keyboard navigation and responsive checks are exercised by the browser tests listed below. Screenshots alone do not establish WCAG compliance.

Current-run visual evidence inspected includes [login](../.cache/ux-review-current/01-sign-in.png), [project list](../.cache/ux-review-current/02-projects.png), [source reader](../.cache/ux-review-current/04-readable-source.png), [published scope](../.cache/ux-review-current/06-published-agreement.png), [reviewed finding](../.cache/ux-review-current/08-reviewed-finding.png), [linked evidence](../.cache/ux-review-current/09-linked-evidence.png), [saved report](../.cache/ux-review-current/10-saved-report.png), [mobile report](../.cache/ux-review-current/12-mobile-report.png), and mobile [overview](../.cache/information-design/overview-mobile.png), [requirements](../.cache/information-design/requirements-mobile.png), [delivery review](../.cache/information-design/delivery-intelligence-mobile.png) and [recovery](../.cache/information-design/recovery-mobile.png). These local test captures are disposable and may be replaced by subsequent test runs.

## B. Verified problems

1. Overview recommendations did not distinguish publication/decision authority from contribution authority.
2. The checklist required all current requirements to be approved, although the API publishes selected approved revisions.
3. New drafts could take precedence over pending findings against an existing published baseline.
4. Workspace attention counted historical draft revisions and superseded requirements.
5. Ready recovery drafts were absent from overview attention and recommendations.
6. The Reports footer matched the evidence route before its fragment and offered Reports as its own next step.
7. Jira synchronization appeared available before a project was assigned; source-state explanations and persisted-success transitions were incomplete.
8. Existing browser expectations referenced superseded labels or assumed all AI work must fail after source removal. The latter contradicted retained approved-scope behavior; the replacement asserts exclusion of external records and preservation of history.
9. Ruff, Mypy and ESLint exposed formatting/type issues in the existing working tree.

## C. Changes made

| Files | Purpose and affected behavior |
|---|---|
| [project-progress.tsx](../apps/web/src/components/project-progress.tsx), [project page](../apps/web/src/app/(workspace)/projects/[id]/page.tsx) | Pass explicit review capability; recommend publication only to leads/admins, prioritize published-scope findings, expose recovery approval, and allow selected approved revisions. |
| [workspace_service.py](../apps/api/app/domains/workspace/workspace_service.py) | Count current active requirement drafts and include ready project-scoped recovery drafts in the existing attention response. No new endpoint or schema. |
| [project-navigation.tsx](../apps/web/src/components/project-navigation.tsx) | Resolve Reports fragment correctly and avoid an unrelated Requirements current-page marker. |
| [project-integrations.tsx](../apps/web/src/components/project-integrations.tsx) | Explain unassigned Jira state, disable premature sync, and link synchronized copies to the existing evidence/document workflows. Clarify retained approved records. |
| [requirements-workspace.tsx](../apps/web/src/components/requirements-workspace.tsx) | Successful baseline publication explains the persisted result and links to change analysis. |
| [integration_access.py](../apps/api/app/domains/integrations/integration_access.py), [integration_jobs.py](../apps/api/app/jobs/integration_jobs.py) | Correct type annotations for SQLAlchemy expressions and optional session lookup; no retrieval or worker behavior change. |
| [extraction.py](../apps/api/app/domains/sources/extraction.py), [integration_service.py](../apps/api/app/domains/integrations/integration_service.py), [profile_performance.py](../scripts/profile_performance.py) | Formatting/import corrections required by Ruff; no functional change. |
| [test_workspace.py](../apps/api/tests/test_workspace.py) | Regression coverage for historical drafts, recovery readiness and cross-project exclusion. |
| [project-guidance.spec.ts](../apps/web/tests/project-guidance.spec.ts) | Real role/login/API denials plus explicitly controlled read-model states for recommendations, failed readiness/retry and mobile layout. |
| [integrations.spec.ts](../apps/web/tests/integrations.spec.ts) | Preserve baseline/history checks; ensure removed external source/artifact records do not appear in new assistant retrieval. Wait for the new operation, not an older answer. |
| [ux-journey.spec.ts](../apps/web/tests/ux-journey.spec.ts), [foundation.spec.ts](../apps/web/tests/foundation.spec.ts), [information-design.spec.ts](../apps/web/tests/information-design.spec.ts), [agency.spec.ts](../apps/web/tests/agency.spec.ts), [recovery.spec.ts](../apps/web/tests/recovery.spec.ts), [scope.spec.ts](../apps/web/tests/scope.spec.ts) | Update existing navigation/label expectations, preserve keyboard navigation checks, and verify Reports continuation. |

No new libraries, services, database migrations or AI frameworks were added. The source-policy, deselection, readiness and synchronization implementation that predated this task remains attributed to the existing working tree.

## D. Super Admin journey

Create/open a project → assign members → open Integrations → authorize a permitted account → assign the Jira project or individual Drive documents → synchronize → inspect imported record/processing status → review documents or delivery evidence → return to overview for pending decisions, failures and activity. Drive account browsing remains bound to the administrator who authorized that account. Jira automatic synchronization remains configurable through its existing controls.

## E. Project lead / member journey

Open an assigned project → inspect centrally assigned sources → synchronize assigned sources when permitted → read imported documents → draft requirements → lead/admin approves selected revisions and publishes scope → contribute requests and evidence → inspect proposals and citations → authorized lead records decisions and recovery approvals → generate/review saved reports. Reviewers inspect existing work without contributor actions. Archived/completed projects remain read-only under existing backend policy.

## F. Next-action logic

Priority follows existing authoritative records: source failures → document failures → missing initial sources (admin configures, other roles see the dependency) → active/initial synchronization → pending findings against a published baseline → ready recovery drafts → selected approved revisions awaiting first publication → missing brief/processing → requirement drafts → evidence review → report preparation or saved-report viewing.

Lead/admin authority controls publication and decision wording. Members see the approval dependency or inspection action; reviewers get a view-only continuation. An existing baseline is not invalidated by later drafts. No readiness score or new workflow state is introduced.

## G. Safety verification

Tests use disposable SQLite data and synthetic provider responses unless explicitly configured otherwise. No shared Neon records or external Jira/Drive content were changed. OAuth, project-access checks, baselines, decisions, provenance and worker behavior were not rewritten.

The existing source-management guards require `is_admin` in addition to the project mutation boundary. Leads/members cannot authorize accounts or select unrelated sources. Reviewer synchronization remains forbidden. Portfolio-assistant allowlisting stays separate from source administration. Drive removal retains document history; stale/disconnected Jira artifacts are excluded from new retrieval. The integration browser regression checks that baseline snapshots and previous assistant operations remain unchanged.

## H. Test results

| Command / check | Result |
|---|---|
| `.venv/Scripts/python.exe -m pytest -q -rs` | **265 passed, 13 skipped**, 28 warnings; 288.35 seconds. |
| `.venv/Scripts/python.exe -m ruff check .` | Passed. |
| `.venv/Scripts/python.exe -m mypy` | Passed; 114 source files. |
| `pnpm.cmd --filter @deliverygap/web typecheck` | Passed. |
| `pnpm.cmd --filter @deliverygap/web lint` | Passed. |
| `pnpm build` through the existing Web: build task | Passed; optimized production compilation and all routes generated. |
| `pnpm.cmd --filter @deliverygap/web exec playwright test` and resumed/focused runs | **66 unique tests passed** across interrupted/resumed runs. Stale navigation selectors were corrected; the final full scope-file rerun passed all 11 tests. This is aggregate coverage, not a single uninterrupted green run. |
| Editor diagnostics and `git diff --check` | No errors. |

The 13 skips are five Linux PostgreSQL/Redis/MinIO infrastructure cases, four live-AI opt-in cases, one Windows symlink case, one pgvector connectivity case, and two real-PostgreSQL concurrency cases. Warnings include existing dependency deprecations and SQLite migration constraint-reflection warnings; they do not prove PostgreSQL migration behavior.

Previously completed during this task: focused backend integrations/readiness 21 passed; targeted browser integration, mobile-screen and source-to-report journeys passed. Browser accounting uses only completed passing tests: 22 from the interrupted initial run, five focused checks, 36 from the remaining run, and three additional corrected scenarios in the final 11-test scope rerun. The union is 66 unique tests; interrupted tests and failed attempts are not counted as passes. TypeScript and ESLint passed again after the final selector corrections.

## I. Remaining validation limits

Live Jira/Drive OAuth and provider behavior are not proven by synthetic fixtures. PostgreSQL constraints/concurrency, Redis/RQ recovery and private object-store infrastructure need their configured integration environments; SQLite browser tests cannot establish those properties. No production latency or full WCAG certification is claimed. No external configuration was changed to manufacture a passing test.

## J. Final verdict

**FUNCTIONALLY COMPLETE — LIVE VALIDATION PENDING**

The requested UX refinement and local regression verification are complete. All 66 browser scenarios have passing results, the backend suite passed with the documented 13 skips, and static checks and the production build passed. Live-provider and infrastructure validation described in section I remains outstanding; no production-readiness claim is made for those unexecuted checks.
