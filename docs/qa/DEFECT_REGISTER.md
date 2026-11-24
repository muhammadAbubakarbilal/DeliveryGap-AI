# Defect register

**Assessment date:** 2026-11-03
Only confirmed product defects are classified as product defects. Stale tests, incomplete coverage and infrastructure blockers are tracked separately.

## Confirmed defects fixed

| ID | Severity | Area | Root cause and correction | Verification |
|---|---|---|---|---|
| QA-DB-001 | P1 (migration blocker) | PostgreSQL migration 0021 | PostgreSQL table recreation of `delivery_artifacts` conflicted with the referencing `artifact_links` FK. PostgreSQL now replaces the named check constraint in place; SQLite retains batch recreation. | **PASS:** isolated Neon upgrade to 0040, downgrade to 0020, constraint restoration, re-upgrade to 0040; public revision unchanged and temporary schema removed. |
| QA-TYPE-001 | P2 (tooling) | `assistant_service.py` | Strict mypy inference collision and unsafe/loosely typed citation/timing handling were corrected. | **PASS:** targeted strict mypy and Ruff; focused backend tests passed. |

## Test issues corrected; not product defects

| ID | Severity | Area | Status |
|---|---|---|---|
| QA-E2E-001 | Test-only | Financial assumption disclosure | Updated tests to open the collapsed `<details>` disclosure before filling its fields. |
| QA-E2E-002 | Test-only | Human-labeled evaluation case | Added required classification and relevance-review attestations before freeze. |
| QA-E2E-003 | Test-only | Rendered decision status | Updated expectation to match the human-readable label, not the internal enum spelling. |
| QA-E2E-004 | Test-only | Inspector/retry/multi-action selectors | Scoped repeated controls and made retained-card counts account for pre-existing entries. |
| QA-E2E-005 | Test-only | Browser workflows | The retry test selected among repeated retained operation cards and could observe a different operation. It now scopes retry controls to the created operation card and asserts the exact retry URL and idempotency key. The full Chromium suite passes 52/52; no product defect was confirmed. |

## Outstanding quality/release issues

| ID | Severity | Area | Status |
|---|---|---|---|
| QA-TOOL-001 | P2 | Full strict mypy | Three diagnostics remain because installed `boto3`/`botocore` packages have no available type stubs/typed markers. |
| QA-TOOL-002 | P2 | Full Ruff | Eight findings remain across `ai_gateway.py`, `main.py`, `routes.py`, and tests; touched migration/assistant files pass targeted Ruff. |
| QA-QA-001 | P1 release gate | Performance, accessibility, live-provider, recovery, cross-browser evidence | Not tested; release readiness remains blocked for production claims. |
| QA-AI-001 | P1 evidence gap | Human-reviewed AI quality evidence | No real independent reviewers or accepted human ground truth; classification and semantic-support quality claims remain unavailable. |

No P0 issue was confirmed in the executed checks. The absence of a confirmed P0 is not a clean security audit. See [SECURITY_TEST_REPORT.md](./SECURITY_TEST_REPORT.md) and [RELEASE_READINESS_REPORT.md](./RELEASE_READINESS_REPORT.md).
