# Jira and Google Drive integration slice

User-authorized scope extension, 2026-11-05. The earlier PRD exclusion of Jira does not cover this requested read-only integration. No external issue/file mutations or automatic business approvals are authorized.

## Capability audit

| Capability | Classification | Decision |
| --- | --- | --- |
| Project roles, membership, CSRF, audit | COMPLETE | Reuse existing security/command boundaries |
| Private originals, SHA-256, versioning, parsing jobs and source spans | COMPLETE | Import selected Drive documents through the existing source service |
| Requirement approval and immutable baselines | COMPLETE | Imported documents remain unapproved sources |
| Delivery artifacts, revisions, proposed/accepted links | COMPLETE | Normalize Jira issues as task artifacts; preserve external provenance separately |
| BM25, embeddings, RRF, grounded proposals, assistant | COMPLETE | Reuse existing pipelines; preserve proposal/verified-delivery distinctions |
| Durable operation dispatch, fencing and retries | COMPLETE | Add connector sync handlers to the existing operation worker |
| GitHub connector | COMPLETE for its existing scope | Leave unchanged; its token-per-request scheme is not reusable OAuth storage |
| Jira/Drive OAuth, encrypted refresh tokens, state lifecycle | IMPLEMENTED; live acceptance blocked | Provider-specific read-only OAuth adapters and synthetic security tests |
| Stable mappings, selected Drive files, idempotent sync, provenance | IMPLEMENTED locally | Project-scoped connection and source mapping records; additive migration |
| Integration UI and evidence-review entry point | IMPLEMENTED locally | Existing project navigation and review workflows; synthetic browser acceptance |
| Live authorization | BLOCKED pending configuration | OAuth registrations, exact callbacks, encryption key, authorized test accounts |
| Two-way sync, separate chatbots, another retrieval/agent system | OPTIONAL | Excluded |

## Acceptance boundaries

Only an active project's lead or workspace administrator can connect, browse Jira, map or reassign a Jira project, configure automatic sync, or disconnect. Project contributors may manually sync the current Jira binding. Drive browsing and synchronization remain tied to the authorizing application user. OAuth callbacks are session-bound, single-use and time-limited; redirect destinations are configured, not accepted from request parameters. Tokens are encrypted at rest and never included in operations, API output, logs, or model context.

Synchronization runs outside ordinary requests, checks current actor/connection permissions, preserves immutable originals and artifact history, and records source timestamps and stable IDs. Repeated imports do not duplicate records. A Jira project reassignment advances a binding generation so queued work for the prior project cannot commit; retained records, artifact revisions, and reviewer decisions are not deleted or rewritten, but are excluded from current evidence and AI retrieval. Incremental Jira sync uses an overlapping `updated` cursor and performs a full reconciliation at least every 24 hours. Only a completed full reconciliation marks missing records unavailable; partial pagination never marks unseen records deleted.

Reviews require an existing published baseline. Jira Done is a source status, not verified contractual delivery. Findings and suggested links require existing human review. Source material is untrusted model input. OAuth disconnection immediately disables further external retrieval; synchronized-copy retention and eligibility for further AI use must be explicit and enforced before completion.

## Implementation order

1. Provider contracts, persistent OAuth state/credentials/mappings, additive migration, security tests.
2. Read-only paginated adapters and bounded document downloads; mock transport tests.
3. Existing-worker sync handlers and provenance; idempotency/revocation tests.
4. Integration UI, existing evidence-review and assistant connections; generated API types.
5. Browser regression and applicable suites; separate real-provider acceptance only with authorized configuration.

No migration will be applied to the shared configured Neon database during development. Test migrations use disposable databases.

## Implemented workflow

The project Integrations page now supports confidential OAuth authorization, stable Jira site/project mapping and reassignment, paginated Drive browsing, additive document selection, queued manual synchronization, manager-controlled opt-in Jira automatic synchronization, and a combined scope/delivery review. Automatic sync is disabled by default; an active project lead/admin may select 5–1,440 minutes. It uses the existing durable operation worker and queue, not a second scheduler or domain backend. The feature uses the existing source parser, artifact revisions, baseline approval, grounded analysis, evidence discovery, delivery findings, project assistant, and portfolio assistant. The review freezes source references and input revisions; imported material never becomes an approved requirement or accepted evidence automatically.

Drive originals, mapping, version provenance, and parsing jobs commit together. Repeated unchanged content does not create another version. Jira artifacts keep their remote status in metadata; even Done imports as recorded evidence. Changed source content creates normal artifact revisions. The coordinator reports failure if any child job fails, with child operation IDs for investigation.

## Operator configuration

Set these values through the deployment secret store or ignored `.env.local`, shared by API and worker: `INTEGRATION_ENCRYPTION_KEY` (a persistent Fernet key), `JIRA_OAUTH_CLIENT_ID`, `JIRA_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_CLIENT_ID`, and `GOOGLE_OAUTH_CLIENT_SECRET`. Never use browser-public environment variables. Generate the encryption key with `cryptography.fernet.Fernet.generate_key()` in a trusted local environment. Back it up securely; losing or replacing it requires reconnecting stored grants.

Register the exact callbacks below, substituting the configured `APP_ORIGIN` (scheme, host, and port must match the browser origin):

- Jira: `${APP_ORIGIN}/api/v1/integrations/jira/callback`
- Google: `${APP_ORIGIN}/api/v1/integrations/drive/callback`

For the default local origin these are `http://localhost:3000/api/v1/integrations/jira/callback` and `http://localhost:3000/api/v1/integrations/drive/callback`. A different local port needs its own registered callback. Production uses HTTPS and secure session cookies. Configure the Next.js API proxy, API, and worker consistently; apply migrations through `0044_jira_bindings_and_auto_sync` through the normal release procedure before enabling the new Jira binding and automatic-sync controls. Do not apply this migration to the shared configured database as part of local verification.

Jira uses the confidential 3LO flow with `read:jira-work offline_access`, session-bound single-use state, and rotating encrypted refresh tokens. Google uses `drive.readonly`, offline access, and S256 PKCE. The broader Google read-only scope is intentional: users browse existing folders and select previously created documents without Google Picker. Only explicitly selected documents are downloaded. Operators must satisfy Google's restricted-scope verification requirements for their deployment. A future Picker-based `drive.file` design would reduce the grant's scope but is not implemented here. See [Atlassian OAuth](https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/), [Google web-server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server), and [Drive scope guidance](https://developers.google.com/workspace/drive/api/guides/api-specific-auth).

API access logs are disabled in the development task and container command; Next.js incoming-request logging excludes OAuth callback paths. A dedicated Next.js callback proxy catches connection errors without logging the code-bearing URL; FastAPI still owns all OAuth behavior. Reverse proxies, hosting access logs, and error monitoring must redact OAuth callback query strings, authorization headers, and cookies. Callback success redirects to a fixed local project page with no-store/no-referrer headers.

## Retention and access policy

The authorizing user explicitly agrees to share selected copies with authorized project members. Disconnect immediately erases local credentials and disables sync. Google additionally receives a best-effort revoke request; Jira grants can be revoked from the user's Atlassian connected-app settings. Revoking a provider-wide grant can affect other projects using that account/app.

Previously imported copies and review history remain readable audit records within the same project. Jira snapshots are eligible for new AI/evidence use only while they are synced under the current binding generation; reassigned, disconnected, or unavailable Jira records are retained but excluded. Drive retrieval continues to fail closed when a selected source is disconnected, inaccessible, unselected, or no longer authorized. Queued AI workers recheck remote source permissions before using eligible snapshots; moved Jira issues must still belong to the mapped project. The portfolio assistant checks each selected project's imported sources. A remote outage fails closed for the affected source and requires resynchronization. This is a point-in-time access check, not a provider push subscription or a guarantee against permission changes after the check.

The direct delivery-analysis route uses deterministic evidence rules for projects with imported sources. Use the queued integration review for permission-checked AI drafting. Retention does not imply continuing external access, and missing evidence never proves missing implementation.

## Explicit bounds and remaining acceptance

- One current Jira mapping and one Drive grant per project. Project leads/admins manage the Jira binding; project contributors can manually sync it. Drive browsing/sync require the grant's authorizing user. Other project leads/admins may disconnect either integration.
- Drive selection adds up to 50 files per request, at most 100 mapped files. It preserves earlier selections across browsing pages. Individual removal is not yet exposed; disconnect stops the grant. Supported content: Google Docs exported as text, PDF, DOCX, TXT, Markdown, up to 10 MB per document.
- Jira sync is bounded to 1,000 issues and 200 comments/changes per issue. Automatic sync is opt-in and accepts a 5-minute to 24-hour interval. Incremental sync queries changed issues with a 15-hour overlap to cover Jira account timezone interpretation; already-synced unchanged issue versions skip history retrieval. A complete full reconciliation runs at least every 24 hours. History truncation is recorded. Partial pagination never claims unseen issues were deleted. Remote text remains untrusted input.
- Combined review supports up to 25 issues and 25 baseline requirements. Issue analysis input is capped at 4,000 characters with a truncation marker. Larger projects use existing individual analysis/discovery controls.
- External ACL checks cover imported objects at worker start; synchronized snapshots may be older than the current provider content. Explicit resync is required to update them.
- The browser harness supplies synthetic OAuth/provider responses only in an isolated test environment. It exercises real application state validation, persistence, workers, parsing, approvals, and review APIs. It is not evidence of successful live provider authorization.
- Synthetic tests use disposable local data and substitute external provider responses. They do not establish Google app verification, PostgreSQL concurrency behavior, or deployed Redis recovery. The shared configured database must be migrated through 0044 using the normal release process; local testing must not apply it there.

## Verification on 2026-11-05

- Full backend suite: **256 passed, 13 skipped**, including the additive migration roundtrip on disposable SQLite. Skipped infrastructure/live tests are not counted as successful acceptance.
- Final focused connector suite: **14 passed**, covering encrypted credentials, single-use/session-bound/expired state, refresh rotation and revocation, project isolation, repeated sync, atomic import rollback, additive selection, changed Jira project access, bounded transport failures, coordinator replay, partial failure, and cancellation. The evaluation-job checks also passed after adding the source-access guard.
- Full Chromium suite: **63 passed in one run**. This includes synthetic Jira/Drive authorization and sync, approved baseline creation, combined review, human confirmation persisted after reload, a grounded assistant answer, and rejection of new AI work after disconnect.
- Final integration-only Chromium rerun: **1 passed** after the callback proxy and coordinator fencing changes, including lost-response sync retry with the same idempotency key and mobile overflow checks. The final production build passed with the callback route included.
- Ruff check and format check passed for 222 Python files; mypy passed for 114 application modules. Generated OpenAPI contains 118 paths; frontend types were regenerated. TypeScript and ESLint passed.
- Synthetic tests use disposable local data and substitute external provider responses. They do not establish real Jira/Google account access, Google app verification, PostgreSQL concurrency behavior, or deployed Redis recovery. The shared configured database was not migrated.
