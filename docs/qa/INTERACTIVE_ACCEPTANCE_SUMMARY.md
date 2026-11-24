# Interactive application acceptance summary

2026-11-23 reverified. **LOCAL REGRESSION ACCEPTED; OPERATIONAL ACCEPTANCE REMAINS INCOMPLETE.** DG-QA-001 is resolved and verified. All 71 automated Chromium tests and the full backend suite passed locally. Live PostgreSQL, Redis/RQ, MinIO/S3, Jira, Google Drive, and live-provider scenarios remain blocked or untested; no claim is made for those environments.

## Scenario accounting

| Result | Count |
|---|---:|
| Total defined acceptance scenarios | 84 |
| PASS | 71 |
| FAIL | 0 |
| BLOCKED | 10 |
| PARTIAL | 0 |
| NOT TESTED | 3 |

Counting unit: 66 prior browser scenarios + 1 new delayed-citation regression + 3 document-format scenarios + 1 exploratory journey + 13 named operational gaps. Repeated attempts are not extra scenarios. The 10 previously blocked and 3 not-tested operational scenarios remain unchanged.

## Executed checks

| Check | Result |
|---|---|
| Full Chromium suite: `pnpm.cmd --filter @deliverygap/web exec playwright test --workers=1` | **71 passed, 0 failed**, 8.6 minutes. Includes requirement citation/create/review, source ingestion, approval/baseline, reset-password recovery, and the delayed-response regression. |
| Targeted citation browser tests, each repeated 3 times | **6 passed** (normal pagination/save/baseline and controlled-delay/source-switch/rapid-navigation coverage). |
| Backend citation integrity test | **1 passed**; a span paired with a different source version is rejected with HTTP 422. |
| Full backend suite: `& '.venv/Scripts/python.exe' -m pytest -q -rs` | **331 passed, 13 skipped, 31 warnings**, 151.83 seconds. |
| Ruff: `& '.venv/Scripts/python.exe' -m ruff check .` | Passed. |
| Mypy: `& '.venv/Scripts/python.exe' -m mypy` | Passed; 114 source files. |
| Frontend typecheck: `pnpm.cmd --filter @deliverygap/web typecheck` | Passed. |
| Frontend lint: `pnpm.cmd --filter @deliverygap/web lint` | Passed. |
| Production build: `pnpm.cmd --filter @deliverygap/web build` | Passed. |

Targeted citation browser command:

```powershell
pnpm.cmd --filter @deliverygap/web exec playwright test tests/ai-workflows.spec.ts -g "critical controls: (exact citations|delayed passage)" --repeat-each=3 --workers=1
```

Backend mismatch-validation command:

```powershell
& '.venv/Scripts/python.exe' -m pytest apps/api/tests/test_scope_integrity.py::test_requirement_rejects_citation_span_from_another_version
```

The citation regression preserves the selected source version, span ID, and quote after save, retains the pre-existing published baseline, blocks selection while the requested page is unavailable, and rejects late responses for old source/page keys. The backend's existing exact quote and project/version/span validation was preserved.

Backend warnings are dependency deprecations and SQLite/Alembic migration-reflection warnings. The 13 skips are documented in [operational limitations](INTERACTIVE_OPERATIONAL_LIMITATIONS.md); they are not counted as passes or as infrastructure verification.

## DG-QA-001 and regression status

**DG-QA-001 — RESOLVED AND VERIFIED.** The previous picker exposed Page 1 passages while its Page 2 indicator had already advanced. The picker now renders only a passage response keyed to the selected source and page, exposes a page-specific loading status, disables passage selection until that page is available, and ignores stale responses. Switching source clears its citation and resets pagination. An intentionally selected citation remains preserved while browsing other pages.

See the [defect record](INTERACTIVE_DEFECT_REGISTER.md) for root cause, changed files, prior intermittent runtime evidence, and regression details. The full local suite confirms requirement creation/review, evidence selection, approval, and immutable baseline behavior remain functional.

## Remaining boundaries

All browser verification used a disposable local SQLite smoke API, synthetic fixtures, and fixture/mocked provider integrations. The full backend suite also uses local test infrastructure; 13 tests were skipped. These results do **not** establish live PostgreSQL, Redis/RQ, S3, Jira, Google Drive, or AI-provider behavior. The ten previously blocked operational scenarios and three not-tested scenarios remain recorded in [the test matrix](INTERACTIVE_TEST_MATRIX.md) and [operational limitations](INTERACTIVE_OPERATIONAL_LIMITATIONS.md).

## Deliverables

- [Complete test matrix and scenario ledger](INTERACTIVE_TEST_MATRIX.md)
- [Interactive browser report and measurements](INTERACTIVE_BROWSER_REPORT.md)
- [Defect register](INTERACTIVE_DEFECT_REGISTER.md)
- [Infrastructure verification](INTERACTIVE_INFRASTRUCTURE.md)
- [Operational limitations](INTERACTIVE_OPERATIONAL_LIMITATIONS.md)
- This acceptance summary

Existing staged, unstaged, and untracked work was preserved. No live data, external integration, migration, or runtime configuration was modified.
