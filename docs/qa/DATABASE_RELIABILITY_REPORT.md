# Database reliability report

**Assessment date:** 2026-11-03
**Database used for PostgreSQL migration test:** Configured Neon connection, isolated uniquely named temporary schema. Shared `public` schema was read-only for verification.

## Results

| Check | Status | Evidence |
|---|---|---|
| SQLite migration round-trip tests | **PASS** | Included in focused `test_migrations.py`; 16 focused assistant/migration tests passed. SQLite is not claimed as PostgreSQL evidence. |
| PostgreSQL migration chain through 0040 | **PASS** | Fresh temporary schema upgraded through revision 0040; migration 0021 artifact-kind constraint was inspected. |
| PostgreSQL downgrade through 0021 to 0020 | **PASS** | Downgrade to 0020 completed and the original `delivery_artifacts_kind_check` constraint was restored. |
| PostgreSQL re-upgrade to 0040 | **PASS** | Re-upgrade succeeded and `management_assistant_commands` exists in the temporary schema. |
| Shared schema safety | **PASS** | Temporary schema was removed in cleanup. Shared `public.alembic_version` revision matched before/after. No project records were changed. |
| Migration 0038/0039 | **PASS (chain)** | Upgrade and downgrade traversed these revisions as part of the isolated full-chain run. |
| PostgreSQL data-integrity/concurrency suite | **NOT TESTED** | The migration exercise did not run the full app integration suite against Neon. |
| Backup/restore | **NOT TESTED** | No isolated restore procedure was available in this QA run. |
| Production data impact | **NOT APPLICABLE** | No migration was executed against the shared application schema. |

## Verification method

The Neon check used an inline PowerShell-launched Python harness with `.venv\Scripts\python.exe`, SQLAlchemy and Alembic. It created a UUID-named schema and schema-local `alembic_version`, ran `upgrade 0040`, asserted the expanded PostgreSQL check, ran `downgrade 0020`, asserted the original check, re-upgraded to `0040`, asserted the portfolio command table, and dropped the temporary schema in `finally`. The harness compared `public.alembic_version` before/after. It was an isolated one-off command, not a committed reusable script; the test leaves no test schema or records behind.

## Migration correction

Migration 0021 now uses SQLite batch table recreation only for SQLite. PostgreSQL replaces the existing `delivery_artifacts_kind_check` constraint directly, avoiding table recreation while `artifact_links` references the table. The focused migration suite and isolated Neon full-chain round-trip pass.

## Warnings and caveats

The focused SQLite run emitted Alembic legacy `path_separator` and unnamed-check-constraint warnings. They did not fail the test. The full PostgreSQL transaction, rollback, restore, and load behavior of the deployed application remains outside this migration-only verification.
