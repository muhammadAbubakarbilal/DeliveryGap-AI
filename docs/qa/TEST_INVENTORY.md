# Test inventory

**Assessment date:** 2026-11-03
**Repository:** DeliveryGap AI
**Scope:** Implemented application behavior only; this is not a claim that every control or route was exhaustively tested.

## Architecture and test surfaces

| Surface | Inventory | Evidence/status |
|---|---|---|
| Backend | FastAPI, SQLAlchemy, Alembic, async operations and workers | 45 Python test modules; **PASS** for the recorded 222-test backend run, with 13 skips. A current rerun is recorded in [FUNCTIONAL_TEST_REPORT.md](./FUNCTIONAL_TEST_REPORT.md). |
| Browser | Next.js App Router, Chromium Playwright | 11 spec files; final full run **52/52 passed**. See [FUNCTIONAL_TEST_REPORT.md](./FUNCTIONAL_TEST_REPORT.md). Firefox/WebKit: **NOT TESTED**. |
| HTTP contract | FastAPI OpenAPI and generated web types | 102 runtime paths matched the checked-in OpenAPI export in the recorded comparison: **PASS**. |
| UI routes | 28 Next.js routes were inventoried | Route presence was mapped, not every route/control interaction: **NOT TESTED** comprehensively. |
| AI evaluation | Evaluation Lab, saved runs, replay, AI Inspector | Synthetic fixture and saved-run checks; no claim of human-reviewed quality. Details in [AI_VALIDATION_REPORT.md](./AI_VALIDATION_REPORT.md). |
| Database | SQLite automated tests; isolated Neon PostgreSQL migration schema | Migration upgrade/downgrade/re-upgrade through 0040 passed in an isolated schema. Shared public revision unchanged. |

## Implemented feature and test mapping

| Feature area | Primary evidence | Coverage status |
|---|---|---|
| Authentication, sessions, users, project roles | `test_foundation.py`, `test_password_accounts.py`, `login.spec.ts`, role-focused API tests | **PASS** for exercised cases; expiration/revocation edge matrix not exhaustive |
| Projects, members, plans, tasks | `test_planning.py`, `test_workspace.py`, `agency.spec.ts`, `ai-workflows.spec.ts` | **PASS** for backend suite; browser rerun tracked |
| Sources, uploads, extraction, requirements, baselines | `test_sources.py`, `test_extraction.py`, `test_requirements.py`, `test_requirement_quality.py`, browser specs | **PASS** for automated backend cases; external S3 unavailable/not verified end-to-end |
| Change analysis, classification, citations | `test_analysis.py`, `test_grounded_analysis.py`, `test_scope_integrity.py`, `scope.spec.ts` | **PASS** for saved/demo behavior; live-provider quality **NOT TESTED** |
| Evidence and delivery intelligence | `test_evidence.py`, `test_evidence_discovery.py`, `test_delivery_intelligence.py`, corresponding browser specs | Automated cases run; full human review of findings **NOT TESTED** |
| Risks, scenarios, recovery | `test_risks.py`, `test_scenarios.py`, `test_recovery.py`, `recovery.spec.ts` | Automated and simulated-provider checks; live provider behavior **NOT TESTED** |
| Project assistant and Inspector | `test_assistant.py`, `test_inspector.py`, project workflow browser scenarios | Mock/synthetic and saved traces; no live-provider call |
| Portfolio management assistant | `test_management_assistant.py`, portfolio browser journey | Authorization, bounds, actor isolation and read-only tests exist; Neon provider calls not performed |
| Evaluation Lab and blind review | `test_evaluation.py`, `test_evaluation_annotations.py`, `test_evaluation_jobs.py`, browser journey | Synthetic workflow tested; real independent reviewers **NOT TESTED** |
| Reports and exports | `test_executive_reports.py`, browser workflow | Automated coverage; no large-scale export/load validation |
| GitHub integration | `test_github.py` | Mocked adapter tests; external account operations **NOT TESTED** |
| Operations, retries, idempotency | `test_operations.py`, `test_project_idempotency.py`, Playwright retry scenarios | Automated checks; isolated Neon round-trip does not establish production concurrency capacity |

## Route inventory

The production build emitted these 28 application routes and one generated not-found route:

`/`, `/login`, `/dashboard`, `/projects`, `/projects/[id]`, `/projects/[id]/activity`, `/projects/[id]/ai-inspector`, `/projects/[id]/analysis`, `/projects/[id]/approvals`, `/projects/[id]/assistant`, `/projects/[id]/delivery-intelligence`, `/projects/[id]/documents`, `/projects/[id]/documents/[documentId]`, `/projects/[id]/evaluation-lab`, `/projects/[id]/evidence`, `/projects/[id]/github`, `/projects/[id]/recovery`, `/projects/[id]/requirements`, `/projects/[id]/risks`, `/projects/[id]/scenarios`, `/projects/[id]/tasks`, `/management-assistant`, `/approvals`, `/reports`, `/clients`, `/settings`, `/admin/users`, `/_not-found`.

Route generation is **PASS**; this list does not imply each page or every interaction received end-to-end testing.

## High-value interaction inventory

| Controls/workflow | Tests mapped | Status |
|---|---|---|
| Sign-in, sign-out, protected navigation | `login.spec.ts`, `test_foundation.py` | **PASS** for tested paths |
| Create project/client; member roles; plan and task fields; stale revisions | `agency.spec.ts`, `ai-workflows.spec.ts`, planning/workspace tests | **PASS** in the full Chromium suite |
| Upload source, extract drafts, approve requirements, publish baselines | `ai-workflows.spec.ts`, source/requirement/extraction tests | **PASS** for tested paths |
| Queue analysis, inspect retrieval evidence, classify/review, retry failure | `scope.spec.ts`, `ai-workflows.spec.ts`, analysis/operation tests | **PASS** in the full Chromium suite; retry assertions target the exact operation and key |
| Evidence link, risk review, recovery decision/execution, scenario run | Feature-specific Playwright specs and backend modules | **PARTIAL**; not every control/role combination exercised |
| Evaluation dataset creation, independent labels, relevance attestations, freeze, blinded annotation, snapshot | `ai-workflows.spec.ts`, evaluation tests | **PASS** for covered synthetic flows; real reviewer independence **NOT TESTED** |
| Portfolio scope selection, query, history and Inspector | Management-assistant tests and browser journey | **PARTIAL**; provider-backed operation not tested |
| Report preview/export and GitHub connection | Report/GitHub tests and browser journey | **PARTIAL**; external accounts and broad data-volume behavior not tested |
| Keyboard, focus, mobile menu, contrast, screen-reader controls | No dedicated complete suite | **NOT TESTED** |

## Roles and boundaries

The test fixtures define an active administrator, lead, member, reviewer and outsider. A separate portfolio-assistant allowlist is required in addition to the workspace `is_admin` flag. Project authorization and selected project scopes have focused API coverage. The complete Cartesian product of every role × endpoint × operation is **NOT TESTED**.

## Explicitly outside current implementation or not evidenced

- Organization/tenant hierarchy, subscription billing and payment processing: **NOT APPLICABLE — NOT IMPLEMENTED** in the inspected product.
- MFA and email verification: **NOT TESTED / NOT EVIDENCED**; not assumed to exist.
- Cross-browser execution, meaningful performance/load measurements, backup restoration and complete WCAG conformance: **NOT TESTED**.
- Live external model quality and actual independent human evaluation: **NOT TESTED**.

## Evidence references

Commands and counts are listed in [FUNCTIONAL_TEST_REPORT.md](./FUNCTIONAL_TEST_REPORT.md). Historical AI measurements are distinguished from current QA in [AI_VALIDATION_REPORT.md](./AI_VALIDATION_REPORT.md). Release decisions and unresolved blockers are summarized in [RELEASE_READINESS_REPORT.md](./RELEASE_READINESS_REPORT.md).
