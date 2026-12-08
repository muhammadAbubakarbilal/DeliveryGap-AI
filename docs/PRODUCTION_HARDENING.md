# Production system hardening assessment

Assessment started 12 November 2026 and continued 13 November 2026. Scope: the existing single-company workspace and modular monolith. Inspection is not a claim of live verification.

## Baseline and method

The initial staged and unstaged diffs and porcelain status were captured under the ignored `.cache/hardening-initial-*` paths before implementation. The repository already contained extensive staged feature work, additional unstaged integration/UX changes, and four untracked files (migration 0044, project-guidance browser tests and two UX/integration documents). None is attributed to this task. No reset, migration against shared services, deployment, customer-data change, secret rotation, or external-provider write is authorized or planned.

The PRD and implementation plan define a single-workspace internal product. Users, projects and memberships exist; an independent organization ownership model does not. Workspace administrators have workspace-wide access. Independent customer tenancy is outside the defined deployment scope and would need an approved design and migration.

## Pre-implementation architecture gap matrix

Status applies to the stated guarantee, not the entire subsystem. **Complete** means implementation and relevant existing regression coverage were found; current execution results are recorded separately below. **Unverified** means runtime/operational proof is missing. Severity is the impact if the invariant fails.

| ID / required invariant | Implementation / routes and models | Existing coverage | Failure scenario | Assessment / severity | Minimal correction or validation |
|---|---|---|---|---|---|
| A1 Project resources cannot cross membership boundaries | [security.py](../apps/api/app/security.py) `authenticate`, `project_access`; [commands.py](../apps/api/app/commands.py) `lock_write`; project-scoped service queries | `test_sources`, `test_scope_integrity`, `test_management_assistant`, browser role scenarios | Guessed project/resource ID | Complete for inspected paths; endpoint-wide adversarial coverage unverified / Critical | Retain project model; run existing suite |
| A2 Independent organizations isolated | [models.py](../apps/api/app/models.py): User, Project, Member; no organization | Deployment scope in PRD/plan | Sell shared deployment as independent tenants | Not applicable to defined scope / Critical | Explicit architecture approval before multi-customer tenancy |
| A3 Only Super Admin administers Jira/Drive | [integration_service.py](../apps/api/app/domains/integrations/integration_service.py) `lock_admin_write`, `connection`; [integration_oauth.py](../apps/api/app/domains/integrations/integration_oauth.py) `start`, `finish`; authorize/browse/mapping/selection/disconnect/auto-sync routes | `test_jira_sync_roles_and_auto_sync_manager_boundary`, Drive role checks, project-guidance browser tests | Lead binds arbitrary external evidence | Complete / Critical | Preserve existing guards and business approval roles |
| A4 Manual sync only consumes assigned sources | `enqueue_sync`, `run_sync`, [integration_schemas.py](../apps/api/app/domains/integrations/integration_schemas.py) SyncInput; sync API accepts no source IDs | `test_jira_sync_is_idempotent_and_done_is_not_verified_delivery`, Drive tests | Member injects remote project ID | Complete / High | Run negative role tests |
| A5 Private portfolio conversations actor-scoped | [management_assistant_service.py](../apps/api/app/domains/management_assistant/management_assistant_service.py), route access allowlist and actor checks | `test_management_assistant` | One admin reads another's private conversation | Complete for inspected portfolio flow / High | Retain actor checks; project assistant is project-shared evidence |
| I1 Tokens encrypted and excluded from output | `cipher`, `seal`, `unseal`, `access_token`; ConnectionOut excludes tokens; refresh serialized | OAuth single-use/session/expiry/rotation/revocation tests | Expose grant, reuse state, lose refresh rotation | Complete locally; live OAuth unverified / Critical | No OAuth configuration changes |
| I2 Connection and assignment are distinct | IntegrationConnection generation and Jira binding_generation; IntegrationRecord selection | Jira reassignment and Drive selection tests | Account connection automatically imports unrelated files | Complete / High | Retain explicit assignments |
| I3 Repeated sync does not duplicate versions/artifacts | Content digests, remote versions, unique connection/external ID and artifact identity; immutable ArtifactRevision | Repeated Jira/Drive sync tests | Retry duplicates originals | Complete / High | Preserve persistence/idempotency mechanisms |
| I4 Concurrent sync and Jira stale binding fenced | Project locks, one active sync, operation fence/lease, Jira binding generation | Jira queued reassignment test; real concurrency not executed | Old cursor or stale records written after reassignment | Complete code path; PostgreSQL behavior unverified / High | Run isolated PostgreSQL suite when available |
| I5 Drive assignment changes fence older work | `unselect_drive` changes selected/status only; `permitted` checks connection generation but not Drive binding generation | Deselection excludes retrieval; no remove/reselect in-flight test | Remove then reselect during download lets old work pass selected check | Verified defect / High | Reuse binding_generation for Drive assignment changes and verify before network/persistence |
| I6 Pagination never silently claims unbounded completeness | Jira 20 issue pages fails partial at cap; history 200 cap carries truncation flags; Drive browse page tokens, explicit file selection | Provider and sync tests; live pagination unverified | Missing pages represented as all evidence | Complete bounded implementation; cap/partial regression coverage to strengthen / Medium | Preserve disclosed limits; no recursive import |
| I7 Transient provider reads retry finitely and honor retry guidance | [integration_providers.py](../apps/api/app/domains/integrations/integration_providers.py) RemoteClient.request retries 429/5xx; transport exceptions fail immediately; download has no transient retry; Retry-After parses only numeric seconds | Rate-limit test covers numeric zero only | Temporary transport/download failure; HTTP-date treated as short fallback | Missing reliability requirement / Medium | Bounded read retries, HTTP-date handling, retain response limits and guard checks |
| I8 Partial synchronization is truthful | `run_sync` commits individual snapshots, reports failed/partial, does not advance success cursor on caught failure | Drive provenance rollback test; provider fixtures | Later page or persistence fails | Complete for handled errors; real faults unverified / High | Keep saved partial progress and safe retry; test new edge cases |
| I9 Revoked evidence excluded from new retrieval, history retained | [integration_access.py](../apps/api/app/domains/integrations/integration_access.py), source availability, current_artifact_clause, remote precheck; no delete cascade | Drive removal/retrieval tests, Jira reassignment, integration browser history assertions | Disconnected source reused in new AI context | Complete for inspected selection and worker boundaries / High | Preserve approved baselines and historical references; no history deletion |
| I10 Retaining deselected history must not exhaust active assignment capacity | `select_drive` counts every retained IntegrationRecord in its 100-file limit | New `test_drive_assignment_limit_counts_selected_sources_not_retained_history` fails with 422 after 100 deselected records | Administrator cannot replace sources without deleting history | Verified defect found during final review / Medium | Count selected records plus incoming IDs; retain historical rows and enforce 100 active sources |
| D1 Referential integrity and unique revision identities | Composite FKs in requirement/source/evidence/analysis models, unique constraints; integration links also checked in services | `test_scope_integrity`, `test_source_guards`, `test_migrations` | Cross-project reference or duplicate revision | Complete inspected domain checks; PostgreSQL proof unverified / High | No speculative schema redesign |
| D2 Approvals and publication atomic | `lock_write`, requirement `review`, `publish`; expected revision checks and append-only review events | Requirement and scope-integrity tests | Conflicting approvals or partial baseline | Complete code and SQLite tests; real concurrency unverified / High | Retain project lock and transaction |
| D3 Baselines/evidence/findings retain history | BaselineItem pins version IDs; ArtifactRevision; frozen ReportSnapshot; migration immutability guards | Migrated-history mutation rejection; frozen-report tests | Sync rewrites old approved meaning | Complete local coverage / High | Retain snapshots, revisions and stale-link checks |
| D4 Migration chain applies on PostgreSQL | Alembic chain to 0044; CI upgrade/check/downgrade; prior report only verified through 0040 | `test_migrations` local SQLite; prior PostgreSQL evidence is historical | 0041–0044 or model drift fails on deployed schema | Unverified / High | Isolated PostgreSQL only; never stamp or change shared database |
| W1 Accepted work survives queue outage/restart | [source_jobs.py](../apps/api/app/jobs/source_jobs.py) outbox; Operation rows are durable dispatcher input | Source recovery tests; infrastructure acceptance harness | DB commit succeeds, Redis enqueue fails | Complete design; real-service acceptance unverified / High | Reuse existing outbox/operation reconciliation |
| W2 Duplicate/crashed/stale workers cannot commit twice | ParseJob attempts/fence/lease; provider operation fences; project-locked import/report transactions | `test_source_recovery`, `test_local_storage_worker`, real-worker opt-in tests | Crash before or after write; duplicate delivery | Complete inspected mechanisms; real-worker execution unverified / High | Run existing isolated harness when available |
| W3 Failed precheck cannot overwrite newer operation state | [operation_jobs.py](../apps/api/app/jobs/operation_jobs.py) `execute_with` writes failure using object loaded before network precheck | Existing cancellation tests do not interleave this precheck | Cancel or second worker claims while precheck waits; failure overwrites state | Verified defect / High | Lock/refresh and update only still-queued operation; regression interleavings |
| W4 Execution and retries bounded; permissions rechecked | RQ timeouts, three attempts, source/AI guards, active-project checks and result access | Consent revocation, retry limits, revoked uploader, cancelled operation tests | Queued actor loses role or worker hangs | Complete inspected checks; infrastructure limits unverified / High | Preserve fences and role checks |
| X1 Source ready only after committed processing | `save_source` object first + DB version/job/outbox; parse atomically writes spans/chunks and ready status | Storage failure/recovery/checksum tests | Object or extraction fails mid-pipeline | Complete local behavior; real S3 interruption unverified / High | Existing orphan cleanup and truthful states retained |
| X2 Embedding/provider failures do not become successful analysis | [grounded_analysis.py](../apps/api/app/grounded_analysis.py), AI output/schema/citation validation, failed operation status | Grounded-analysis, extraction and gateway failure tests | Partial indexing or malformed output | Complete local behavior / High | No new orchestration framework |
| AI1 Retrieval project/baseline scoped | Assistant `records`; baseline queries, BM25/vector/RRF candidate scope, revoked-source filters | Assistant, evidence-discovery, grounded-analysis tests; pgvector opt-in | Project A chunks enter B context | Complete scoped queries; live pgvector unverified / Critical | Retain current retrieval architecture |
| AI2 Source content untrusted; no autonomous approvals | Prompt boundaries; structured output/citation validation; dedicated human decision APIs | AI verification/schema/citation/consent tests | Injected source requests unauthorized action | Complete structural boundary; adversarial model robustness unverified / High | No model-driven tool execution added |
| AI3 Scores/quotes not semantic confidence | Candidate diagnostics `scores_are_confidence=False`; exact citations; proposals and insufficient evidence | Evaluation/grounded-analysis tests | Exact quote mistaken for entailment | Complete implementation vocabulary; real quality unverified / Medium | Keep human review and honest labels |
| AI4 Reuse evaluation and inspector | [evaluation.py](../apps/api/app/domains/evaluation/evaluation.py) recall/ranking/classification/insufficiency metrics; reviewer datasets and inspector | Evaluation, annotations, project evaluation tests | Synthetic labels presented as independent truth | Complete mechanism; representative independently reviewed set unverified / High | Data/evaluation limitation, no new framework |
| S1 Bounded non-executable ingestion | [source_parsers.py](../apps/api/app/domains/sources/source_parsers.py) extension/MIME/signature/archive/span/page limits; RQ timeout | Sources/parser guards/local-storage tests | Malformed ZIP/PDF, oversized input | Complete input bounds; malicious parser resource behavior not exhaustively verified / High | Keep resource risk explicit; no unsupported sandbox claim |
| S2 Original downloads verify recorded bytes | [source_routes.py](../apps/api/app/domains/sources/source_routes.py) download authorizes and fetches but does not compare stored hash/size; parse does verify hash | Valid original download covered; post-parse corruption absent | Corrupted stored bytes returned as immutable original | Verified defect / High | Check SHA-256 and byte_size before returning; sanitized failure |
| S3 Storage keys private/project-authorized | Server-generated keys; FilesystemStorage rejects traversal/symlink escape; S3 conditional put; authenticated download | `test_local_storage_worker`, source access tests; private S3 opt-in | Object-key traversal or overwrite | Complete local behavior; live bucket policy unverified / Critical | Preserve no-overwrite and access paths |
| S4 Secrets configured/redacted | Settings env, Fernet, safe error envelope, no-access-log API; response models | AI redaction, OAuth output tests; only `.env.example` tracked among env files | Credentials in errors/debug/logs | Complete inspected surfaces; repository-wide secret history/telemetry audit unverified / Critical | Never print values; no secret rotation |
| API1 Auth, CSRF, origin and safe errors | [main.py](../apps/api/app/main.py) request boundary/error handlers; security.authenticate; Pydantic schemas | Foundation/account/security validation tests | Forged cookie mutation or leaked traceback | Complete inspected controls / Critical | Preserve existing public contracts |
| API2 Fixed external origins and safe rendering | Provider fixed hosts/no redirects; ID allowlist; JSX text rendering; bounded pages and content | Provider identifier/redirect tests, upload tests | SSRF or executable provider content | Complete inspected boundaries; exhaustive fuzzing unverified / High | No arbitrary URL support |
| UX1 Role-aware persisted next actions | Prior [UX verification](UX_REFINEMENT_VERIFICATION.md); readiness, navigation, integration states | 66 unique browser scenarios previously passed | Wrong role/action or success before persistence | Complete previous task evidence / Medium | No additional redesign |
| O1 Health accurately scoped | `/health/live` process; `/health/ready` DB SELECT 1; runbook explicitly says no worker-health guarantee | Foundation readiness checks | DB-only readiness mistaken for all dependency health | Complete DB readiness; full-stack operational health unverified / High | Document scope; verify worker/queue/storage separately |
| O2 Performance measured before optimization | [profile_performance.py](../scripts/profile_performance.py); bounded queries, idle-aware pool health checks | Historical performance report does not establish production load | Saturation or N+1 at scale | Unverified / Medium | Isolated measurement if supported; no cache/framework added |
| O3 Restorable DB, originals, config and encryption keys | [release runbook](release-runbook.md) paired DB/object freeze/restore procedure | No accepted restore rehearsal | DB restored without original objects or decrypting keys | Unverified / High | Isolated rehearsal requires available infrastructure; operator backup schedule/ownership remains open |

## Implementation sequence

Assessment completed before application edits. Phase 1: existing authorization controls need regression verification, not replacement. Phase 2: correct original-download integrity and Drive assignment fencing. Phase 3: bounded transient provider reads. Phase 4: protect operation transitions during precheck. Phase 5: preserve existing AI boundaries and run regressions. Phase 6: local checks, browser/build, operational blockers and final report. Each changed phase must pass focused checks before the next starts.

## Current validation availability

Docker, psql and pg_dump were not found on PATH. WSL listed no installed distribution. Installing infrastructure and changing shared schemas are outside authorization. Existing real-service acceptance and PostgreSQL tests cannot be counted as passed locally. Prior passing UX/backend results are historical evidence, not this task's final run.

## Final engineering report

### A. Architecture assessment

FastAPI owns domain behavior; Next.js provides UI/proxy behavior. SQLAlchemy/Alembic model project scope and immutable evidence. PostgreSQL/pgvector, Redis/RQ and private S3-compatible objects remain the intended operational stack. Existing project locks, expected revisions, immutable snapshots, persisted operations and parsing outbox already address the core consistency requirements. New infrastructure, an organization hierarchy and a replacement AI framework are unnecessary for the defined scope.

### B. Verified gaps

Five actionable gaps were confirmed before correction:

1. S2: altered stored bytes were returned with HTTP 200 as the original. Two tests failed before the fix (same-size alteration and truncation).
2. I5: removing and reselecting a Drive file during download allowed the old operation to succeed and import stale work. The regression failed before the fix.
3. I7: transport failures and transient downloads did not retry; date-formatted Retry-After guidance was ignored. Eight of twelve new transport scenarios failed before the fix.
4. W3: a failed remote precheck overwrote operations concurrently cancelled, claimed or completed. Three state-preservation scenarios failed before the fix. A subsequent test also covers a newer attempt that returned to queued state.
5. I10: retained deselected Drive records counted against the active assignment limit. A regression reproduced HTTP 422 for a replacement after 100 deselections. The corrected count allows replacement without deleting history and still rejects more than 100 selected files.

Infrastructure absence and missing independently reviewed evaluation evidence are validation blockers, not proof that application mechanisms are absent.

### C. Completed implementations

| Changed files in this task | Minimal correction | Regression risks / evidence |
|---|---|---|
| [source_routes.py](../apps/api/app/domains/sources/source_routes.py), [test_sources.py](../apps/api/tests/test_sources.py) | Compare download length and SHA-256 to immutable version metadata; return sanitized 503 on mismatch. | Corrupt originals are now unavailable until recovered; history and spans remain unchanged. Valid downloads and cross-project denial still pass. |
| [integration_service.py](../apps/api/app/domains/integrations/integration_service.py), [integration_jobs.py](../apps/api/app/jobs/integration_jobs.py), [test_integrations.py](../apps/api/tests/test_integrations.py) | Rotate existing binding_generation when Drive assignments change, validate it for Drive jobs, prevent stale job errors from overwriting current binding health, and count only selected records toward the active assignment limit. | Assignment changes invalidate queued/running sync work, requiring a fresh request. Unchanged reselection does not invalidate a job. Fresh sync succeeds after stale work is rejected; historical deselections do not block replacement. No schema change. |
| [integration_providers.py](../apps/api/app/domains/integrations/integration_providers.py), [test_integration_transport.py](../apps/api/tests/test_integration_transport.py) | Three-attempt read retries for transport errors and 429/5xx; numeric/date retry guidance; waits over ten seconds defer to a later sync; sanitize final exception traces. | Outages may add bounded retry latency. Existing fixed origins, no redirects, byte limits, access guards and non-retryable errors remain. |
| [operation_jobs.py](../apps/api/app/jobs/operation_jobs.py), [test_operation_precheck.py](../apps/api/tests/test_operation_precheck.py) | Reacquire project/operation locks and refresh after failed remote precheck. Fail only a still-queued operation at the original attempt count. | Preserve cancellation, running fence, completed result and newer retry state. No queue or lifecycle redesign. |

Only these five application files, four test files and this report were changed for hardening. Earlier staged/unstaged work remains separate; generated build/type files may be refreshed by verification. No dependency, migration, provider configuration or deployment was introduced.

### D. Authorization and source ownership

Super Admin configures OAuth, discovers permitted resources, assigns Jira projects/Drive files, removes assignments, disconnects and configures auto-sync. Drive account browsing/selection additionally belongs to the authorizing administrator; replacing that account uses disconnect/reconnect. Leads retain project business approvals; members contribute and may synchronize assigned sources; reviewers retain read-only access under current policy. Manual sync accepts no arbitrary external resource IDs. Existing 26-test authorization/source/scope regression set passed before implementation.

### E. Integration reliability

Connection generation fences account replacement, binding generation fences source assignment changes for both providers, and operation fences/leases protect worker commits. Project locking serializes accepted syncs. Digests and remote versions prevent duplicate originals and artifact revisions. Jira's cursor advances only after success; capped incomplete issue traversal reports failure/partial progress. History caps carry explicit truncation metadata. Drive validates metadata before/after content reads and commits provenance with the imported version. Revocation excludes new unauthorized use while retaining audit history. All provider verification in this task uses synthetic responses; no live OAuth or provider write was performed.

### F. Database and historical correctness

Published baselines pin approved revision IDs. Requirement revisions, artifact snapshots, append-only decisions and frozen reports preserve earlier evidence. Project transactions and expected revision checks protect decisions. Original objects use no-overwrite writes and server-generated keys; downloads now check recorded bytes too. Existing migration tests exercise history guards locally. PostgreSQL migration 0044 and current-model compatibility still require isolated PostgreSQL execution; earlier reports through 0040 are not current proof. No shared database objects were changed.

### G. Worker reliability

Parsing uses a transactional outbox, attempt identities, leases, fencing and bounded retry. Other accepted operations are themselves durable dispatcher inputs. Killed DB-only import/report work rolls back; provider jobs reconcile expired leases. Permission checks occur before execution and again at relevant commit boundaries. The precheck correction protects newer state during remote I/O. Real process death, Redis outage and private object-store acceptance remain unexecuted on this host; the existing Linux harness is retained.

### H. AI security and quality

Project/baseline-scoped retrieval, revoked-source filtering, remote access checks, untrusted-data prompts, structured schemas and exact citation validation remain. AI outputs propose; human actions approve. Exact quotations establish source matches, not semantic correctness; retrieval ranks are not confidence probabilities. Evaluation Lab and AI Inspector already support ranking/classification/citation/failure analysis and independent annotations. Representative independently reviewed labels and live adversarial evaluation remain limitations. No quality score is invented and no new evaluation framework was built.

### I. Tests and results

| Command / scope | Result |
|---|---|
| `pytest -q test_integrations.py test_sources.py test_scope_integrity.py` (paths under apps/api/tests) | 26 passed before changes. |
| New download/Drive regressions before corrections | 3 failed as expected, demonstrating defects. |
| Phase 2 sources/integrations/source guards/scope integrity | 30 passed. |
| New transport tests before correction | 8 failed, 4 passed. |
| Phase 3 transport and integration suite | 31 passed, including sanitized traceback assertion. |
| New precheck interleavings before correction | 3 failed, 1 passed. |
| Phase 4 precheck/operations/source recovery/local storage | 27 passed, 1 Windows symlink case skipped. |
| Expanded precheck regression | 5 passed. |
| Assignment-limit regression before correction | 1 failed as expected. |
| Full integration suite after assignment-limit correction | 20 passed. |
| First full backend run before final assignment-limit correction | 285 passed, 13 skipped, 28 warnings; 233.47 seconds. Final suite rerun below supersedes this result. |
| `.venv/Scripts/python.exe -m pytest -q -rs` after final correction | **286 passed, 13 skipped, 28 warnings**, 232.61 seconds. |
| `.venv/Scripts/python.exe -m ruff check .` | Passed. |
| `.venv/Scripts/python.exe -m ruff format --check apps/api scripts` | Passed; 226 files formatted. |
| `.venv/Scripts/python.exe -m mypy` | Passed; 114 source files. |
| `pnpm.cmd --filter @deliverygap/web typecheck` | Passed. |
| `pnpm.cmd --filter @deliverygap/web lint` | Passed. |
| `pnpm.cmd build` | Passed; optimized compilation, TypeScript and route generation. The editor task tool returned no invocation context, so the existing task's command was run in the terminal. |
| `pnpm.cmd --filter @deliverygap/web exec playwright test` | **66 passed in one uninterrupted run**, 11.2 minutes. The final assignment-limit correction is additionally covered by the final backend suite; browser servers started before that last backend-only correction. |
| Editor diagnostics and `git diff --check` | Passed for changed files / working-tree whitespace. |

Tests use synthetic data and isolated SQLite unless an explicitly configured infrastructure suite is enabled. No synthetic result is presented as live-provider or PostgreSQL concurrency proof.

The final backend run used SQLite. The 13 skips were five disposable Linux PostgreSQL/Redis/MinIO cases, four live-provider opt-in cases, one unavailable Windows symlink case, one pgvector connectivity case and two real PostgreSQL concurrency cases. Warnings were existing dependency deprecations and SQLite migration reflection warnings. The migration test traverses the current chain and checks model drift locally; it does not prove PostgreSQL compatibility. No API schema changed, so no generated contract update was needed.

### J. Remaining blockers

- **Code defects:** all five verified defects above are corrected with focused and full regression evidence. No known defect from this assessment is left unfixed. This review is not an exhaustive penetration test, secret-history audit or proof of every adversarial endpoint combination.
- **Missing infrastructure:** Docker/PostgreSQL client tools absent from PATH and no WSL distribution listed. Linux PostgreSQL/pgvector, Redis/RQ and MinIO acceptance cannot run here without new infrastructure, which was explicitly prohibited.
- **External configuration requirements:** live test accounts, approved OAuth settings, provider credentials/budget and intended isolated endpoints are required for live acceptance. Existing secret values were not printed or rotated; credential existence alone would not authorize shared-data changes.
- **Unverified live/operational behavior:** real OAuth, provider pagination/rate limits, current PostgreSQL migrations/concurrency, actual worker crash/storage interruption, representative load, production bucket policy and paired backup/restore remain unverified. The existing performance script connects to configured services and logs in, so it was not used as a purported isolated benchmark.
- **Architectural decisions:** independent customer tenancy needs explicit ownership/migration approval if it becomes immediate scope. Backup retention, schedule, recovery objectives, access ownership and encryption-key recovery require an operator decision and isolated rehearsal. No speculative restore scripts were added.

### K. Production readiness verdict

**FUNCTIONALLY COMPLETE — OPERATIONAL VERIFICATION PENDING**

The defined single-workspace application has the five verified defects corrected and local regression gates passed. No production-ready claim is made: current PostgreSQL/infrastructure behavior, live integrations, representative independently reviewed AI quality, operational load and paired database/object/key restoration still need evidence. The next release step is to execute the existing acceptance harness and migration/concurrency suite on an approved isolated Linux environment, followed by live test-account and restore rehearsals. No new infrastructure was installed to manufacture those results.
