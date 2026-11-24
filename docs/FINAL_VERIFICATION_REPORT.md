# Final Verification Report

## Current verification

## Technical acceptance review (2026-11-24)

The implementation was re-reviewed after the reported verification phase.

### Confirmed and fixed defects

- **Prompt-template isolation:** prompt templates were previously global and activation could affect templates outside the active project. The catalog now has a required `project_id`, project-scoped unique identity, foreign-key cascade, project-scoped seeding/listing, project-scoped activation and cross-project access tests.
- **Duplicate retrieval inflation:** retrieval references were not de-duplicated before Recall, Precision and nDCG calculations. Duplicate ranked references are now removed while preserving first-ranked order, with a focused duplicate-result test.
- **Migration/model consistency:** `0046` adds project-scoped prompt-template identity; `0047` adds recoverable project soft deletion. The configured development Neon database reports `0047 (head)`, and `alembic check` reports no model drift.

### Final local verification

- Backend: `python -m pytest -q -rs` -> **339 passed, 13 skipped, 0 failed** (31 warnings).
- Focused lifecycle/isolation and controlled AI error/citation tests -> **69 passed** (1 deprecation warning).
- Backend Ruff lint and format check -> **passed**, 238 Python files checked.
- Mypy -> **117 source files passed**.
- Frontend typecheck: `pnpm --filter @deliverygap/web typecheck` -> **passed**.
- Frontend lint: `pnpm --filter @deliverygap/web lint` -> **passed**.
- Production build: `pnpm --filter @deliverygap/web build` -> **passed**.
- Focused Playwright: **10 passed** against the isolated smoke API; these tests do not exercise Neon.

### Skipped test categories

- 13 backend tests remain skipped: 5 Linux PostgreSQL/Redis/MinIO infrastructure checks, 4 explicit live-AI opt-ins, 1 Windows symlink check, 1 pgvector opt-in, and 2 PostgreSQL concurrency checks requiring a separate `TEST_DATABASE_URL`.
- These skips are intentional environment gates, not removed assertions. No live Redis/RQ worker, S3 upload or permission-controlled round-trip, Jira/Drive OAuth or synchronization, live provider inference, or PostgreSQL concurrency result is claimed.

The authenticated read-only application checks returned HTTP 200 for project,
source, requirements, baseline, evidence, and report retrieval. The existing
demo source original passed the API integrity check and downloaded
successfully. No seed, migration, project, credential, or consent change was
made during this synchronization.
- Focused Ruff checks **passed**.

The broader verification completed:

- Backend: **333 passed, 13 skipped, 0 failed** across `apps/api/tests`.
- Focused AI/evaluation/prompt/inspector/migration: **52 passed, 1 skipped**.
- Playwright AI workflow suite: **33 passed**.
- Frontend production build: **passed**.
- Migration tests: **2 passed**.
- Focused migration/static checks: **passed**.

## Implemented and verified

- Hybrid BM25/vector/RRF ranking and rank diagnostics.
- Exact citation and requirement validation.
- Insufficient-evidence downgrade.
- Versioned evaluation datasets and frozen configuration.
- Recall, precision, MRR, nDCG, classification and citation report fields.
- Failed-case records.
- Sanitized operation trace/operation IDs and stage timing display.
- Live project-authorized RAG search with BM25, cosine, RRF, source chunk and exclusion provenance.
- Migration-backed prompt-template history with lead/admin management and SHA-256 identity.
- Project-scoped inspector and evaluation APIs.
- Existing human finding/recovery approval persistence.

## Mock or fixture-only

- Model structured outputs.
- Cancellation and provider-failure behavior.
- Some evaluation and UI workflows.
- GitHub HTTP integration.
- Synthetic live-provider acceptance.

## Real-service observations

Repository evidence documents isolated real-provider embedding and an HTTP-200 synthetic Gemini workflow with subsequent human decisions. Provider quota/availability failures and incomplete live extraction mean live success is not generalized.

## Explicit blockers

- Independent human-reviewed held-out quality labels.
- Redis/RQ lifecycle and restart verification.
- PostgreSQL full suite completion.
- Private object-storage application signed-request verification.
- Jira and Google Drive live authorization/test projects.
- Backup restore and deployment acceptance.
- Accessibility, performance, cross-browser and load gates.

## Showcase readiness

The repository is suitable for a controlled synthetic internship showcase and a bounded synthetic live-AI backend demonstration when all synthetic/live labels are explicit. It is not production-ready or suitable for a claim of measured real model quality.
