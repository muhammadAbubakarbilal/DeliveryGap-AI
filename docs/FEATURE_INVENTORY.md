# Feature Inventory

## Overview

This inventory is based on the actual code and workflow implemented in the repository. It distinguishes between functionality that is present, functionality that is present but not yet validated end-to-end, and features that are absent or not yet modeled for the SaaS direction.

## Verified and implemented features

### Authentication and access

- Email/password auth with hashed sessions and CSRF validation in [apps/api/app/routes.py](../apps/api/app/routes.py) and [apps/api/app/security.py](../apps/api/app/security.py)
- Admin user management and project membership gating
- Project-specific reader/writer roles (lead, member, reviewer) enforced in database access logic

### Project management

- Project creation, listing, paging, and search in [apps/api/app/routes.py](../apps/api/app/routes.py)
- Project workspace screen with tabs and workflow navigation in [apps/web/src/app/(workspace)/projects/[id]/page.tsx](../apps/web/src/app/(workspace)/projects/[id]/page.tsx)
- Project status and revision tracking in [apps/api/app/models.py](../apps/api/app/models.py)

### Source documents and parsing

- Document and document-version models in [apps/api/app/domains/sources/source_models.py](../apps/api/app/domains/sources/source_models.py)
- Source upload, validation, deduplication, storage, and parse job creation in [apps/api/app/domains/sources/source_service.py](../apps/api/app/domains/sources/source_service.py)
- Document route layer in [apps/api/app/domains/sources/source_routes.py](../apps/api/app/domains/sources/source_routes.py)
- Source workspace UI in [apps/web/src/components/source-workspace.tsx](../apps/web/src/components/source-workspace.tsx)

### Requirements and baselines

- Requirement versioning, approval/rejection, and baseline publication in [apps/api/app/requirement_models.py](../apps/api/app/requirement_models.py) and [apps/api/app/domains/requirements/requirement_service.py](../apps/api/app/domains/requirements/requirement_service.py)
- Baseline lifecycle and selection UI in [apps/web/src/components/requirements-workspace.tsx](../apps/web/src/components/requirements-workspace.tsx)
- Immutable requirement lineage and review events

### Change analysis and findings

- Baseline-aware request decomposition, BM25 retrieval, semantic retrieval, RRF fusion, and citation validation in [apps/api/app/grounded_analysis.py](../apps/api/app/grounded_analysis.py)
- Analysis job queueing and result persistence in [apps/api/app/domains/analysis/analysis_service.py](../apps/api/app/domains/analysis/analysis_service.py)
- Findings review flow and statuses in [apps/api/app/analysis_models.py](../apps/api/app/analysis_models.py)
- Analysis workspace UI in [apps/web/src/components/analysis-workspace.tsx](../apps/web/src/components/analysis-workspace.tsx)

### Evidence and traceability

- Delivery artifact and artifact-link tables in [apps/api/app/evidence_models.py](../apps/api/app/evidence_models.py)
- Artifact creation, link approval, and evidence upload/export service in [apps/api/app/domains/evidence/evidence_service.py](../apps/api/app/domains/evidence/evidence_service.py)
- Evidence workflow UI and traceability screens in [apps/web/src/components/evidence-workspace.tsx](../apps/web/src/components/evidence-workspace.tsx)

### AI evaluation

- Synthetic evaluation runner in [apps/api/app/domains/evaluation/evaluation_service.py](../apps/api/app/domains/evaluation/evaluation_service.py)
- Fixture-driven evaluation config in [datasets/eval/shopflow-v1.json](../datasets/eval/shopflow-v1.json)
- Evaluation API in [apps/api/app/domains/evaluation/evaluation_routes.py](../apps/api/app/domains/evaluation/evaluation_routes.py)

### Operations and jobs

- Durable operation queueing, retries, and leases in [apps/api/app/operation_models.py](../apps/api/app/operation_models.py), [apps/api/app/operation_service.py](../apps/api/app/operation_service.py), and [apps/api/app/jobs/operation_jobs.py](../apps/api/app/jobs/operation_jobs.py)
- Upload, extraction, analysis, evaluation, import, and report jobs all route through the same durable operation model

### Local demo support

- Neon-backed Compose setup in [README.md](../README.md); the former SQLite launcher at [scripts/start-local.ps1](../scripts/start-local.ps1) is retired
- Seed data and demo walkthrough scripts for local validation

## Partially implemented or unverified features

- Real provider-backed AI inference quality remains unverified in this environment.
- Database verification beyond the SQLite-backed local tests is incomplete.
- Hosted object-storage and Redis failure-recovery checks are documented as separate acceptance gates rather than proven in this repo state.
- The app supports a single active project workspace model but not agency/client segmentation or tenant boundary controls.

## Missing or not yet modeled for the SaaS direction

- Agency workspace, client workspace, and organization membership abstraction
- Role matrix for agency lead, client stakeholder, reviewer, billing admin, and support/admin separation
- SaaS billing, quotas, plan enforcement, and invoice logic
- Client portal or external review workflow with domain-level access models
- AI usage observability, per-tenant attribution, and cost tracking
- Enterprise identity and SSO integration

## Mocked / fixture-only behavior

- The evaluation flow is fixture-driven and explicitly warns that synthetic data does not prove live model quality.
- The application includes a synthetic evaluation dataset and is designed to compare model behaviors without claiming product-level correctness.
- Some workflows are designed to run in a developer demo environment and may not reflect real-world production conditions.

## Broken / disconnected features

- The frontend file [apps/web/src/components/requirement-extraction.tsx](../apps/web/src/components/requirement-extraction.tsx) is malformed and blocks compile validation.
- One evaluation worker test fails, suggesting a discrepancy between persisted operation state and the expected completion of the queue job.
- Some product features are implemented fairly completely in backend code but not yet connected to a clean SaaS-facing experience or tenant model.

## Feature completeness by lifecycle stage

### Foundation complete

- authentication
- project membership
- source upload and parsing
- requirements and baselines
- findings and decisions
- evidence links and report generation

### Near-complete but not release-proof

- AI evaluation workflow
- durable operation reliability
- provider abstraction

### Not yet in scope for the current repo shape

- multi-tenancy
- billing and entitlement
- agency/client relationship management
- portal-based external collaboration
- enterprise operations and multi-region production readiness
