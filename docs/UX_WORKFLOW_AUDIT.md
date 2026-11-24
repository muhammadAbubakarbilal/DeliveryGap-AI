# DeliveryGap AI: first-time project manager workflow audit

## Implemented continuation — 29 October 2026

The current frontend extends the existing teal visual identity and API integration. Shared decision sections, guided empty states, optional workflow introductions and a text-only report reader are implemented in [information-design.tsx](../apps/web/src/components/information-design.tsx). No dependencies, backend rules, database schema or AI inference logic changed.

- Dashboard/project creation: optional first-entry explanation, name-first setup, optional description, actual project progress and explicit prerequisites. Progress distinguishes recorded setup from available ongoing review; it never claims delivery completion.
- Navigation: current project context, business-oriented groups, advanced tools kept accessible, and relevant follow-up links from risk/recovery/evidence workflows.
- Core workflows: clearer source instructions; requirement-quality problem/evidence/improvement hierarchy; scope, delivery and risk decision sections; evidence-match reasons and excerpts; recovery recommendations visible before approval, separate from execution and draft communications.
- Supporting workflows: Assistant answer/citation spacing, evaluation metric explanations and expandable raw case/integrity data, explicit advanced Inspector context, optional GitHub setup guidance, planning/scenario explanations, and document-style report previews with original text preserved.
- Shared layout: bounded prose widths, wrapping for long titles/identifiers, responsive navigation/forms, consistent decision actions, keyboard-visible disclosure focus and a focusable skip-link destination.

Verification: production build and TypeScript passed; ESLint passed with the pre-existing unused `kindLabel` warning. Five existing targeted browser scenarios passed (three critical-control scenarios plus the automated and manual source-to-report journeys). Two further existing navigation/grounded-analysis scenarios passed. The new information-design scenario checks first-entry guidance, keyboard navigation, all 14 major project views at 390px, desktop/tablet overview widths, reduced motion and runtime errors. [Final navigation results](../.cache/ux-navigation-retest.json), [critical/journey results](../.cache/ux-information-final.json), [mobile follow-up results](../.cache/ux-mobile-final.json), [screenshots](../.cache/information-design/).

Initial new-test failures were retained: an unscoped alert locator matched Next.js's route announcer; a navigation race captured `/projects` before the project URL settled. Fixes scoped errors to the main content and awaited the actual project URL. Existing assertions for permissions, citations, concurrency, immutability and saved results were preserved. The existing engineering-walkthrough test now opens its intentionally collapsed disclosure before checking its contents.

The final presentation stress check also passed with a controlled, unsaved recovery response containing long explanations and an unbroken identifier: no horizontal overflow at 390px, recommendations remained visible, and an unapproved/rejected proposal exposed no execution button. This is a presentation fixture, not successful AI inference. [Long-output result](../.cache/ux-long-output-final.json). Final production build and typecheck passed after the follow-up navigation changes.

All writes used disposable fixture projects. Screenshots and fixture-backed journeys do not establish live AI quality, exhaustive accessibility compliance or coverage of every field option. The older 146-control inventory is prior functional evidence, not a regenerated inventory of these UI additions. Historical notes below are retained.

Date: 21 October 2026. Target: the existing local application and ShopFlow demonstration project. Scope: all application routes, their rendered workspaces, shared controls, and frontend API integrations. This is an implementation audit, not an AI-quality or deployment certification.

## Outcome and acceptance contract

A project manager should be able to explain the agreement, assess a new request against it, inspect supporting delivery evidence, and export a review without developer assistance. Preserve the existing visual identity and all operations. Use stored data for progress; distinguish evidence coverage from implementation completion. Leads remain responsible for approvals. No backend rewrite or new dependencies are required.

Acceptance: a new project points to sources; a populated project shows its actual scope and review attention; all eight workflow destinations are directly navigable; each step explains its purpose, prerequisite, action and consequence; read-only roles understand why they cannot act; existing retry, permission and immutability checks continue passing; ShopFlow completes the manual end-to-end journey in a browser. AI assistance remains optional and is not claimed to have been evaluated with a live provider.

## Earlier audit notes retained from the existing worktree

The following notes and capture links predate this continuation. They are retained
for context, not claimed as fresh browser evidence. Current-run evidence and
verification are listed at the end of this document.

1. **Projects:** attractive cards and search, but the banner describes a foundation release rather than the user's actual end-to-end goal. Account creation and project membership are separate, which needs explaining. [Capture](../.cache/ux-audit/1-before.png).
2. **Overview:** five static instructions give every action equal weight. Existing documents, baseline, pending proposals and evidence gaps are invisible. The user is sent to upload even when scope already exists. [Capture](../.cache/ux-audit/2-before.png).
3. **Documents:** upload and library are integrated, but “parsing” and “source” obscure the business outcome. Uploading does not create requirements, and that distinction must be explicit. [Capture](../.cache/ux-audit/3-before.png).
4. **Requirements and baselines:** the project name substitutes for a screen title; extraction dominates even with AI disabled. Approval, selection and publication are different actions with insufficient explanation. Checkbox layout separates controls from their labels. Baselines are buried at the bottom. [Capture](../.cache/ux-audit/4-before.png).
5. **Analysis and findings:** manual comparison, AI processing, a developer fixture and saved findings compete on a long page. BM25, ranks and character offsets dominate the explanation. Uppercase classifications and review actions do not explain consequences. [Capture](../.cache/ux-audit/5-before.png).
6. **Delivery evidence, traceability and reports:** evidence records, links and accepted coverage are distinct but not explained. Reports are embedded after CSV import rather than presented as a workflow destination. An initial evidence capture showed loading and was rejected; loaded-state verification is recorded below.
7. **People and access:** the directory and actions are clear, but enabling an account can be mistaken for assigning project access. [Capture](../.cache/ux-audit/7-before.png).

## Screen-by-screen business contract

| Screen / route | Problem solved and meaning of displayed information | What to do and why | Prerequisite | Next step / clarified labels |
| --- | --- | --- | --- | --- |
| `/` | Entry point; redirects to Projects | Sign in if required, then choose a project | Active account | Projects |
| `/login`, sign-up mode | Establish identity or request workspace access | Sign in; request an account if needed. Admin activation permits login, not automatic project access | Admin approval for new accounts | Assigned projects; contact admin for password reset |
| `/projects` | Find the project whose agreement and delivery you are reviewing | Open an assigned project; admins may create one | Membership or admin role | Project overview; empty state explains who creates/assigns projects |
| `/projects/[id]`, Overview | Central coordination: source total, requirement total, latest baseline, accepted-evidence coverage and pending reviews | Follow the recommended action; investigate attention counts | Project access; evidence metrics require a baseline | Sources, requirements, findings, traceability or reports according to saved state. Counts are not completion percentages |
| Overview, Members | Determine who may contribute or approve | Lead assigns member, reviewer or lead access | Existing workspace account; lead/admin to edit | Return to overview; reviewers view only |
| Overview, Settings | Maintain project purpose, archive state and optional external-AI consent | Set name/description; manage consent knowingly; reactivate before edits | Lead/admin | Requirements or analysis. Consent is not needed for manual work |
| `/projects/[id]/documents` | Collect the agreement and subsequent conversations with preserved originals | Upload or paste scope; label document purpose; check readable text | Contributor access; supported text-based file | Requirements; Ready to use means readable text, not approved scope |
| `/projects/[id]/documents/[documentId]` | Inspect source evidence and versions | Read page locations, switch to exact text, verify against original, retry failed reading if needed | Uploaded document; processing complete for extracted text | Back to all documents or forward to requirements. Version upload preserves previous originals |
| `/projects/[id]/requirements` | Convert prose into reviewable obligations | Create/extract drafts, check source quote, revise, approve/reject | Ready source for grounded approval; lead approves | Select approved revisions and publish. Drafts are not agreements |
| Requirements, extraction | Optional assistance proposing requirements | Select source, start extraction, inspect resulting drafts | Contributor, ready source, enabled consent/provider/worker | Review drafts. Technical processing limits remain expandable |
| Requirements, draft/evidence picker | Explain a requirement with its supporting source | Select source/version/passage and exact supporting quote | A ready source; draft may be saved without evidence but cannot be approved without it | Lead review |
| Requirements, split/merge/history | Correct requirement granularity without losing history | Split or merge when needed; inspect lineage | Lead and cited parent requirements | Review resulting drafts; original published scope stays unchanged |
| `/requirements#baselines` and publication section | Save the agreed set of approved revisions | Select approved revisions, then publish; inspect saved sets | Lead/admin, at least one approved selection | Analysis. B1 means Baseline 1; later edits do not silently change it |
| `/analysis`, manual comparison | Record a human assessment of a new request | Choose baseline, enter request, cite scope and explain proposed classification | Published baseline and contributor role | Findings; no AI required |
| `/analysis`, AI comparison | Propose how a new request relates to scope | Choose baseline, paste request, queue; inspect partial/failure outcomes | Baseline, consent, working provider and worker | Findings. Retrieval ranks are not probabilities; advanced details are expandable |
| `/analysis`, synthetic demo disclosure | Reproduce a known sample conflict for demonstration | Replay only the documented USD/EUR/GBP fixture | Exact matching single-item baseline | Inspect fixture findings; never presented as general AI analysis |
| `/analysis#findings` | Make accountable decisions about proposed changes | Read both sides; confirm assessment, dismiss it, or request clarification | Saved analysis/manual proposal; lead decides | Delivery evidence/traceability. Confirmation does not authorize extra scope or modify baseline |
| `/evidence`, record/history | Record tasks, test outcomes and pull requests | Save a record with external ID, title, outcome and optional URL; revise with history | Contributor access | Link to requirement. Saved record is not automatically accepted evidence |
| `/evidence#traceability` | Inspect the connection between agreement and delivery | Select baseline, link records, accept/reject links, investigate changed evidence | Baseline; records for links; lead for acceptance | Reports. Proposed, accepted, changed and missing evidence are different states |
| `/evidence#imports` | Bring existing task/test records into review | Download template, preview CSV, fix errors, confirm import | Contributor; baseline only needed to resolve requirement references | Review imported links. Import is optional, not a report prerequisite |
| `/evidence#reports` | Share an immutable review snapshot | Select Report baseline here, optionally expand finding filters, generate, preview/download | Baseline; contributor to generate; viewers can download | Stakeholder review or return to overview. Scope selection is shared with Traceability. Markdown for reading, CSV for spreadsheets; later changes require another report |
| `/admin/users` | Manage workspace accounts independently of projects | Create/enable accounts and reset passwords; then assign project membership | Super admin | Project Members. Disabled/awaiting approval accounts cannot sign in |
| Loading, error and expired-session surfaces | Recover without guessing backend architecture | Wait for loading, retry failed reads, sign in on expiry | Service availability | Resume workflow; failure is not displayed as zero progress |

## Implementation and integration coverage

- Navigation and shell: `ProjectNavigation`, project layout, `Shell`, login, server session check, workspace error/loading boundaries. Existing routes remain intact; hash destinations expose sections instead of duplicating business logic or adding placeholder screens.
- Overview: `ProjectProgress` reads project-scoped document and requirement totals, latest baseline, baseline overview and recent report operations. Overview counts come from the existing backend snapshot endpoint. Recent report activity is explicitly recent, not an all-time total. Failed reads show retry rather than fabricated zeros.
- Sources: `SourceWorkspace`, `SourceReader`, `QuotedPassage` retain uploads/manual source commands, version/job polling, retry, spans, immutable downloads, exact text and source anchors.
- Scope: `RequirementsWorkspace`, `RequirementExtraction`, `RequirementEvidencePicker` retain drafts/revisions, approve/reject, split/merge, source checks, idempotent publication, extraction jobs, retries/cancellation and pagination.
- Changes: `AnalysisWorkspace`, `ManualChange`, `GroundedAnalysis` retain baseline citations, manual analysis, queued analysis, fixture replay, request segments and finding decisions with optimistic concurrency.
- Delivery: `EvidenceWorkspace`, `ImportsReports` retain artifact revisions/history, baseline selection, traceability links and bulk reviews, CSV preview/commit, job polling, report filters, snapshot preview and downloads.
- API transport: generated OpenAPI types and existing CSRF/session-aware wrapper remain in use. FastAPI remains authoritative for every project read and write. No authorization is inferred from guidance text.

## Accessibility and interaction considerations

Maintained semantic links, buttons, labeled controls, alerts, visible keyboard focus, source anchors and reduced-motion-safe behavior. Corrected checkbox/label alignment. Navigation uses actual URLs and section anchors; keyboard activation is tested. Responsive summary cards and navigation wrap. No new animation or dependency was introduced. Screenshots alone do not establish WCAG compliance; screen-reader and comprehensive contrast audits are outside this verification.

## Verification

### Changes completed during this continuation

- Kept a single shared workflow navigation instead of duplicating it on individual routes.
- Added real-data setup milestones and a recommended next action to the project workspace. Setup progress is explicitly separate from delivery completion; a change request is not required before evidence review or reporting.
- Published baselines now expand into readable requirement titles and saved text. Internal revision identifiers remain available under technical details, with loading, failure and retry states.
- Reports now has its own labeled baseline selector, synchronized with Traceability. Direct report navigation no longer requires finding an unrelated selector earlier on the page. Finding filters are optional and collapsed; report generation waits for the selected scope summary.
- Prevented a previous baseline's traceability rows from appearing while another scope loads. Added explicit loading and empty-filter messages.
- Corrected AI/manual/synthetic provider descriptions and project AI-consent copy. The configured provider is no longer incorrectly presented as a particular vendor or as manual analysis.
- Added an end-to-end manager journey regression covering source text, cited draft, approval, publication, manual proposal, review decision, accepted test evidence, direct report navigation, download content and mobile keyboard navigation.

Production infrastructure and live-model accuracy are separate from this frontend workflow audit. Current verification results follow below.

### Verification scope and limits

Browser tests run Chromium against the actual Next.js frontend and FastAPI endpoints using a disposable SQLite ShopFlow test workspace. Manual workflow writes are persisted in that test database; test infrastructure supplies storage, background execution and synthetic AI responses. This is not a mock frontend, but it does not certify PostgreSQL constraints, production Redis/RQ recovery, private S3 deployment or live AI quality.

The saved local demonstration project was not modified: its configured seed password was empty and no authenticated browser session was supplied. No existing account password was reset. Backend and authentication changes already present in the working tree were preserved, not rewritten as part of this UX continuation.

Earlier test runs caught two baseline-label selector issues, now corrected using explicit control labels, and a test navigation race, corrected by waiting for the project view before capturing its URL. Development-mode output also included a native disclosure hydration warning when a test opened it before hydration; no claim of a warning-free console or complete WCAG conformance is made.

### Results (21 October 2026)

| Check | Result |
| --- | --- |
| Full Chromium suite, `pnpm --filter @deliverygap/web exec playwright test` | 16 passed in 3.3 minutes |
| Final targeted manager journey after screenshot-discovered same-baseline reselection fix | 1 passed; accepted traceability remains visible after selecting the same report baseline twice |
| `pnpm --filter @deliverygap/web typecheck` | Passed; final production build also completed TypeScript validation |
| `pnpm --filter @deliverygap/web lint` | Passed after final code change |
| `Web: build` production task | Passed after final code change; all existing routes built |
| Editor problems / whitespace check | No errors / no whitespace errors (Windows line-ending warnings only) |

The complete journey verified: sign in → new ShopFlow workspace → saved/readable USD source → cited requirement draft → approval → B1 publication → manual EUR/GBP conflict proposal → confirmed review → test evidence → accepted requirement link → direct Reports navigation → generated snapshot → HTTP 200 Markdown download containing the evidence → dashboard coverage 1/1 → keyboard Reports navigation at 390px width. Coverage remains labeled as evidence, not delivery completion.

### Current browser evidence

Fresh desktop/mobile captures were visually inspected. The initial Projects loading-state capture was replaced with a loaded-state capture. An earlier integrated-browser tiled image was rejected and is not evidence.

- [Sign in](../.cache/ux-review-current/01-sign-in.png) and [loaded ShopFlow project list](../.cache/ux-review-current/02-projects.png).
- [First recommended action](../.cache/ux-review-current/03-first-step.png) and [readable source](../.cache/ux-review-current/04-readable-source.png).
- [Approved requirement](../.cache/ux-review-current/05-approved-requirement.png) and [readable published agreement](../.cache/ux-review-current/06-published-agreement.png).
- [Manual request comparison](../.cache/ux-review-current/07-compare-request.png) and [reviewed finding](../.cache/ux-review-current/08-reviewed-finding.png).
- [Accepted delivery evidence](../.cache/ux-review-current/09-linked-evidence.png) and [saved report with retained traceability](../.cache/ux-review-current/10-saved-report.png).
- [Populated central workspace](../.cache/ux-review-current/11-project-workspace.png) and [mobile report destination](../.cache/ux-review-current/12-mobile-report.png).

These local captures are generated verification artifacts in the ignored cache; the reproducible journey is [ux-journey.spec.ts](../apps/web/tests/ux-journey.spec.ts). The client-facing explanation is [CLIENT_WORKING_GUIDE.md](./CLIENT_WORKING_GUIDE.md).
