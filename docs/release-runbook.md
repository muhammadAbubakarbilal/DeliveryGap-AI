# Local deployment and release rehearsal

This is the procedure to exercise the implemented product, not a release acceptance certificate. Record actual results in [completion work](completion-work.md). The [implementation plan](../IMPLEMENTATION_PLAN.md) defines the release gates.

## Start the Neon-backed stack

Prerequisites: Docker with Linux containers and Compose, unused local ports
(3000, 8000, 6379), and an intended Neon branch with a private
`deliverygap-private` Object Storage bucket and `storage:read` /
`storage:write` credentials. Configure the pooled `DATABASE_URL`, direct
`DATABASE_URL_UNPOOLED`, and storage `AWS_*` values in ignored `.env.local`.
Configure only local Redis settings in `.env`. Do not replace the Neon URLs
with local PostgreSQL values.

1. Run from the repository root:

   ```sh
   docker compose --env-file .env --env-file .env.local up --build -d
   docker compose ps --all
   ```

2. The migration service is opt-in. Before running it, inspect the linked Neon
   branch and migration history, then obtain approval for the schema change:

   ```sh
   docker compose --env-file .env --env-file .env.local --profile tools run --rm migrate
   ```

3. Confirm API readiness succeeds at `http://localhost:8000/api/v1/health/ready`,
   the web app opens at `http://localhost:3000`, and worker/dispatcher services
   remain running. Readiness alone does not establish worker health.
4. Sign in with an existing account in the selected Neon branch and perform
   the synthetic walkthrough below. Seed synthetic records only when you
   intentionally want them stored in that branch.
5. Stop and restart the stack without deleting volumes; verify application
   records and private source objects persist in the selected Neon branch.

For live analysis, set `NEON_AI_GATEWAY_BASE_URL`, `NEON_AI_GATEWAY_TOKEN`, and
optionally `NEON_EMBEDDING_MODEL` in the backend environment, then recreate
API/worker/dispatcher services. These values are passed only to backend
services. A valid provider account and budget are required. Project-lead
consent must still be enabled in the UI.

## Synthetic demonstration (target: 7–10 minutes)

1. Create a project. Upload a UTF-8 text file containing exactly `Checkout accepts USD payments only.` Verify the parsed passage and original download.
2. Create a grounded requirement with that exact content and source quote, approve it, and publish B1 containing only this requirement.
3. Open analysis and use the explicitly labeled synthetic fixture with exactly `Add EUR and GBP checkout.` Inspect its source citation and record a human decision. Explain that this is a fixed workflow demonstration, not live model evaluation.
4. On delivery evidence, preview a task CSV using the downloaded template; commit it and verify repeat import does not duplicate the artifact. Create test evidence with execution time and environment.
5. Review and accept an evidence link. Verify the baseline coverage view distinguishes proposed links, accepted evidence, and missing evidence.
6. Generate a frozen report, inspect the preview, and download Markdown and CSV. Edit evidence afterward and confirm the original report remains unchanged.
7. Create a new requirement revision and verify B1 retains the approved original. Demonstrate a reviewer account cannot mutate data if a reviewer has been provisioned.

Separately exercise the PRD's three-requirement baseline acceptance and live extraction/analysis. The one-requirement synthetic replay is deliberately narrow and does not satisfy those gates.

## Automated evidence

Run the [infrastructure acceptance stack](infrastructure-acceptance.md), the full backend suite, frontend lint/types/build, generated-contract drift check, and browser suite. CI contains these jobs; a workflow file alone is not evidence that they ran.

Retain tool versions, source revision/archive checksum, test counts, skip reasons, schema revision, service image versions, duration, and failure logs with credentials/source text removed. Record performance from a representative workload separately; browser duration is not API latency or model quality.

## Backup and restore rehearsal

Backups must cover Neon PostgreSQL **and** Neon Object Storage at a
consistent application boundary. Freeze writes by stopping web/API, workers,
dispatcher, and storage cleanup before exporting the pair. Ensure workers have
exited and their transactions ended. If a stop kills active work, persisted
leases/outbox state must be recovered after restart.

Use the Neon project's configured backup/restore capabilities or `pg_dump`
with the direct `DATABASE_URL_UNPOOLED` connection. Store database exports in
an encrypted, access-controlled location; never paste a connection URL into
logs or source control. PostgreSQL custom-format archives do not include
cluster roles. See the official [SQL dump guidance](https://www.postgresql.org/docs/16/backup-dump.html)
and [pg_dump reference](https://www.postgresql.org/docs/16/app-pgdump.html).

Before restarting writers, export the private Neon bucket with an authenticated S3 backup tool into an encrypted, access-controlled backup location. Preserve exact object keys and bytes, inventory every referenced `document_versions.storage_key`, and compare SHA-256 values with `document_versions.sha256`. Keep the private access level and deployment configuration separately from the data archive. Do not make the bucket public for backup.

Restore or branch into a separate Neon destination and private bucket, never
over the running application:

1. Use the same application/schema and service versions. Restore PostgreSQL
   into the isolated destination. Provision required roles/extensions before
   restore; never use a clean/overwrite restore against the active application
   database.
2. Restore object keys/bytes and private policy, then verify every referenced source checksum. A database-only restore is incomplete.
3. Start the restored API/worker/dispatcher against the destination services. Keep external AI disabled/unconfigured during rehearsal to prevent accidental provider calls.
4. Verify login, project isolation, original downloads, B1 immutability, frozen report downloads, queued-work recovery, and duplicate-delivery suppression.
5. Record backup timestamps, object/row counts, checksum failures, restore duration, actual recovery point, and actual recovery time. Keep the original environment until the restored copy passes.

The organization must choose a backup schedule, retention period, encryption/access owner, and recovery objectives before real deployment. No backup or restore rehearsal has yet been accepted by adding this runbook.

## Release decision

Do not label the project complete until the plan's outstanding infrastructure, PostgreSQL concurrency, accessibility/security/performance, live-provider, human-reviewed held-out evaluation, and clean-stack/restore gates have recorded results. A provider plan limitation or missing Docker runner is a blocker, not a passed gate.
