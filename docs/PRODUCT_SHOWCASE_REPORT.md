# DeliveryGap AI Product Showcase Report

Date: 2026-11-23

## Inspection completed

The repository was inspected across:

- FastAPI routes, schemas, services, models, migrations, workers, integrations, and AI
  adapters.
- Next.js navigation, project, source, requirement, change, evidence, report, settings, and
  administration screens.
- The existing UX redesign, demo seeder, supervisor walkthrough, defect registers, and
  verification reports.
- Current Git changes and migration head history.
- Synthetic demo seeding and repeatability tests.
- PostgreSQL/Neon, Redis/RQ, object storage, Jira, Google Drive, and provider configuration
  boundaries.

The application already had a substantial working vertical slice. The showcase work extended
that implementation rather than replacing completed business logic.

## Implemented in this showcase pass

### Guided project setup

- Added a Super Admin setup guide to the project overview.
- The guide explains project confirmation, approved source assignment, import verification,
  agreed-scope publication, change review, evidence review, and reporting.
- Added an explicit source-assignment guide to the Integrations screen.
- The guide makes authorization and project scoping visible without exposing credentials.

### Synthetic demo identification

- Synthetic/demo projects now show a separate "Synthetic demo" badge.
- The project lifecycle status remains visible beside the demo badge.
- Synthetic projects explain that the records are demonstration-only.
- Existing synthetic detection uses the project name and description rather than changing the
  domain schema or pretending a demo marker is a real integration state.

### Demo repeatability

- The existing complete synthetic seeder remains repeatable through API idempotency.
- The seeder reuses one existing synthetic project, preserving its idempotency
  namespace, and refuses ambiguous multiple matches.
- Existing synthetic projects may be archived safely after a presentation.
- The seeder does not enable external AI consent, credentials, or live integration operations.

### Test isolation fix

- Fixed isolated demo-seed testing so application model modules load before SQLite
  `Base.metadata.create_all`.
- This prevents focused demo tests from missing tables such as `source_commands`.

## Previously incomplete areas now complete for showcase

- First-time Super Admin setup is now visibly guided.
- Source-assignment setup has a clear four-step sequence.
- Synthetic projects are clearly distinguished from live/real projects.
- A repeatable synthetic-demo command is documented.
- Demo seeding is verified in focused API tests.
- Project lifecycle status remains correct when synthetic/demo badges are shown.
- Key browser selectors now match the new business-language navigation.

## Core journeys verified

| Journey | Evidence |
|---|---|
| New Super Admin project setup | Browser journey passed |
| Synthetic demo project presentation | Browser journey passed |
| Jira/Drive fixture assignment and synchronization | Browser journey passed |
| Source upload and original preservation | Browser journey passed |
| Requirement draft/review/approval/baseline | Browser journey passed |
| Change proposal and human decision | Browser journey passed |
| Delivery evidence and traceability | Browser journey passed |
| Recovery approval/execution paths | Browser journey passed |
| Frozen report preview/download | Browser journey passed |
| Project lifecycle controls | Browser journey passed |
| Role and cross-project isolation | Backend/browser journeys passed |
| Desktop, tablet, and mobile rendering | Browser journeys passed |

## Screenshots

- [Projects desktop](./ux-redesign/screenshots/projects-desktop.png)
- [Projects mobile](./ux-redesign/screenshots/projects-mobile.png)
- [Workspace Home desktop](./ux-redesign/screenshots/home-desktop.png)
- [Project overview desktop](./ux-redesign/screenshots/project-overview-desktop.png)

## Exact verification results

| Check | Result |
|---|---|
| Backend pytest | 331 passed, 13 skipped |
| Demo seeder tests | 5 passed |
| Frontend TypeScript | Passed |
| Frontend ESLint | Passed |
| Production build | Passed |
| Ruff lint | Passed |
| Ruff formatting | Passed |
| Strict mypy | Passed, 114 source files |
| Playwright Chromium | 73 passed, 0 failed |

Backend skips require real PostgreSQL/Redis/MinIO or explicit live-provider opt-in.

## How to start a local showcase

The browser showcase uses the repository smoke API and synthetic fixture data:

```powershell
pnpm.cmd --filter @deliverygap/web exec playwright test tests/ux-journey.spec.ts --workers=1
```

For the Neon-backed application, configure the disposable branch and supporting
services before start:

```powershell
docker compose --env-file .env --env-file .env.local up --build -d
docker compose --env-file .env --env-file .env.local --profile tools run --rm migrate
docker compose --env-file .env --env-file .env.local --profile tools run --rm -it seed-demo
```

Open `http://localhost:3000`. Docker and live Neon credentials were unavailable
for this local verification, so the Compose workflow was not claimed as live acceptance.

To safely create or repeat the synthetic demo:

```powershell
python scripts/seed_supervisor_demo.py --complete
```

This is for the local API at `http://localhost:8000` or an explicitly allowed
Compose API service. The seeder reuses one matching project, creates one only
when none exists, and refuses ambiguous matches. It never deletes records.

## Demonstration script

Use [the company presentation runbook](./COMPANY_PRESENTATION.md) for the timed
10-minute walkthrough. Recommended sequence:

1. Project list and synthetic-data label.
2. Project overview and recommended next action.
3. Super Admin source assignments.
4. Fictional source passages and requirements.
5. Agreed scope baseline.
6. Change proposals and human decisions.
7. Delivery evidence and evidence gaps.
8. Recovery and risk review.
9. Frozen report preview/download.
10. Architecture and limitations.

## Live integration status

| Area | Status |
|---|---|
| Jira/Drive OAuth and assignment | Implemented; live credentials and OAuth verification unavailable |
| Google Drive synchronization | Fixture browser journey verified; live provider unverified |
| Jira synchronization | Fixture browser journey verified; live provider unverified |
| Redis/RQ | Implemented; real process recovery unavailable locally |
| Object storage | Implemented; live S3/MinIO unavailable |
| Neon/PostgreSQL | Migration code exists; live branch acceptance unavailable |
| AI provider | Fixture and consent paths verified; live quality is unverified |

Mocked/fixture integrations must be identified during the demonstration. They must not be
presented as live API calls.

## Remaining showcase limitations

- Real in-person usability testing has not been completed.
- A complete Super Admin setup wizard could add project-level progress persistence.
- Live OAuth, provider, queue, database, and storage infrastructure remains to be verified.
- The executive dashboard still includes detailed tables for administrators and executives;
  mobile use is improved but not a replacement for a dedicated executive report.
- Accessibility certification, browser cross-testing, and production load testing remain open.

## Honest readiness verdict

**Ready for Product Showcase:** Yes, for a locally demonstrated, clearly labeled synthetic or
fixture-backed showcase.

**Ready for Production:** No. Live infrastructure, OAuth, queue recovery, object storage,
database concurrency, provider quality, accessibility certification, and operational acceptance
remain production blockers.
