# UX and Product Audit

## Screen-by-screen assessment

### Projects listing

File: [apps/web/src/app/(workspace)/projects/page.tsx](../apps/web/src/app/(workspace)/projects/page.tsx)

- Why this screen exists: this is the landing point for project discovery and creation in a workspace.
- What is displayed: project cards, status badges, member counts, role labels, and page/search controls.
- Expected user action: create a project if you are an admin; browse or search existing projects; open a project workspace.
- After action: the user is taken into the project workflow.
- Connection to workflow: this is the entry point to source, requirement, analysis, evidence, and report work.
- Terminology: understandable and aligned with the product’s core workflow.
- Missing prerequisites: project creation requires admin rights; normal users depend on admin assignment.

### Project workspace overview

File: [apps/web/src/app/(workspace)/projects/[id]/page.tsx](../apps/web/src/app/(workspace)/projects/[id]/page.tsx)

- Why this screen exists: it explains the lifecycle architecture and gives a clear path from source to evidence-backed delivery.
- What is displayed: project summary, access details, workflow steps, AI consent notice, and navigation to sub-pages.
- Expected user action: select the next step and move through the workflow.
- After action: user enters the relevant section for documents, requirements, analysis, evidence, or settings.
- Connection to workflow: this is the product’s orchestration layer and a strong product narrative anchor.
- Terminology: mostly understandable; the term “external AI processing” is technical but acceptable.
- Missing prerequisites: some workflow steps require a baseline or AI consent; those dependencies are partly surfaced but not always enforced with context.

### Documents workspace

File: [apps/web/src/components/source-workspace.tsx](../apps/web/src/components/source-workspace.tsx)

- Why this screen exists: to ingest and manage project source material.
- What is displayed: upload state, document versions, manual text entry, parse status, and relationship to project sources.
- Expected user action: upload a new source or manually add text; inspect parsed content and status.
- After action: a parsing job is queued and the document moves into evaluation/inspection.
- Connection to workflow: it feeds requirements and downstream AI analysis.
- Terminology: clear with minor context dependence around “source document” vs. “document version.”
- Missing prerequisites: the user must understand which sources are valid inputs and which are still processing.

### Requirements workspace

File: [apps/web/src/components/requirements-workspace.tsx](../apps/web/src/components/requirements-workspace.tsx)

- Why this screen exists: turn source evidence into approved requirements and publish the agreed baseline.
- What is displayed: draft requirement cards, approval states, baseline list, and review/status signals.
- Expected user action: review, edit, approve, reject, or publish a baseline.
- After action: requirement versions become approved or rejected and can be used as reference scope.
- Connection to workflow: this section is the core business logic of the app and grounds the rest of the analysis.
- Terminology: practical and aligned with software delivery reviews.
- Missing prerequisites: some actions require a lead role and a valid requirement source; the app mostly signals this but it could be clearer.

### Analysis workspace

File: [apps/web/src/components/analysis-workspace.tsx](../apps/web/src/components/analysis-workspace.tsx)

- Why this screen exists: compare a new change request against the approved baseline and record findings.
- What is displayed: request input, retrieval findings, evidence, analysis result cards, and review decisions.
- Expected user action: paste text, run analysis, inspect citations, and confirm/dismiss a finding.
- After action: the system records a finding decision and the request is tied to a baseline-backed recommendation.
- Connection to workflow: this is the AI decision layer sitting between scope and delivery evidence.
- Terminology: strong, but “finding” and “proposed change” need consistent wording for less technical users.
- Missing prerequisites: requires project AI consent and a published baseline; if not available, the flow can appear stalled.

### Evidence and reports workspace

File: [apps/web/src/components/evidence-workspace.tsx](../apps/web/src/components/evidence-workspace.tsx)

- Why this screen exists: connect tasks, tests, and artifacts to requirements and show traceability coverage.
- What is displayed: artifacts, evidence links, report generation controls, and status metadata.
- Expected user action: add artifacts, decide whether links should be accepted or rejected, and export a report.
- After action: evidence becomes traceable and can be exported for review and handoff.
- Connection to workflow: this closes the loop from approved scope to delivery evidence.
- Terminology: mostly understandable, though “traceability matrix” is a specialist phrase that may be too narrow for a general agency audience.
- Missing prerequisites: requires a proper project flow and linked requirement evidence; without it the screen may look empty.

## Cross-cutting UX assessment

### Strengths

- The product has a coherent project lifecycle that matches the PRD.
- Navigation is structured by deliverable stages rather than generic system modules.
- The project workspace is a strong “single source of truth” product narrative.
- The application keeps the main workflow understandable for a technical user.

### Weaknesses

- The workflow is still optimized for a single project and single product team, not an agency operating model.
- Multi-role usage is not yet explained in a client-friendly way.
- Roles and permission states are not always articulated as a customer-facing mental model.
- Some screens feel more like internal review tools than SaaS-ready workflows for external stakeholders.
- Navigation and empty states are functional, but they are not yet designed for agency owners who need quick operational context.

## Overall product assessment

The current UX is workable and coherent for an internal project-review workflow. It is not yet a SaaS-grade agency product because it lacks multi-workspace identity, client-facing workflow context, role clarity for different stakeholders, and a clearer operating model for managing many projects and clients at the same time.

## Recommendations before SaaS expansion

1. Add a clear agency/client workspace layer above the project workflow.
2. Reframe terms like “finding,” “baseline,” and “traceability” for non-expert stakeholders.
3. Improve empty state messaging for prerequisites such as AI consent, baseline publication, and approval roles.
4. Add visible status messaging for background job failures and long-running tasks.
5. Separate internal project review flow from external client portal review flow.
