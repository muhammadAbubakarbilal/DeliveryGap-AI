# State-machine consistency verification

Date: 2026-11-13. Scope: investigate and correct the lifecycle issues in [the inventory](./STATE_MACHINE_INVENTORY.md), preserving [production-hardening safeguards](./PRODUCTION_HARDENING.md). This report supersedes the inventory's open static hypotheses only where evidence is described below.

The checkout already contained extensive staged, unstaged, and untracked work. That work was preserved. No migration, dependency, infrastructure, credential, shared database, live source, or approval-policy change was made. Tests use isolated data and synthetic providers.

## A. Verified defects

| Defect | Evidence before correction | Correction |
|---|---|---|
| Cancelled report projected as In progress | New project-guidance browser assertion failed. | [Project progress](../apps/web/src/components/project-progress.tsx) now uses In progress only for queued/running reports, Needs attention for cancelled, and explicit cancelled/new-snapshot guidance. Failed-report copy no longer promises unsupported retry. |
| Cancelled operations left recovery, quality, and explanation targets queued/running | Six queued/running cancellation cases failed on the unchanged target status. Running cases cancel inside the synthetic provider callback before the old worker returns. | [Cancellation route](../apps/api/app/operation_routes.py) calls identity-guarded reconciliation in [operation service](../apps/api/app/operation_service.py) within its transaction. |
| Precheck rejection and exhausted lease recovery left the same targets active | Six precheck/exhaustion cases failed on queued target status after the operation failed. | [Operation jobs](../apps/api/app/jobs/operation_jobs.py) invokes the same reconciliation on these terminal paths. Existing precheck attempt guards remain intact. |
| Superseded explanation overwrote a newer target | Two tests reproduced old request identity replacing the new one: before claim and after provider return. | [Explanation worker](../apps/api/app/workflow_explanations.py) refuses a superseded request before claim and only writes failure state to a target still owned by that operation. The old operation retains its own failure diagnosis. |
| Reassigned Jira evidence remained current in some consumers | Synthetic old-binding artifact counted as accepted current evidence in overview, appeared in impact and explanation context, entered a new report, and suppressed portfolio evidence-gap actions/counts. | Existing `current_artifact_clause` is reused in [report service](../apps/api/app/domains/reporting/report_service.py), [impact service](../apps/api/app/domains/planning/impact_service.py), [explanation context](../apps/api/app/workflow_explanations.py), and both relevant [portfolio evidence queries](../apps/api/app/domains/workspace/management_workspace_service.py). |
| Executive report accepted AI output after consent revocation during provider work | A synthetic provider revoked consent just before returning valid output; the operation incorrectly succeeded and created a snapshot. Cancellation in the same interleaving already passed. | [Executive report worker](../apps/api/app/domains/reporting/executive_report.py) checks consent again under the final project/operation transaction before saving a request that began with AI consent. |

The new tests initially also exposed test-fixture mistakes: scenario operation IDs are internal, quality-history rows omit error details, portfolio access needs explicit configuration, and parsing retry has a project-level route. These fixtures were corrected; they are not counted as application defects.

## B. Intentional distinctions retained

- **Account admission versus disabling:** both remain inaccessible through `is_active=False`. Login gives a generic credential failure; the administrator UI explicitly says “Awaiting approval / disabled.” The stored boolean cannot distinguish reasons, but no separate agreed workflow or bypass was demonstrated. No enum or migration was added.
- **Empty successful parse:** a succeeded parse job can produce a needs_manual_input document. Existing warning/text-version messaging and failed-job-only retry are retained. A new regression confirms that such a document cannot use failed-job retry.
- **Evidence disposition versus freshness:** accepted links retain their review status after artifact revision changes. They become stale and require re-review. Revoked/reassigned integration records additionally fail source eligibility.
- **Recovery generation versus approval:** deterministic recommendations/actions exist before AI work. A stopped AI request can leave a valid deterministic draft for human review. Cancellation does not approve, reject, or execute it.
- **Evaluation snapshots:** an incomplete review can be saved as a snapshot with unavailable metrics. It must not be represented as complete semantic validation. Changing blind judgments clears semantic judgments; old snapshots retain their original metrics.
- **Parent versus child cancellation:** integration review cancellation stops the parent coordinator, not already accepted independent child operations. Their identities/history remain visible and runnable. No cascading cancellation policy was invented.

## C. Implemented changes

| Files | Functions/behavior |
|---|---|
| [operation_service.py](../apps/api/app/operation_service.py) | `reconcile_stopped_target`: only failed/cancelled operations; only matching project and current operation identity; only queued/running targets; no business decisions. |
| [operation_routes.py](../apps/api/app/operation_routes.py) | `cancel_operation`: reconcile after setting cancelled and clearing lease/fence, before audit/commit. |
| [operation_jobs.py](../apps/api/app/jobs/operation_jobs.py) | `execute_with` precheck failure and `dispatch_operations` exhausted lease path reconcile target state. |
| [workflow_explanations.py](../apps/api/app/workflow_explanations.py) | `run_explanation` protects superseded targets at claim/finalization; `_context` filters current source eligibility for linked impact tasks. |
| [report_service.py](../apps/api/app/domains/reporting/report_service.py) | `freeze` filters ineligible integration links and task rows for newly computed snapshots/overview. Existing saved snapshots are not rewritten. |
| [executive_report.py](../apps/api/app/domains/reporting/executive_report.py) | `run_report` rejects post-provider consent revocation before snapshot creation; deterministic reports that began without consent remain supported. |
| [impact_service.py](../apps/api/app/domains/planning/impact_service.py), [management_workspace_service.py](../apps/api/app/domains/workspace/management_workspace_service.py) | Apply existing eligibility predicate to current impact and accepted-evidence coverage queries. |
| [project-progress.tsx](../apps/web/src/components/project-progress.tsx) | Accurate cancelled-report status and supported next action. |
| [requirements-workspace.tsx](../apps/web/src/components/requirements-workspace.tsx) | Fetch the backing operation for failed quality runs; offer retry only if that operation is failed, not cancelled. No new schema field or error-string parsing. |

Regression coverage: [operation lifecycle](../apps/api/tests/test_operation_lifecycle.py), [evidence eligibility](../apps/api/tests/test_evidence_eligibility.py), [integration coordinator](../apps/api/tests/test_integrations.py), [source recovery](../apps/api/tests/test_source_recovery.py), [evaluation annotations](../apps/api/tests/test_evaluation_annotations.py), [project guidance](../apps/web/tests/project-guidance.spec.ts), and [quality browser journey](../apps/web/tests/requirement-quality.spec.ts).

## D. Cancellation reconciliation and transition contracts

Quality runs have an existing database constraint permitting queued/running/succeeded/failed only. Reconciled targets use **failed with an explicit cancellation reason**, while the authoritative operation remains **cancelled**. Recovery and explanation mirrors use the same terminal-failure convention. This avoids a schema migration and stops their polling without claiming completion. Quality retry reads the operation state rather than interpreting target failure as retry permission.

| Initial condition | Event | Final state / guard |
|---|---|---|
| Queued/running operation with its own active target | Authorized cancellation | Operation cancelled, fence/lease cleared; target failed with cancellation reason. Project/operation locks and target ownership guard the transaction. |
| Cancelled operation | Old worker returns | Remains cancelled; status/fence/lease checks prevent output commit. |
| Cancelled operation | Explicit retry | 409: only failed operations of supported kinds can retry. Submit a new request where the workflow supports it. |
| Succeeded operation | Cancellation | 409; saved target/output remains succeeded. |
| Failed quality operation | Valid explicit retry | Operation and quality target queued; previous fence cleared. Old worker cannot replace queued state; new execution may succeed. |
| Old explanation request | New request owns target | Old request cannot claim or replace target status, explanation, warning, or operation ID. |
| Queued operation | Current precheck fails | Operation and its own active mirror failed; previous hardening checks preserve cancelled/completed/running/newer-attempt operations. |
| Report began with AI consent | Consent revoked before commit | Operation failed, fence/lease cleared, no snapshot published. A new deterministic report can be requested under the existing no-consent workflow. |
| Expired running operation at attempt limit | Dispatcher recovery | Operation failed; active mirror failed; no further queue dispatch. |
| Accepted current link | Artifact revision changes | Accepted but stale; re-review requires current artifact revision. |
| Accepted integration link | Binding revoked/reassigned | History retained; excluded from new current-evidence queries. |
| Approved recovery plan | Execute | Reference/evidence validation, project/plan locks, and idempotency precede task creation. Replayed command returns original results; another key cannot execute an already executed plan. |

### Operation-kind coverage

All project operations use the same lead/admin cancellation endpoint. Project activity and role guards still apply. Portfolio management-assistant operations are separately scoped and have no matching project cancellation route.

| Kind | Persisted business target and cancellation behavior | Explicit retry / inspected worker protection |
|---|---|---|
| `recovery_recommendation` | Recovery generation reconciled; draft decisions/actions retained. | No; submit a new plan. Worker checks running status, fence, lease and permission. |
| `requirement_quality` | Quality run reconciled; findings/history preserved. | Failed only, bounded and consent-checked; cancelled never retries. Worker fence prevents stale commit. |
| `workflow_explanation` | Scenario/commercial/risk/impact target reconciled only when operation ID matches. | No; new explanation request supersedes old. Claim and finalization protect target ownership. |
| `analysis` | Findings/run created at guarded completion; no independent running mirror. | Failed only, bounded; fenced commits. |
| `extraction` | Checkpointed proposals already created remain history; cancellation stops future chunks. | Failed only, bounded; guarded checkpoint/commit. |
| `assistant` | Answer is operation result; no separate active target. | Failed only, bounded; fenced commit. |
| `evidence_discovery` | Proposed links remain proposals; operation owns progress. | Failed only, bounded; fenced commit. |
| `evaluation` | Results are operation-backed; annotation and snapshot lifecycles remain separate. | No generic retry; fenced completion. Existing browser journey cancels running evaluation. |
| `report` | Immutable snapshot created only on valid completion; no draft snapshot to reconcile. | No generic retry; request another snapshot. Fenced provider path or transactional fallback. |
| `import` | Committed artifacts appear transactionally; preview is not cancellable through queued/running cancellation. | No generic retry; new preview/commit. Project/operation transaction serializes completion and cancellation. |
| `integration_sync` | Imported source/artifact history is retained; no separate active generation field. | No generic retry; enqueue a fresh sync. Operation/connection/binding guards remain. |
| `integration_review` | Operation stores parent progress and child IDs. Cancelled parent cannot resume or schedule further children; existing children remain independent. | No generic retry; new review. Lease/fence checked between child commands. |

Runtime coverage is deliberately uneven: queued cancellation is exercised across eight additional kinds; provider-return cancellation exercises the three mirrored workflows; integration tests cover cancellation during child creation and while waiting; quality tests cover retry versus old completion and cancellation after success. Static guard inspection is not a claim that every kind was raced in real concurrent PostgreSQL transactions.

## E. Evidence freshness

[Traceability](../apps/api/app/domains/evidence/evidence_service.py), [Delivery Intelligence](../apps/api/app/domains/delivery/delivery_intelligence_service.py), and [risk calculations](../apps/api/app/domains/risk/risk_service.py) already combine review disposition, artifact revision, and source eligibility. Those implementations remain unchanged. Assistant/discovery retrieval already uses eligible current artifacts; candidate retrieval is not itself a claim that a link was accepted. Grounded requirement analysis uses scoped approved revisions and source checks rather than treating artifact acceptance as confidence.

The corrected consumers now share the existing integration eligibility predicate. New reports exclude invalid current links/tasks; old reports retain their frozen evidence and download content. Existing stale-evidence regression also verifies that modifying an artifact does not rewrite old report bytes or silently refresh an accepted link.

## F. Recovery safety

The plan's deterministic actions are persisted before AI generation. Tests confirm that cancelling generation leaves the business state draft and creates no tasks. A lead can deliberately approve the retained deterministic draft under the existing contract. Execution still validates action schemas, approved requirement references, current eligible evidence and exact evidence revisions. Existing tests cover invalid generated references and deterministic fallback. New tests prove approval is required, same-key replay is stable, and a second execution key cannot duplicate tasks.

No automatic business approval, rejection, baseline revision, or external-source mutation was added.

## G. Regression results

Commands run from the repository root; Python uses `.venv/Scripts/python.exe` in the configured environment.

| Check | Result |
|---|---|
| Baseline: `python -m pytest -q apps/api/tests/test_operations.py apps/api/tests/test_recovery.py apps/api/tests/test_requirement_quality.py apps/api/tests/test_workflow_explanations.py apps/api/tests/test_operation_precheck.py` | 27 passed before application changes. |
| Cancelled-report browser regression | Failed before fix; lead scenario passed afterward. Full suite covers all three roles. |
| Cancellation and superseded explanation regressions | Six cancellation failures and two corrected-fixture supersession failures reproduced; all passed after correction. |
| Terminal precheck/exhaustion regressions | Six failures before fix; lifecycle + precheck suite then 19 passed. |
| Evidence eligibility/report/impact/portfolio/explanation regression group | Four consumer failures plus a portfolio failure after enabling required test access; focused group then 20 passed. |
| Extended evaluation invalidation suite | 6 passed; new snapshots omit invalidated semantic metrics while old snapshot stays unchanged. |
| Integration parent cancellation cases | 3 passed, including waiting for children. |
| First full backend `python -m pytest -q -rs` | 318 passed, 13 skipped, 28 warnings; 258.91 seconds. Before the final report-consent correction; superseded by the final run below. |
| `python -m pytest -q apps/api/tests/test_executive_reports.py --tb=short` | Consent case failed before correction; 5 passed after correction, including running cancellation and consent revocation. |
| Final full backend `python -m pytest -q -rs` | **320 passed, 13 skipped, 28 warnings**, 237.99 seconds. |
| `python -m ruff check .` | Passed. |
| `python -m ruff format --check apps/api scripts` | Passed; 228 files. |
| `python -m mypy` | Passed; 114 source files. |
| `pnpm.cmd --filter @deliverygap/web typecheck` | Passed. |
| `pnpm.cmd --filter @deliverygap/web lint` | Passed. |
| `pnpm.cmd build` | Passed optimized production build. Editor task invocation was unavailable, so its existing command was run directly. |
| `pnpm.cmd --filter @deliverygap/web exec playwright test` | **66 passed in one run**, 10.6 minutes. Includes all three guidance roles and cancelled-quality retry visibility. Browser API process began before the final backend-only report-consent correction; that correction is covered by the final focused/full backend runs. |
| `git diff --check` | Passed; Git emitted line-ending notices, not whitespace failures. |
| Editor diagnostics for changed application files and new test/report files | No errors. |

## H. Remaining unverified scenarios

The 13 skips comprise five disposable Linux PostgreSQL/Redis/MinIO acceptance cases, four live-provider opt-in cases, one Windows symlink case, one pgvector connectivity case, and two real PostgreSQL concurrency cases. Warnings are dependency deprecations and SQLite migration reflection notices. Docker, psql, and pg_dump remain unavailable on PATH. No skipped check is counted as passing.

- Real PostgreSQL row-lock races, Redis process death, private-object-store failures and live provider timing need the existing isolated infrastructure acceptance environment. SQLite interleaving callbacks prove branch/fence behavior, not database lock scheduling.
- Live Jira/Drive/OAuth and AI requests were not used. Prior source-download checksum, Drive binding/assignment-cap, bounded transport retries, and precheck-fencing regressions are retained in the full suite.
- Previously persisted stuck records are not bulk rewritten. Repeating the authorized cancellation reconciles a cancelled operation's still-active matching target. Older already-failed orphan states require an explicit scoped repair if encountered; this task does not modify shared data.
- Account-state reason remains a documented modeling limitation. No schema change is justified by the inspected workflow.
- Static review and browser journeys do not exhaust every ordering of simultaneous user actions, provider returns, assignment changes, and worker deaths.

## I. Final verdict

**FUNCTIONALLY COMPLETE — RUNTIME VERIFICATION PENDING**

All six verified defect groups are corrected, focused regressions pass, and the final full backend, browser, static, and production-build checks pass locally. No known reproduced defect from this investigation remains unfixed. The pending verification is real PostgreSQL/infrastructure concurrency and live-provider behavior described above, not an unfinished application correction. No broader refactor is needed for this task.
