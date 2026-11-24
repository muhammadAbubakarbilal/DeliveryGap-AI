# SaaS Gap Analysis

## Goal

Compare the current repo against the product vision of an AI-native multi-tenant SaaS for agencies and client delivery review.

## Gap analysis table

| Feature area | Existing implementation | Required change | Dependencies | Risk | Priority | Estimated effort |
|---|---|---|---|---|---|---|
| SaaS identity and multi-tenancy | Basic user, project, and membership model exists; no organization or agency abstraction | Introduce agency/client/workspace tenancy model, tenant scoping, and isolation policy | Auth model, project ownership, DB schema, access checks | High | P0 | Medium-Large |
| Agency and client management | Project-level members exist; no agency/client hierarchy | Add agency entity, client entities, workspace assignments, user roles, invite flow | Auth, RBAC, tenant schema, UI | High | P0 | Medium-Large |
| Document intelligence | Source upload, parsing, chunking, and versioning exist | Add tenant-scoped storage policy, source provenance, and richer document ingestion workflows | Source models, storage, workers, UI | Medium | P1 | Medium |
| Requirements and baselines | Requirement lifecycle and baselines are implemented | Add agency/client visibility, higher-level requirement portfolios, and cross-project comparison | Requirement schema, workload UI | Medium | P0 | Medium |
| AI change intelligence | BM25 + vector retrieval + hybrid analysis exists | Add tenant-scoped evaluation, model registry, versioned prompts, and quality scoring | AI gateway, evaluation pipeline, observability | High | P0 | Medium-Large |
| Client request and approval workflows | Request analysis exists, but not client-facing governance | Add external reviewer model, approvals, client portal, comments, and decision traceability | Auth, project workflow, UI | High | P0 | Large |
| Delivery traceability | Artifact and link models exist | Add richer KPI/trust views, workflow coverage, and client-safe evidence summaries | Evidence schema, reporting UI | Medium | P1 | Medium |
| AI observability and evaluation | Synthetic evaluation scaffold exists | Add real metrics dashboards, benchmark retention, and provider-specific audit trails | Evaluation jobs, observability stack | High | P0 | Medium |
| Integrations | Generic operation model and import capability exist | Add OAuth/configured integrations for GitHub, Jira, and external document systems | API integration layer, secrets, RBAC | Medium | P1 | Medium-Large |
| Billing and usage | None | Add plan/usage tracking, quotas, invoices, entitlements, and admin controls | Billing provider, tenant model, usage instrumentation | Critical | P0 | Large |
| Security and operational readiness | Good access checks exist for project scope, but not multi-tenant security boundary | Add tenant isolation, session audit, escalation controls, SSO, audit event retention | Auth, security policy, ops | Critical | P0 | Large |

## Feature maturity assessment

### Already present

- project and user membership model
- document pipeline and versioning
- requirement and baseline workflow
- grounded findings and evidence model
- durable operation worker architecture

### Not present or not yet reliable enough for SaaS

- agency and client account hierarchy
- multi-tenant data isolation at the service and UI layer
- billing and entitlements
- external client portal and approval flows
- AI usage accounting and cost reporting
- enterprise access and audit controls

## Recommendations

1. Treat the current repo as a strong internal project-review foundation, not as a SaaS platform yet.
2. Add the tenant model before commercial features or billing.
3. Reuse the existing project workflow rather than rewriting the domain model.
4. Build client-facing and agency-facing views as stratified access layers, not separate codebases.
5. Keep the existing AI stack but add controllable quality and observability gates before broad rollout.

## Risk summary

The most serious risks are tenancy isolation, user role clarity, and cost/quality observability. Without those, the system can look functional in a demo but remain unsafe for real agency-scale use.
