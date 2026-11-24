# Interactive browser testing report

2026-11-14, Windows, Chromium, Next.js development server and the repository's disposable FastAPI harness. See [infrastructure boundaries](INTERACTIVE_INFRASTRUCTURE.md), [test matrix](INTERACTIVE_TEST_MATRIX.md), [defect register](INTERACTIVE_DEFECT_REGISTER.md), and [final acceptance](INTERACTIVE_ACCEPTANCE_SUMMARY.md).

## Method and roles

Executed the existing Playwright journeys, three new document-format scenarios, and a separate exploratory monthly-reporting journey. Browser controls perform the mutations; authenticated API reads verify selected durable results. Existing tests also create documented synthetic fixtures through APIs. No direct insertion into a shared database or live external write occurred.

Admin, lead, member, reviewer and outsider behavior are covered by browser/API assertions. Role-aware guidance tests deliberately mock some read-model states; those assertions establish presentation behavior, not persistence for mocked responses. Synthetic AI adapters exercise real local operation/service code but do not establish live model quality. Integration consent redirects and external calls are replaced by fixture responses; local callbacks, authorization, import, parsing, review and history remain application paths.

## Exploratory monthly-reporting journey

Actual project route: `/projects/906bf82a-5bc0-4f9c-b6a3-fd457530b34b` in the second disposable database. IDs are ephemeral and cease to work after harness shutdown.

1. Opened `/login`, filled the email/password form and clicked **Sign in**; Projects loaded.
2. Clicked **New project**, entered a synthetic title and clicked **Create project**; opened its overview and observed the initial source-assignment guidance.
3. Opened **Sources**, checked **Enter manual text instead**, entered “The system shall provide monthly reporting.” and clicked **Save manual source**. Opened the saved document and verified readable text. [Source screenshot](../../.cache/interactive-qa-2026-11-14/03-exploratory-source.png).
4. Opened **Requirements**, clicked **Create draft**, selected the saved source version and passage, then **Save draft**, **Approve**, selected the revision and clicked **Publish baseline**. The UI confirmed publication.
5. Opened **Change requests**, selected B1, entered the daily automated-email request, chose **Potential scope addition**, cited the approved requirement, saved the manual proposal and clicked **Confirm proposal**. Reload retained `Review: confirmed`. [Decision screenshot](../../.cache/interactive-qa-2026-11-14/04-exploratory-change.png).
6. Opened `/evidence#reports`, selected B1, clicked **Generate executive report**, then **Preview snapshot**. Download returned HTTP 200 and contained Monthly reporting. [Report screenshot](../../.cache/interactive-qa-2026-11-14/05-exploratory-report.png).
7. Checked the report at 768 px and 390 px; no horizontal overflow. [Tablet](../../.cache/interactive-qa-2026-11-14/06-report-768.png), [mobile](../../.cache/interactive-qa-2026-11-14/06-report-390.png). Visually inspected the mobile capture.
8. Opened Dashboard, clicked **Sign out**, then revisited the protected project URL; redirected to login.

This journey recorded zero page exceptions and zero HTTP responses >=400. It does not claim zero console warnings across the entire suite. Next.js development processes emitted repetitive NO_COLOR/FORCE_COLOR warnings. Navigation request aborts in the integrated browser were observed during route changes; completed UI/API assertions did not demonstrate failed business commands from those aborts.

## Additional executed browser coverage

- Signup, invalid login, administrator activation, password reset, disabling, logout and protected-route rejection.
- Project creation with a lost response, membership changes/removal, owner transfer, lifecycle controls, reviewer restrictions, contributor restrictions and cross-project denials.
- Synthetic Jira/Drive connection, assignment, synchronization, imported source reading, evidence review, retained history and source eligibility.
- TXT/manual ingestion, invalid PDF recovery, original version preservation, source-reader races, extraction/citations, approval/rejection, split/merge and immutable baseline selection.
- Manual/CSV artifacts, partial import validation, proposed/accepted/rejected links, stale revisions and frozen reports.
- Delivery review, risk decisions, impact/commercial assessments, scenarios, recovery generation/approval/execution, negative decisions and cancellation.
- Project and portfolio assistants, conversation history, citations, inspector, evaluation datasets/review/snapshots and provider error/retry presentation.
- Search stale-response/error recovery, keyboard navigation, desktop/tablet/mobile route checks and loading/empty guidance. Route rendering is counted only as rendering coverage.

The executed scenario ledger in the matrix names each test and links its assertions. The existing action recorder captures click/fill/select/navigation locations with filled values omitted: [action evidence](../../.cache/interactive-qa-2026-11-14/functional-actions.json). [Runtime route inventory](../../.cache/functional-surface/route-controls.json) enumerates the inspected workspace and project pages.

In the pre-fix run, requirement evidence selection after Next passages returned the previous page's first quote; two of three unchanged focused repeats reproduced it. [DG-QA-001](INTERACTIVE_DEFECT_REGISTER.md) records the original behavior. The post-fix rerun and full-suite results are below.

## Newly reusable coverage

[document-formats.spec.ts](../../apps/web/tests/document-formats.spec.ts) adds valid PDF and DOCX uploads, extracted-text visibility, refresh persistence, exact original bytes, and rejection of a file one byte above 10 MB with an empty library after reload. Fixtures contain only one synthetic monthly-reporting requirement. All three scenarios passed after correcting an ambiguous alert locator; no application code changed.

## Observed performance

These are one warmed local run with automation overhead and concurrent tests/builds, not production metrics or percentile estimates.

| Interaction | Observed wall time |
|---|---:|
| Fill login and reach Projects | 684 ms |
| Create project and open overview | 1,477 ms |
| Save manual source and open extracted text | 1,547 ms |
| Draft, approve and select requirement | 942 ms |
| Publish baseline and see confirmation | 91 ms |
| Save and confirm change proposal | 840 ms |
| Generate report and open preview | 4,077 ms |
| Dashboard navigation to heading | 54 ms (heading readiness only) |
| Logout plus protected URL rejection | 663 ms |

[Exploratory telemetry](../../.cache/interactive-qa-2026-11-14/exploratory.json) records completed API request durations and counts without bodies or credentials. Repeated list/readiness/operation requests occur during navigation and polling; this run does not establish a performance defect. Search/filter correctness and integration progress were exercised in the suite, but their separate interaction latencies were not instrumented.

## Limitations

Actual elapsed session expiry, exhaustive parallel user races, load testing, full accessibility certification and live services remain outside verified results. No screenshot or static inspection is counted as a completed business workflow. The interrupted first run is not added to the final scenario total.

## Post-fix citation verification

The citation picker was retested with controlled Playwright route delays using synthetic source versions. While Page 2 was held pending, the passage select was disabled and the Page 1 options were absent. Switching to another source cleared the selected passage and exact quote; releasing the delayed old-source response did not replace the new source's options. A held Page 2 request followed by Previous returned to Page 1 without exposing Page 2 passages.

| Post-fix check | Result |
|---|---|
| Existing exact-citation/save/baseline scenario, repeated 3 times | **3 passed**; saved version, span ID, quote, and prior baseline verified. |
| Controlled-delay/source-switch/rapid-pagination scenario, repeated 3 times | **3 passed**. |
| Full Chromium Playwright suite | **70 passed, 0 failed**, 11.6 minutes. |
| Full backend suite | **321 passed, 13 skipped, 28 warnings**. |

These are local synthetic-fixture results. They do not claim live PostgreSQL, Redis/RQ, Jira, Drive, S3, or AI-provider verification; see the [acceptance summary](INTERACTIVE_ACCEPTANCE_SUMMARY.md) and [operational limitations](INTERACTIVE_OPERATIONAL_LIMITATIONS.md).
