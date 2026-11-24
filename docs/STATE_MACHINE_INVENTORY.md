# Implicit state-machine inventory

Repository inspection: 2026-11-13. This is a static inventory, not a runtime verification or a refactor. It complements [UX verification](./UX_REFINEMENT_VERIFICATION.md).

Follow-up: [state-machine consistency verification](./STATE_MACHINE_CONSISTENCY.md) records reproduced defects, targeted corrections, intentional distinctions, and regression evidence. The review candidates below describe the original inspection state.

An implicit machine exists wherever stored fields, related records, timestamps, or UI hooks determine which event is permitted next. A status string alone does not describe the machine. The inventory below groups related mechanisms into **34 backend/domain machines** and catalogs local state across **37 stateful UI files**. These are practical inventory boundaries, not a claim that every boolean is a separate machine. Labels in backticks are stored values where applicable; other labels describe derived states.

## Backend and domain inventory

| # | Machine and state representation | Events, guards, and effects | Primary implementation |
|---|---|---|---|
| 1 | Account admission/access: absent → inactive → active; active ↔ inactive | Signup creates an inactive account; administrator approval/enabling permits authentication. Disabling revokes sessions. Pending approval and disabled accounts share `is_active=False`. | [account service](../apps/api/app/account_service.py), [routes](../apps/api/app/routes.py), [models](../apps/api/app/models.py) |
| 2 | Session: absent → valid → expired or revoked | Login creates/rotates sessions; expiry is derived from time. Logout, account disable, and password reset revoke sessions. Authentication also requires an active user; mutations require CSRF. | [security](../apps/api/app/security.py), [routes](../apps/api/app/routes.py) |
| 3 | Authentication/signup throttle: available → accumulating failures/attempts → blocked → window reset | Counter and window timestamp encode the state; reaching the limit blocks requests until the window resets. Password reset also clears login throttling. | [routes](../apps/api/app/routes.py), [account service](../apps/api/app/account_service.py) |
| 4 | Project lifecycle: `active`, `completed`, `archived` | Revision-checked updates change status. This is not an enforced active→completed→archived sequence. Project state gates downstream writes and background work. | [routes](../apps/api/app/routes.py), [source access](../apps/api/app/source_service.py) |
| 5 | Membership/ownership: absent, `lead`, `member`, `reviewer`; owner is an additional constraint | Add/change/remove membership changes capabilities. Owner must remain an active lead; ownership transfer changes which membership cannot be removed/demoted. Administrator access is an additional authorization path. | [routes](../apps/api/app/routes.py), [security](../apps/api/app/security.py) |
| 6 | External-AI consent: disabled ↔ enabled | Project mutation changes consent; active-project and permission guards apply. Workers recheck consent before committing provider-derived results, so revocation affects already queued work. | [routes](../apps/api/app/routes.py), [operation service](../apps/api/app/operation_service.py), [workflow explanations](../apps/api/app/workflow_explanations.py) |
| 7 | Client lifecycle: active ↔ archived | Archive/restore commands use durable idempotency. Client state changes workspace availability and presentation. | [planning service](../apps/api/app/planning_service.py), [workspace service](../apps/api/app/workspace_service.py) |
| 8 | Milestone lifecycle: `planned`, `in_progress`, `completed`, plus an independent archived flag | Validated updates and archive/restore alter planning state. The status vocabulary does not establish an enforced linear transition graph. | [planning service](../apps/api/app/planning_service.py) |
| 9 | Planned-task lifecycle: `todo`, `in_progress`, `blocked`, `in_review`, `done`, plus archived | Task updates carry revision guards; archive is a separate axis. Recovery execution can create draft planning tasks. Generic imported artifact statuses are not constrained to this task vocabulary. | [planning service](../apps/api/app/planning_service.py), [recovery service](../apps/api/app/recovery_service.py) |
| 10 | Durable command/replay: unseen → recorded; recorded → replay or conflict | Actor/project/action/key and request hash distinguish a safe retry from key reuse with different input. This spans source commands, project creation, client lifecycle, and management-assistant commands. | [models](../apps/api/app/models.py), [source models](../apps/api/app/source_models.py), [planning service](../apps/api/app/planning_service.py), [management assistant](../apps/api/app/management_assistant_service.py) |
| 11 | Document version: `queued` → `processing` → `ready`, `needs_manual_input`, or `failed` | Worker verifies original bytes, parses, and publishes spans. Transient failure can return to queued. Manual retry requires a failed parse job; a successful empty parse producing needs_manual_input is not itself retryable through that endpoint. | [source jobs](../apps/api/app/source_jobs.py), [source models](../apps/api/app/source_models.py) |
| 12 | Parse job and attempts: job `queued` → `running` → `succeeded`/`failed`; attempt `running` → `succeeded`/`failed`/`lost` | Lease, fence, availability, and cycle-attempt counter guard claims and commits. Lease loss records a lost attempt and permits bounded retry. Explicit retry resets the cycle and requeues both job and document. | [source jobs](../apps/api/app/source_jobs.py) |
| 13 | Source outbox: due/undispatched → dispatched; eligible for redispatch | DB intent survives queue failure. Dispatch timestamps, availability, and delivery count distinguish waiting from submitted work. Dispatch does not mean execution succeeded. | [source jobs](../apps/api/app/source_jobs.py), [source models](../apps/api/app/source_models.py) |
| 14 | Stored-original ownership: uploaded/unreferenced → referenced, or orphan eligible for cleanup | Database persistence establishes ownership; failed persistence can leave an orphan. Cleanup uses reference checks and a grace period. Original objects remain immutable. | [source routes](../apps/api/app/source_routes.py), [storage administration](../apps/api/app/storage_admin.py) |
| 15 | Generic operation: `preview`, `queued`, `running`, `succeeded`, `failed`, `cancelled` | Import preview can be committed to queued. Dispatch/claim establishes lease and fence; completion requires current ownership and access. Cancellation clears fence/lease. Explicit retry is restricted by kind, failure, attempt budget, and configuration/quota conditions. Some transactional operations go queued→terminal without a separately persisted running phase. | [operation jobs](../apps/api/app/operation_jobs.py), [operation service](../apps/api/app/operation_service.py), [operation routes](../apps/api/app/operation_routes.py) |
| 16 | Extraction checkpoint loop: queued → running → checkpoint saved → queued, eventually terminal | Work is chunked and resumed; a return to queued can mean progress, not failure. Published extracted proposals and checkpoint position must remain consistent across retries. | [extraction](../apps/api/app/extraction.py) |
| 17 | Integration-review parent/children: parent running → waiting/queued → running → terminal | Parent creates stable child analysis/discovery operations, waits for all children to become terminal, then creates delivery review output. Child failure affects parent success; successful orchestration can still require human review. | [integration review](../apps/api/app/integration_review.py) |
| 18 | Requirement identity/revision: identity `active` → `superseded`; revision `draft` → `approved` or `rejected` | Editing creates another revision. Split/merge supersedes parent identities while retaining history. Review is guarded by current revision and role. Published baselines retain their original references. | [requirement service](../apps/api/app/requirement_service.py) |
| 19 | Baseline publication: eligible approved selection → immutable published baseline | Publishing snapshots selected approved revisions. A later publication changes which baseline is latest; it does not mutate an old baseline into a different status. | [requirement service](../apps/api/app/requirement_service.py) |
| 20 | Change-finding review: `pending`, `confirmed`, `dismissed`, `clarification_requested` | Reviewer decisions use expected-status concurrency checks and append decisions. Do not assume confirmed/dismissed are irreversible terminal states. Findings remain proposals until reviewed. | [analysis service](../apps/api/app/analysis_service.py), [analysis schemas](../apps/api/app/analysis_schemas.py) |
| 21 | Evidence-link review and freshness: `proposed`, `accepted`, `rejected` × current/stale | Review changes disposition and inspected artifact revision. Updating an artifact can make an accepted link stale without changing its review status. Bulk review has atomic validation; eligibility requires current accepted evidence. | [evidence service](../apps/api/app/evidence_service.py), [delivery intelligence](../apps/api/app/delivery_intelligence_service.py) |
| 22 | Delivery-finding review: pending → `confirmed`, `rejected`, `request_more_evidence` | Expected-revision checks guard decisions and append review history. Missing evidence is not proof of missing implementation. | [delivery intelligence](../apps/api/app/delivery_intelligence_service.py), [schemas](../apps/api/app/delivery_intelligence_schemas.py) |
| 23 | Requirement-quality run and finding review | Run queued/running/succeeded/failed mirrors an operation. Individual findings have pending/accepted/dismissed/needs_revision decisions with revision checks; run completion does not complete review. | [quality service](../apps/api/app/requirement_quality_service.py) |
| 24 | AI explanation target: `not_requested` → `queued` → `running` → `completed`/`failed` | Finding impact, scenario, commercial, and risk explanations have target-local state plus a generic operation. Target operation ID rejects superseded results. Risk refresh can reset its explanation state. | [workflow explanations](../apps/api/app/workflow_explanations.py), [risk service](../apps/api/app/risk_service.py) |
| 25 | Risk lifecycle: `open`, `acknowledged`, `resolved`, `dismissed` | Revision-checked decisions include reopen→open. Refresh can resolve a no-longer-observed open risk; resolved/dismissed fingerprints are not automatically reopened. Acknowledged risks do not follow that same automatic closure rule. | [risk service](../apps/api/app/risk_service.py) |
| 26 | Recovery generation: `deterministic`, or `queued` → `running` → `completed`/`fallback`/`failed` | AI generation is operation-backed. Provider/validation outcomes determine completed versus fallback; authorization and fencing protect persistence. This axis is separate from approval. | [recovery service](../apps/api/app/recovery_service.py) |
| 27 | Recovery approval/execution: `draft` → `approved`/`rejected`; approved → `executed` | Decision requires draft and generation not queued/running. Execution requires approved, current references/evidence, and valid actions; it creates planning work and execution records idempotently. Failed generation is not excluded merely by the generation-state decision guard. | [recovery service](../apps/api/app/recovery_service.py) |
| 28 | OAuth/connection/credential lifecycle | Connection absent/disconnected/connected/revoked is coupled to pending→consumed/expired OAuth state and valid/expiring/refresh-needed credentials. OAuth state is session-bound and single-use. Refresh/revocation changes credentials and connection generation. | [integration service](../apps/api/app/integration_service.py), [integration providers](../apps/api/app/integration_providers.py) |
| 29 | Integration assignment/record eligibility | Jira unmapped/mapped and Drive selected/deselected are generation-bound. Records use selected/synced/unselected/unavailable/disconnected plus selection and linkage fields. Rebinding invalidates old eligibility while retaining history. Retrieval eligibility is derived from current binding, selection, connection, and access—not status alone. | [integration service](../apps/api/app/integration_service.py), [integration jobs](../apps/api/app/integration_jobs.py) |
| 30 | Integration scheduling, cursor, and retry | Auto-sync off/on → waiting/due → queued or deferred by active work. Full/incremental cursor state controls what gets fetched. Transport retries, operation retries, and scheduled sync are different loops. Lost access can disable scheduling. | [integration jobs](../apps/api/app/integration_jobs.py), [integration providers](../apps/api/app/integration_providers.py) |
| 31 | GitHub evidence connection: configured → synced/error; reconfiguration → configured | Configuration and synchronization update connection state and artifact evidence. This has its own service path rather than simply inheriting every generic operation transition. | [GitHub service](../apps/api/app/github_service.py) |
| 32 | Evaluation dataset version: `draft` → `frozen` | Freeze validates labels, evidence, and split constraints. Editing after freezing produces a new draft version, preserving the frozen input. Dataset review readiness is additionally derived from case annotations. | [dataset service](../apps/api/app/evaluation_dataset_service.py) |
| 33 | Evaluation annotation: unreviewed → blind review → semantic review, possibly partial by method | Blind review requires classification/retrieval judgments and rationale. Semantic review requires prior blind review and structurally valid citations. Updating blind judgments clears semantic judgments and reviewer identity. Revision guards prevent stale saves. | [annotation service](../apps/api/app/evaluation_annotation_service.py) |
| 34 | Evaluation reviewed-snapshot readiness: incomplete → eligible → frozen snapshot | Completeness and reviewer constraints determine publication eligibility. Snapshot creation preserves the reviewed results; operation execution, annotation readiness, and snapshot existence are distinct states. | [snapshot service](../apps/api/app/evaluation_snapshot_service.py), [evaluation service](../apps/api/app/evaluation_service.py) |

## The coupled machines that matter most

```mermaid
flowchart LR
  O[Outbox dispatch] --> J[Parse job and lease]
  J --> A[Attempt history]
  J --> V[Document version]
  V --> E[Source eligibility]
  B[Integration binding and connection] --> E
  E --> R[Requirement proposal and review]
  R --> P[Published baseline]
```

```mermaid
flowchart LR
  O[Generic operation] --> G[Recovery generation]
  G --> D[Draft plan]
  D --> Approved
  D --> Rejected
  Approved --> Executed
  Executed --> T[Planning tasks]
```

The second diagram is dependency flow, not a single enum: the operation may be succeeded while generation is fallback and the plan is still draft. Likewise, a succeeded analysis can contain proposals awaiting review. Job completion and business completion are different facts.

The generic operation graph is also a family of graphs: extraction has a checkpoint loop, integration review has child waiting, imports start with preview, and selected kinds support explicit retry. Flattening these into a single allowed-transition list would lose guards that currently live in each runner.

## UI machines

Shared patterns occur repeatedly: unloaded → loading → empty/data/error; idle → submitting → success/error; selected record → editor → saving; queued/running → polling → terminal; and unauthorized/expired session → login. Abort controllers, request keys, pending refs, and revision values provide additional guards outside React state. These local machines coexist with the backend machines above.

All 37 files containing `useState`/`useReducer` under the frontend source tree are covered below. Server-derived authorization, route state, and pure projections also participate without necessarily using those hooks.

| UI location | Local machine(s) |
|---|---|
| [Login](../apps/web/src/app/login/page.tsx) | Login/signup/recovery-help modes; validation, submitting, error and notice; successful authentication navigation. |
| [User administration](../apps/web/src/app/(workspace)/admin/users/page.tsx) | User loading/filtering; create/edit; enable/disable; password-reset interaction and command feedback. |
| [Clients](../apps/web/src/app/(workspace)/clients/page.tsx) | Listing/search; new/edit dialog; archive/restore; save conflict/error feedback. |
| [Projects](../apps/web/src/app/(workspace)/projects/page.tsx), [project details](../apps/web/src/app/(workspace)/projects/[id]/page.tsx) | Search/filter and request lifecycle; create/edit project; membership and lifecycle actions; revision-aware save. |
| [Workspace overview](../apps/web/src/components/workspace-overview.tsx), [management dashboard](../apps/web/src/components/management-dashboard.tsx) | Scope/filter selection → refresh → empty/data/error; pagination and stale-request suppression. |
| [Shell](../apps/web/src/components/shell.tsx), [project navigation](../apps/web/src/components/project-navigation.tsx) | Navigation/menu visibility, route/hash selection, supplementary tool navigation. |
| [Project destination](../apps/web/src/components/project-destination.tsx), [project progress](../apps/web/src/components/project-progress.tsx) | Context loading and derived destination/readiness. Stage labels include Not started, In progress, Needs review, Needs attention, Ready to publish, Done, When needed; next action is priority-selected, not a persisted sequential stage. |
| [Source workspace](../apps/web/src/components/source-workspace.tsx) | Manual/file modes; editor open/closed; hashing/upload progress/abort/error; queued processing polling; terminal or empty-extraction handling; failed-job retry. |
| [Source reader](../apps/web/src/components/source-reader.tsx), [quoted passage](../apps/web/src/components/quoted-passage.tsx) | Selected version/span/page; loading/error; readable versus exact source presentation and expandable context. |
| [Requirements](../apps/web/src/components/requirements-workspace.tsx) | Create/edit/split/merge/review forms; revision and selection state; quality run selection/action; baseline publication readiness. |
| [Requirement evidence picker](../apps/web/src/components/requirement-evidence-picker.tsx) | Version → span → quote selection; changing upstream selection resets dependent choices. |
| [Requirement extraction](../apps/web/src/components/requirement-extraction.tsx) | Source selection → submit → operation polling → proposals/failure; retry/cancel where available. |
| [Baseline summary](../apps/web/src/components/baseline-summary.tsx) | Baseline selection → fetch → selected immutable scope/empty/error. |
| [Manual change](../apps/web/src/components/manual-change.tsx) | Draft text and evidence → validation → submit → resulting change context/error. |
| [Analysis workspace](../apps/web/src/components/analysis-workspace.tsx), [grounded analysis](../apps/web/src/components/grounded-analysis.tsx) | Input/baseline/run selection; submit/poll/result; finding filter and review decision; failed work recovery. |
| [Change impact](../apps/web/src/components/change-impact.tsx), [scenario analysis](../apps/web/src/components/scenario-analysis.tsx) | Editing assumptions/review inputs → save/run → revisioned results; separate AI explanation request/poll lifecycle. |
| [Evidence workspace](../apps/web/src/components/evidence-workspace.tsx), [evidence discovery](../apps/web/src/components/evidence-discovery.tsx) | Evidence selection, discovery run/poll/results, link review, and current/stale presentation. |
| [Delivery intelligence](../apps/web/src/components/delivery-intelligence.tsx) | Analysis selection/run; finding filtering, selection and revision-checked decisions. |
| [Delivery planning](../apps/web/src/components/delivery-planning.tsx) | Milestone/task selection; new/edit/closed dialogs; save, status updates, archive/restore and feedback. |
| [Recovery copilot](../apps/web/src/components/recovery-copilot.tsx) | Generate/poll/select plan; draft review; approve/reject; execution; resulting task links. |
| [Project risks](../apps/web/src/components/project-risks.tsx) | Refresh → select risk → acknowledge/resolve/dismiss/reopen; explanation request and display. |
| [Project integrations](../apps/web/src/components/project-integrations.tsx) | Consent → OAuth redirect/callback; Jira site/project and Drive folder/file browsing; assignment save; sync/poll; dirty auto-sync draft → apply/discard; disconnect. |
| [GitHub evidence](../apps/web/src/components/github-evidence.tsx) | Connection draft/configuration → save → sync → result/error. |
| [Imports and reports](../apps/web/src/components/imports-reports.tsx) | CSV file → mapping → preview → partial-import consent if needed → commit → poll → artifacts. Separately: baseline/filter selection → report request → poll → saved preview/download/history. |
| [Project assistant](../apps/web/src/components/project-assistant.tsx) | Question/evidence context → submit → poll → grounded answer/error; conversation/result selection. |
| [Management assistant](../apps/web/src/components/management-assistant.tsx) | All/selected/single scope; new/history conversation; draft/submitting/active turn; polling, pagination, answer display and lazy inspection. |
| [AI inspector](../apps/web/src/components/ai-inspector.tsx) | Closed/open → lazy loading → observation detail/empty/error. |
| [Evaluation review](../apps/web/src/components/evaluation-review.tsx), [experiment comparison](../apps/web/src/components/experiment-comparison.tsx) | Dataset/run/case selection; draft/freeze; blind versus semantic review; unsaved/saving/saved/error; snapshot selection → compare → results/error. |

Shared session transitions are implemented in [browser API handling](../apps/web/src/lib/api.ts) and [server API handling](../apps/web/src/lib/server-api.ts). The upload XHR path also handles session failure. UI gating is not the authorization boundary; the API must independently reject forbidden transitions.

## Specific inconsistencies and review candidates

1. **Cancellation updates the operation but not every mirrored target.** [cancel_operation](../apps/api/app/operation_routes.py) sets status to cancelled and clears fence/lease. Recovery generation, quality runs, and explanation targets have their own queued/running fields. Audit every cancellation path for reconciliation; the endpoint alone does not establish it. This is a static consistency risk, not a reproduced claim that every target gets stuck.
2. **Cancelled reports are projected as “In progress.”** [Project progress](../apps/web/src/components/project-progress.tsx) maps succeeded to Done and failed to Needs attention, then all other existing report statuses to In progress. Cancelled reaches that fallback.
3. **Inactive accounts conflate admission and suspension.** [Account creation](../apps/api/app/account_service.py) and [administration](../apps/api/app/routes.py) use the same boolean for an account awaiting approval and one deliberately disabled. The current row alone cannot explain why access is unavailable.
4. **Accepted evidence can be stale.** [Evidence review](../apps/api/app/evidence_service.py) and [delivery calculations](../apps/api/app/delivery_intelligence_service.py) depend on both disposition and revision. Consumers that read only accepted status risk overstating evidence coverage.
5. **Successful parsing can still require intervention.** [Source jobs](../apps/api/app/source_jobs.py) can succeed while the document becomes needs_manual_input. The retry endpoint only accepts failed jobs. This is an intentional distinction that must stay visible in UI actions.
6. **Recovery decision readiness is narrower than “generation succeeded.”** [Recovery decisions](../apps/api/app/recovery_service.py) reject queued/running generation, rather than requiring completed/deterministic/fallback. Execution has additional validation. Confirm this policy before tightening or presenting approval eligibility.
7. **A new blind annotation invalidates semantic review.** [Annotation saving](../apps/api/app/evaluation_annotation_service.py) explicitly clears semantic judgments. Any review-completion indicator must recalculate readiness after that save.
8. **Worker transition ownership is distributed.** [Operation dispatch](../apps/api/app/operation_jobs.py), [integration jobs](../apps/api/app/integration_jobs.py), [recovery](../apps/api/app/recovery_service.py), and [explanations](../apps/api/app/workflow_explanations.py) each enforce parts of the graph. Retry, cancellation, consent revocation, supersession, and lease expiry are the highest-value cross-machine scenarios to verify.

## Values that should not be mistaken for separate lifecycle machines

- Classification, severity, artifact kind, role vocabulary, retrieval score, and assistant scope are values or modes; only their effects on allowed actions form part of a machine. Retrieval scores are not confidence probabilities.
- Report snapshots, published baselines, commercial assessment revisions, scenario results, and append-only decisions primarily represent immutable/versioned records. Their creation workflows have state; the records need not acquire artificial draft/running/complete fields.
- Imported artifact status is source-specific. It should not be interpreted as the planned-task transition graph without normalization.
- Completed/partial/no-actionable-request analysis outcomes describe result content, independently of operation success and human review.

## Verification boundary and suggested next step

This inventory was compiled from models, schemas, service and worker transition writes, API guards, and frontend state hooks and projections. No application code was changed and no browser or worker transitions were executed for this inventory. Previous UX test results do not prove every concurrency or cancellation edge listed here.

The smallest useful follow-up is to verify cancellation across operation/target pairs and correct the cancelled-report projection. After that, write transition tables and focused invariant tests for document/job/attempt state, integration eligibility, evidence freshness, and recovery approval/execution. Introducing a state-machine library everywhere is not necessary to make those contracts explicit.
