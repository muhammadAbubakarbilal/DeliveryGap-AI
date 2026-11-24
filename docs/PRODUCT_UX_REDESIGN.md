# DeliveryGap AI Product UX Redesign

Date: 2026-11-23

## 1. Product position

DeliveryGap AI is not a task manager, Jira replacement, document repository, or general portfolio
dashboard. It sits between approved project scope and delivery evidence:

1. A project manager records the agreed promise.
2. DeliveryGap compares later changes with that promise.
3. Jira and delivery evidence remain supporting sources.
4. Human reviewers decide what a change means.
5. DeliveryGap reports scope changes, evidence gaps, and delivery risk.

Google Drive supplies approved source documents. Jira supplies delivery evidence through an
administrator-controlled integration. DeliveryGap does not create or change Jira tasks.

## 2. Primary users

| Actor | Main outcome | Primary next question |
|---|---|---|
| Project or delivery manager | Keep the agreed scope, decisions, and delivery evidence coherent | What needs my decision now? |
| Super Admin | Configure accounts and authorize external sources | Is this project using only the sources we approved? |
| Team member | Contribute sources, requirements, requests, and evidence | What is expected of me next? |
| Reviewer | Inspect decisions and reports without changing scope | What evidence supports this status? |
| Executive | Read current risk and frozen reports | What changed, and what decision or action is required? |

## 3. Competitor comparison

The following conclusions use official public documentation. Product interfaces were not copied.

| Product | Strong onboarding/navigation pattern | Relevant pattern for DeliveryGap |
|---|---|---|
| Jama Connect | Project and item hierarchy, dedicated Review Center, project dashboards | Keep project context visible and separate pending reviews from artifact detail |
| Modern Requirements4DevOps | Inherited Azure DevOps access, Smart Docs, formal reviewer/approver roles, baselines, heatmap traceability | Use clear reviewer versus approver language and a simple coverage view |
| IBM DOORS Next | Project/component/module hierarchy, saved views, baselines, graphical and tabular traceability | Use persistent project/baseline context and hide setup complexity until needed |
| Linear | Personal inbox, project source-of-truth page, milestones, compact project views, drill-down dashboards | Lead with one next action and link every summary to underlying work |
| ClickUp | Opinionated starting views with progressive customization, personal task entry point | Avoid exposing every view/configuration in initial onboarding |
| Aha! Roadmaps | Strategic intent connected to features, releases, and plans | Keep the agreed promise visible while drilling into requirements and changes |

Common useful patterns:

- A small primary navigation with a personal queue.
- Project context that remains visible.
- One main artifact page plus alternate views.
- Explicit reviewer/approver roles.
- Clear status summaries with drill-down to evidence.
- Templates or presets to avoid repeated setup.
- AI embedded beside the work it affects, with draft and approval states.

## 4. Complete existing journey

The existing backend supports a vertical workflow:

1. Project and role setup.
2. Project-owned documents or Super Admin-assigned Jira/Drive sources.
3. Parsing and requirement extraction.
4. Draft requirement review and approval.
5. Baseline publication.
6. Change request analysis and finding decisions.
7. Evidence import/linking and traceability.
8. Risk and recovery review.
9. Frozen executive/report snapshots and downloads.
10. Session, role, and source-authority enforcement.

The redesign must expose this journey as a guided process, not duplicate it in cards or menu groups.

## 5. Target information hierarchy

### Workspace home

One heading, one primary action, one pending-decision queue, recent changes. No unrelated metric
grid.

The home answers:

- “What is waiting for me?”
- “Which project needs action?”
- “What changed recently?”

### Project overview

The project header shows project name and lifecycle only.

Below it:

1. The recommended next action.
2. A three-column project state:
   - Agreed scope
   - Delivery evidence
   - Open risks
3. A short pending-decision list.
4. A compact six-stage journey.
5. Advanced/project tools in a disclosure.

No completion percentage should be presented as project health.

### Sources

The user sees one clear choice:

- Upload a project-owned source.
- Use approved external sources assigned by a Super Admin.

Status language uses readable states: Ready, Processing, Needs attention, Not assigned.

### Scope and requirements

Business language is preferred:

- Requirement
- Approved
- Needs review
- Rejected
- Confirm agreed scope
- Agreed scope version

Avoid generic technical language such as “finding,” “retrieval,” “span,” or “baseline” except where a
definition can remain visible near the action.

### Change review

Every proposed change presents:

- What changed.
- Which agreed requirement it affects.
- Why the system suggested it.
- Supporting source passages.
- User decision: Accept, Not a scope change, Needs clarification.

AI suggestions are drafts. No AI output approves scope or executes work.

### Evidence and delivery

The primary view answers:

- Which promised requirements have accepted delivery evidence.
- Which evidence is missing or stale.
- Which delivery risks are open.
- What task, test, or artifact should be reviewed next.

Jira remains task/execution tooling. DeliveryGap is the review and decision surface.

### Reports

Reports are saved project snapshots. The user chooses what to share, reviews the snapshot, freezes
it, and downloads it.

## 6. Terminology decisions

| Existing/internal term | User-facing language |
|---|---|
| Baseline | Agreed scope |
| Finding | Change proposal |
| Traceability | Evidence coverage |
| Retrieval candidates | Supporting passages |
| External AI consent | AI suggestions |
| Operation | Background update |
| Partial/queued/running | Processing |
| Stale link | Evidence changed |
| Missing evidence | Not yet reviewed |

Internal API terms may remain in code and audit views.

## 7. Screen-by-screen redesign

### Login and reset

- Explain the product before credentials.
- Keep a single sign-in form.
- Account request and password reset remain secondary.
- No provider selection or technical status.

### Projects

- Create project is the single primary action.
- Project cards show name, last meaningful status, owner, and pending decisions.
- Remove unnecessary card metadata.
- Use lifecycle tabs: Active, Completed, Archived.
- New-project setup asks only name and purpose.

### Project creation

- Step 1: name and purpose.
- Step 2: add the first source or invite the team.
- Step 3: show the next responsible action.
- Do not force AI consent or integration setup.

### Workspace home

- Show a focused pending decisions section.
- Show the latest project state.
- Keep executive/portfolio views optional and filtered.

### Project overview

- Replace dense metrics and repeated checklists with:
  - one recommended action
  - scope/evidence/risk summary
  - pending decisions
  - compact progress guide
- Put assigned source details behind “Project setup.”
- Put advanced tools behind “More tools.”

### Sources

- Separate manual/project sources from externally assigned sources.
- Explain administrator control.
- Show exact status and next action.
- Never offer regular members a browse or sync action they cannot perform.

### Requirements

- Default to grouped views: Needs review, Approved, Needs revision.
- Keep the requirement title, status, source, and decision visible.
- Open detailed evidence in a side panel or dedicated detail view.
- Keep approval decisions explicit and reversible until baseline publication.

### Changes

- Default to pending proposals.
- Show affected requirement and source side-by-side.
- A proposal must not imply scope has changed.
- Confirm/dismiss decisions require a plain-language explanation.

### Delivery and evidence

- Separate evidence coverage, delivery comparison, risk, and reports.
- Use filters and tables progressively.
- Do not present missing evidence as proof of missing delivery.

### Recovery

- Present one recommendation at a time.
- Separate recommend, approve, and execute.
- Never imply an external task was created before execution succeeds.
- Keep a visible approval history.

### Reports

- Require no report configuration on first use.
- Provide one default snapshot.
- Show preview and export in sequence.
- Preserve frozen snapshots.

### Settings and administration

- Separate Workspace access, Project access, Sources, and AI usage.
- Super Admin source administration remains project-scoped.
- Confirm destructive or authorization changes.

## 8. Implementation sequence

### Stage A: First-run and home

- Rewrite workspace home around pending decisions.
- Add project setup checklist.
- Clarify project creation confirmation.

### Stage B: Project overview

- Consolidate current project progress into a visible status summary.
- Limit overview to three business outcomes.
- Move assigned sources and raw operation history into a setup/details disclosure.

### Stage C: Agreement and changes

- Add plain-language status names and section tabs.
- Keep citation evidence adjacent to the decision.
- Improve empty/prerequisite states.

### Stage D: Delivery and reports

- Add a single delivery summary.
- Move risks and coverage into clear action queues.
- Improve report preview and frozen/export states.

### Stage E: Administration

- Add setup-oriented source and access explanations.
- Keep existing role controls and server guards.

## 9. Acceptance journeys

### First-time project manager

1. Understands the purpose from Home/Projects copy.
2. Creates a project by entering name and purpose.
3. Selects the guided next step.
4. Adds or waits for sources.
5. Reviews only pending requirements.
6. Confirms the agreed scope.
7. Reviews a change and understands supporting evidence.
8. Reviews delivery evidence and open risk.
9. Generates a shareable report.

### Super Admin

1. Adds users.
2. Opens the project.
3. Connects an approved account.
4. Assigns Jira project or Drive documents.
5. Confirms the assignment and synchronization status.
6. Team members see only assigned sources.

### Executive

1. Opens Projects or a report.
2. Sees agreed scope, changes, evidence gaps, and risk.
3. Opens exact evidence rather than technical retrieval detail.
4. Downloads a frozen report.

## 10. Verification criteria

- One observable recommended next step on every project state.
- Pending decisions are visible before summary counts.
- Every AI label explains that output is a proposal.
- Every prerequisite state explains who can act and what happens next.
- No ordinary member can see or use an unauthorized source-browse/sync control.
- Mobile views use the same mental model and order.
- Tests include role, loading, empty, failure, cancel, and retry states.
- Human usability judgment is recorded separately from automated pass counts.

## 11. Implemented redesign status

### Delivered

- Workspace Home now leads with decisions and follow-ups.
- Executive/portfolio Home reduces the default dashboard to four relevant signals and progressive
  filters/project detail.
- Projects is the primary project discovery and setup surface.
- Project creation is explained as a small guided start: sources, agreed scope, changes/evidence.
- Project Overview now leads with one recommended next action.
- Project status is limited to agreed scope, delivery evidence, and delivery risk.
- Assigned source and connection detail moved behind a clear disclosure.
- Primary project navigation uses business language:
  Overview, Sources, Agreed scope, Change reviews, Delivery, Reports.
- Advanced project tools remain behind a progressive disclosure.
- Requirements, change review, and delivery screens use outcome-oriented headings.
- A realistic first-time project-manager Playwright journey was added.
- Desktop and mobile redesign screenshots were captured.

### Before and after

| Area | Before | After |
|---|---|---|
| Workspace Home | Large metric grid and deadline section competed for attention | Pending decisions and follow-ups come first; deadlines and activity follow |
| Portfolio Home | Twelve metrics, exposed filters, and large project health tables | Five essential signals, collapsed filters, collapsed project list, clear follow-ups |
| Projects | General card grid plus an introductory technical workflow | Short purpose statement plus a three-step project start pattern |
| Project Overview | Five technical cards, source details, checklist, history, and optional tools | One next action, three business status summaries, progressive source detail |
| Project navigation | Six technical stage labels plus a large advanced tool menu | Familiar business labels and a separate “More project tools” disclosure |
| Change review | “Change analysis” and repeated technical prerequisite language | “How did the request change the agreement?” with proposal-first review |
| Scope | Requirements/baseline terminology in primary headings | “Requirements and agreement”, “Agreed scope”, and a plain confirmation model |
| Delivery | Delivery evidence/traceability terminology first | Evidence and delivery, with traceability as a supporting detail |
| AI | Advanced model/operation concepts presented close to normal workflow | AI remains optional, with proposal and human-review language |

### Redesigned screen captures

- [Projects desktop](./ux-redesign/screenshots/projects-desktop.png)
- [Projects mobile](./ux-redesign/screenshots/projects-mobile.png)
- [Workspace Home desktop](./ux-redesign/screenshots/home-desktop.png)
- [Project Overview desktop](./ux-redesign/screenshots/project-overview-desktop.png)

### Changed modules

- [workspace-overview.tsx](../apps/web/src/components/workspace-overview.tsx)
- [management-dashboard.tsx](../apps/web/src/components/management-dashboard.tsx)
- [shell.tsx](../apps/web/src/components/shell.tsx)
- [project-progress.tsx](../apps/web/src/components/project-progress.tsx)
- [project-navigation.tsx](../apps/web/src/components/project-navigation.tsx)
- [Projects page](../apps/web/src/app/(workspace)/projects/page.tsx)
- [Project overview page](../apps/web/src/app/(workspace)/projects/[id]/page.tsx)
- [analysis-workspace.tsx](../apps/web/src/components/analysis-workspace.tsx)
- [evidence-workspace.tsx](../apps/web/src/components/evidence-workspace.tsx)
- [requirements-workspace.tsx](../apps/web/src/components/requirements-workspace.tsx)
- [globals.css](../apps/web/src/app/globals.css)
- [first-time-user.spec.ts](../apps/web/tests/first-time-user.spec.ts)
- [ux-redesign-screenshots.spec.ts](../apps/web/tests/ux-redesign-screenshots.spec.ts)

### Verification

| Check | Result |
|---|---|
| Backend pytest suite | 331 passed, 13 skipped |
| Frontend typecheck | Passed |
| Frontend ESLint | Passed |
| Production build | Passed |
| Full Chromium suite | 73 passed, 0 failed |
| New first-time project-manager journey | Passed |
| Desktop project, Home, and project overview screenshots | Captured |
| Mobile project screenshot | Captured |

The browser suite uses the disposable smoke API and synthetic/mocked integrations. It does not prove
live Neon/PostgreSQL, Redis/RQ, S3/MinIO, Jira, Google Drive, or live AI-provider behavior.

## 12. Remaining usability problems

- First-time external source assignment still depends on a Super Admin; this is an intentional
  authorization rule, but onboarding should eventually invite the Super Admin and show the waiting state.
- Project setup, evidence review, and recovery are spread across several purpose-built screens.
  The main workflow is now clearer, but an additional setup wizard could further reduce navigation.
- The portfolio dashboard retains a detailed task table and workload table because it serves executives
  and administrators. They remain secondary but can still feel dense on small screens.
- Advanced AI, evaluation, and technical operation views are intentionally hidden from normal project
  routes but still need more plain-language summaries for operational users.
- Reports and evidence remain two closely related destination patterns; a future UX pass may combine
  them into “Delivery review” with saved reports as a subview.
- No in-person usability study or accessibility certification has been performed. Automated tests prove
  behavior and layout, not that a first-time manager understands every domain concept immediately.
