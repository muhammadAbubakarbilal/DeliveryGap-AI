# Implementation Roadmap

## Guiding principles

- Preserve the existing FastAPI + Next.js + PostgreSQL architecture where practical.
- Prioritize a working, understandable AI-powered MVP before expanding into agency operating system features.
- Keep AI quality visible, measured, and reviewable.
- Introduce secure tenancy before commercial release.
- Keep local Windows development feasible without Docker.

## Phase 0 — Stabilize the current foundation

Status: this phase is partly complete but not fully validated.

2026-10-26 follow-up: recovered the corrupted extraction component, corrected the
evaluation test double's continuation-callback contract, and repaired the retrieval
table's TypeScript narrowing. Backend: 116 passed, 8 skipped. Frontend typecheck
lint, and production build pass; the focused scope browser suite passes all 10 tests.
Infrastructure skips and a browser hydration warning remain explicit acceptance
limits; see [current verification](./CLIENT_WORKING_GUIDE.md#current-verification-and-boundaries).

Goals:

- repair the malformed [apps/web/src/components/requirement-extraction.tsx](../apps/web/src/components/requirement-extraction.tsx)
- fix the failing evaluation worker path in [apps/api/tests/test_evaluation_jobs.py](../apps/api/tests/test_evaluation_jobs.py)
- restore a passing frontend build and backend regression suite

Deliverables:

- green frontend compilation and lint/typecheck
- green backend evaluation worker test
- documented evidence of what is verified vs. synthetic-only

Acceptance criteria:

- `pytest -q` passes for the expected suite
- `pnpm typecheck`, `pnpm lint`, and `pnpm build` pass
- no broken parsing or invalid source files remain

## Phase 1 — Secure multi-tenant foundation

Goals:

- add agency/workspace abstraction above project-level workflows
- create tenant-aware permission rules and data isolation boundaries
- define role models for agency lead, client reviewer, admin, and support

Key files to extend:

- [apps/api/app/models.py](../apps/api/app/models.py)
- [apps/api/app/security.py](../apps/api/app/security.py)
- [apps/api/app/routes.py](../apps/api/app/routes.py)
- [apps/web/src/app/(workspace)/projects/page.tsx](../apps/web/src/app/(workspace)/projects/page.tsx)

Acceptance criteria:

- no cross-tenant access by project ID alone
- all reads and writes are tenant-aware
- agency/client workspace navigation is distinct and understandable

## Phase 2 — Productized agency workflow

Goals:

- add client-facing project records, agency-managed project portfolios, and structured approvals
- provide a clearer readiness model for project health and evidence gaps
- create a client-safe summary view without exposing raw internal tooling details

Acceptance criteria:

- agency owner and client reviewer roles use different but intentional views
- review decisions remain traceable and evidence-backed
- the project flow remains understandable without product-team jargon

## Phase 3 — AI observability and quality gates

Goals:

- add quality dashboards and benchmark retention
- make provider usage, prompt versioning, and metrics visible
- add controlled benchmark review before model changes are accepted

Key files to extend:

- [apps/api/app/domains/evaluation/evaluation_service.py](../apps/api/app/domains/evaluation/evaluation_service.py)
- [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py)
- [docs/evaluation.md](./evaluation.md)

Acceptance criteria:

- every AI run tracks provider/model/version metadata
- benchmark results are separated from marketing claims
- release quality gates require human-reviewed labels or held-out data

## Phase 4 — Delivery and client approval workflows

Goals:

- add external client approval states
- surface evidence gaps and missing validation in an accessible way
- integrate change decisions with project artifacts and traceability

Acceptance criteria:

- a client reviewer can review findings without direct project admin privileges
- decisions are independently auditable
- evidence coverage is visible at a glance

## Phase 5 — SaaS operations

Goals:

- billing, entitlement, quotas, and usage tracking
- support/admin tooling and audit retention
- release runbook and production operations maturity

Acceptance criteria:

- usage is measured and attributed to a tenant or agency
- billing logic is not coupled to ad hoc project access
- release playbooks are explicit and repeatable

## Database migration strategy

- Add tenant tables before changing project ownership logic.
- Keep project_id as the dominant internal unit until the tenant layer is stable.
- Use additive migrations for scope changes and preserve historical audit data.
- Treat requirement and evidence relationships as append-only records that remain traceable over time.

## Testing and acceptance strategy

Required checks:

- backend unit and integration tests
- PostgreSQL-backed migration checks when available
- model/evaluation benchmark checks restricted to synthetic or held-out data
- frontend typecheck/lint/build validation
- browser flow coverage for key user journeys

Required acceptance gates:

- no unverified live-AI claims in release notes
- no multi-tenant access leaks
- no production-facing workflow with undocumented data boundaries

## Best first implementation move

The most practical next move is not a broad SaaS rewrite. It is:

1. stabilize the current repo
2. add a formal agency/workspace tenant layer
3. clear the broken frontend and evaluation job issues
4. then add client-facing approval and usage controls on top of the working project workflow

That preserves the product’s actual strengths while bringing it closer to the SaaS vision without discarding the codebase that already works.
