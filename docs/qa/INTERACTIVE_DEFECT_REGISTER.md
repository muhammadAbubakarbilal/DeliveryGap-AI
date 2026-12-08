# Interactive QA defect register

Updated 2026-11-14. DG-QA-001 was reproduced in the prior interactive run, fixed, and verified with delayed-response browser coverage. Current local regression results are recorded in [the acceptance summary](INTERACTIVE_ACCEPTANCE_SUMMARY.md) and [the test matrix](INTERACTIVE_TEST_MATRIX.md).

## Reverification on 2026-11-23

- **DG-QA-001:** Reverified with the final Chromium suite. Exact-citation and delayed-passage browser journeys pass.
- **Cancelled reports:** Reverified in the project-guidance journey across lead, member, and reviewer roles.
- **Password reset fragment:** A fresh browser run found a reset-link rendering defect and an ambiguous test label. The fragment state now renders only when a token is present, and the browser assertion uses an exact label. The focused reset test passed; the final Chromium suite passed **71/71**.
- **Password-reset auth fixture:** A backend test fixture supplied only the reset flag, which broke subsequent login by omitting session settings. The fixture now supplies complete login settings. Focused password/reset tests passed **13/13**.

## DG-QA-001 — Previous-page citation remains selectable after advancing passages

- **Severity:** Medium; citation correctness and misleading loading state.
- **Status:** **RESOLVED AND VERIFIED** in the disposable local environment.
- **Role/environment:** Administrator acting as project lead; synthetic project/source data, Chromium, Next.js, and disposable SQLite smoke API. No provider dependency.
- **Route:** `/projects/{synthetic-project-id}/requirements`.
- **Prerequisite:** A ready source with 27 distinct line passages; the first page contains 25.
- **Original reproduction:** Open Create draft, select the 27-line source, click **Next passages**, then select the first available non-placeholder option in **Source passage** before the next-page response completes.
- **Original behavior:** The page indicator advanced to 2 while Page 1 options remained selectable. Selecting one retained Obligation 1 as the citation and exact quote, despite the user navigating to Page 2.
- **Prior runtime evidence:** The original interactive run failed the existing exact-citation assertion; unchanged focused repetitions failed twice and passed once. The existing failure screenshot and run logs are retained under the ignored local QA cache referenced in the original browser report. A fresh, fast local run before the fix passed 3/3, confirming that ordinary local response speed does not reliably expose the race.
- **Root cause:** Passage page and passage data were independent state. Changing `spanPage` immediately changed the indicator while leaving the previous `spans` available to the enabled select until the request completed. The response was not keyed to its source/page, and cancellation alone did not provide an explicit latest-request guard.
- **Minimal correction:** In [requirement-evidence-picker.tsx](../../apps/web/src/components/requirement-evidence-picker.tsx), associate loaded passages/errors with their source and page; render options only when that key matches the current selection; derive a page-specific loading status and disable passage selection while the current page is unavailable; and guard responses with abort cleanup plus a request identifier. Changing source clears the old citation and total and resets to Page 1. Browsing pages keeps a deliberately selected citation and quote as **Current cited passage** rather than silently discarding it.
- **Citation integrity:** [requirement_service.py](../../apps/api/app/domains/requirements/requirement_service.py) remains the authority: it checks that the span belongs to the submitted project and exact source version and that the quote occurs in the span. No backend behavior, schema, API contract, approval rule, or baseline was changed. A new synthetic API test confirms a version/span mismatch is rejected with 422.
- **Changed files:** [requirement-evidence-picker.tsx](../../apps/web/src/components/requirement-evidence-picker.tsx), [ai-workflows.spec.ts](../../apps/web/tests/ai-workflows.spec.ts), [test_scope_integrity.py](../../apps/api/tests/test_scope_integrity.py), this register, [the test matrix](INTERACTIVE_TEST_MATRIX.md), [the browser report](INTERACTIVE_BROWSER_REPORT.md), and [the acceptance summary](INTERACTIVE_ACCEPTANCE_SUMMARY.md).
- **Regression coverage:** The existing pagination journey now verifies the saved source version, span ID, quote, and preservation of the previously published baseline. A controlled Playwright route delay verifies the passage select is disabled and stale options are absent while loading, a source switch clears the old citation and resists the delayed old-source response, and rapid Next/Previous navigation does not restore stale page options. The API test verifies mismatched citation references are rejected.
- **Verification:** Targeted command `pnpm.cmd --filter @deliverygap/web exec playwright test tests/ai-workflows.spec.ts -g "critical controls: (exact citations|delayed passage)" --repeat-each=3 --workers=1`: **6 passed** (3 repetitions of each browser test). Full Chromium suite: **70 passed, 0 failed**, 11.6 minutes. Full backend suite: **321 passed, 13 skipped, 28 warnings**. Ruff, Mypy, frontend typecheck, lint, and production build passed. Exact commands and timings are in the acceptance summary.
- **Impact/residuals:** No persisted incorrect citation, modified approved revision, or changed published baseline was observed. The browser and backend checks used synthetic/local fixtures; they do not establish live PostgreSQL, Redis/RQ, Jira/Drive, or AI-provider behavior.

## Test and tooling incidents (historical; not application defects)

| ID | Observation / evidence | Resolution and retest |
|---|---|---|
| T01 | First suite interrupted; processes and test servers unavailable on continuation. | Restarted with fresh disposable data; partial run excluded from historical totals. |
| T02 | Integrated browser tabs hidden; login clicks timed out waiting for stability. | Independent Playwright Chromium successfully executed login and complete source-to-report workflow. No force clicks used. |
| T03 | Exploratory script selected nonexistent `OUT_OF_SCOPE`. | Inspected actual classification options; selected `POTENTIAL_SCOPE_ADDITION`; entire journey passed. No application edit. |
| T04 | Oversized-upload assertion matched validation alert and Next.js route announcer. Error already displayed correctly. | Scoped assertion to main content; all three document-format tests passed. Validation assertion retained. |
| T05 | Redirected PowerShell native progress output appeared as NativeCommandError. | Direct executions confirmed exit 0 for typecheck, lint, and production build. |

No cosmetic changes, domain redesign, migration, dependency addition, or assertion weakening was made. The fix is limited to citation selection/loading state and regression coverage. The generated Next.js type-reference file may be refreshed by dev/build commands; its existing worktree changes were preserved.

Usability observations: the inspected mobile report remains within the viewport and exposes a readable snapshot, but the evidence/report page is long. No reproducible navigation or functional failure was demonstrated, so this is not classified as a defect or used to justify a redesign.
