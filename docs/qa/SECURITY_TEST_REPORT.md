# Security test report

**Assessment date:** 2026-11-03
**Scope:** Safe automated checks and isolated browser/API workflows; not a penetration test or security certification.

## Findings and coverage

| Area | Status | Evidence / limitation |
|---|---|---|
| Authentication and session gates | **PASS** | Backend and browser tests exercise login, protected routes and session-based access. Expiration, fixation and all invalidation paths were not exhaustively assessed. |
| Project role authorization | **PASS** | API tests and browser scenarios exercise membership and lead/admin permission boundaries. The full role × endpoint matrix was not run. |
| Portfolio assistant privilege | **PASS** | Tests require active workspace admin plus explicit email allowlist; ordinary users are denied. Selected-project scope is validated server-side. |
| Cross-project isolation | **PASS** | Focused management-assistant tests cover scope validation, actor-isolated history and unauthorized scope denial. This does not constitute a complete endpoint-wide BOLA audit. |
| CSRF and state-changing APIs | **PASS** | Existing API tests use CSRF/origin requirements and verify denial for untrusted actions; not every mutation endpoint was fuzzed. |
| AI prompt injection / untrusted retrieved content | **PASS (automated cases)** | Synthetic tests exercise untrusted document instructions and output/citation rejection. No live model adversarial test was run. |
| Sensitive-data/log review | **NOT TESTED** | No dedicated full log/telemetry redaction audit was performed in this QA run. |
| Dependency vulnerability scan | **PASS (limited)** | `pnpm audit --prod` reported no known production JS vulnerabilities. Python dependency vulnerability scanning was not completed. |
| SQL injection, XSS, SSRF, adversarial upload (path traversal/oversize/polyglot) | **NOT TESTED** | No formal security test harness or penetration test was run. Basic invalid-upload rejection is covered by `ai-workflows.spec.ts`; existing validation is not a substitute for adversarial testing. |
| Cross-organization isolation | **NOT APPLICABLE** | Product data model inspected here is a single internal workspace, not organization/tenant isolated. |
| MFA, rate limits, email verification | **NOT TESTED / NOT EVIDENCED** | These capabilities were not assumed to exist. |

## Security-specific conclusions

- No confirmed P0/P1 security vulnerability was established by the checks summarized here. This is **not** equivalent to a clean security audit.
- Management-assistant scope checks are server-side and happen before bounded retrieval. Portfolio access requires an active `is_admin` user and a configured allowlist entry; `is_admin` alone is not the portfolio grant.
- Management assistant is read-only by design. Automated tests verify no business writes are performed by its investigation path; recommendations do not approve or execute work.
- Citations are checked for project/source membership and exact source text. Exact matching is not semantic entailment.
- No shared Neon application records were modified during database verification.

## Not covered

No external target was tested. No destructive exploit attempts, full endpoint fuzzing, third-party account actions, or production penetration testing were performed. Do not interpret the report as a security assurance or compliance claim.

See [TEST_INVENTORY.md](./TEST_INVENTORY.md) for the application boundaries and [RELEASE_READINESS_REPORT.md](./RELEASE_READINESS_REPORT.md) for the release impact.
