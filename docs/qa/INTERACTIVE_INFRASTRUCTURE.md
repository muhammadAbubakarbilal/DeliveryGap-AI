# Interactive QA infrastructure verification

2026-11-14, local Windows host. No shared database, live integration, deployment, or customer data was changed.

| Service | Observation | Acceptance |
|---|---|---|
| PostgreSQL | Runtime configuration points to remote Neon; no dedicated test database was provided. `TEST_DATABASE_URL` absent. Docker, `psql`, and `pg_dump` absent from PATH. | BLOCKED: real constraints, locks, migration acceptance and recovery. No remote schema created. |
| Redis/RQ | Redis executable installed; no local listener on 6379 at initial audit. Browser harness uses its documented in-process executor. | BLOCKED: real Redis dispatch, process death and RQ recovery. |
| FastAPI | Existing smoke launcher starts on 127.0.0.1:8001, applies migrations only to a new temporary SQLite database, seeds synthetic accounts and project. Readiness and authenticated commands exercised through the web proxy. | PASS in disposable test environment. Readiness does not establish queue/storage health. |
| Next.js | Existing Playwright webServer starts development server on 127.0.0.1:3100 with `INTERNAL_API_URL` pointing to the smoke API. Optimized production build also succeeds, exit 0. | PASS for startup, proxy and build. Production deployment not tested. |
| Object storage | Runtime config contains remote S3-compatible storage settings. Browser harness explicitly overrides storage with private in-memory originals. PDF/DOCX original downloads compared byte-for-byte. | PASS adapter workflow; BLOCKED live bucket privacy, durability and outage acceptance. |
| AI | Runtime credentials are configured but live opt-in flags absent. Browser executor uses deterministic synthetic responses. | PASS fixture orchestration; BLOCKED live inference, model quality and provider timing. |
| Jira | OAuth settings present; no authorized dedicated external sandbox identified. Existing integration fixture intercepts consent redirect and replaces remote provider calls. Real local callback/state/API/persistence paths execute. | PASS synthetic integration journey; BLOCKED live OAuth/sync. |
| Google Drive | OAuth settings present; no dedicated synthetic Drive files authorized. Fixture provider supplies synthetic files to the real local import/parse workflow. | PASS synthetic integration journey; BLOCKED live OAuth/download/revision testing. |

Environment files were inspected only for configured/not-configured values and endpoint hosts. Credential values were not copied into reports. Normal runtime configuration remains unchanged. SQLite is the repository's explicit isolated test mode, not a replacement application database.

The first run was interrupted after 14 completed browser scenarios; its process and disposable servers were gone on continuation. A fresh full run was started. Initial partial logs are retained separately and not added to final counts.

The integrated browser initially completed login/project/source interactions. After interruption its tabs reported `document.visibilityState = hidden`; ordinary click actions timed out awaiting stability even after bringing the tab forward. A separately launched Playwright Chromium browser completed the exploratory journey without force clicks. This is a tooling limitation, not a reproduced application defect.

The editor build task returned `No invocation context`, so its existing `pnpm.cmd build` command was run directly. PowerShell wrapped native stderr progress lines as NativeCommandError when redirected; direct checks confirmed typecheck, lint, build, and the final format test process exit 0. Do not treat those shell wrappers as compiler errors.
