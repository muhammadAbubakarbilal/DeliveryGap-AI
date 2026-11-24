# Delivery Intelligence

Delivery Intelligence compares an approved baseline with accepted delivery evidence and produces reviewable promise-to-delivery assessments.

Open a project and choose **Delivery Intelligence**, or use `/projects/<project-id>/delivery-intelligence`.

1. Select a published baseline.
2. Record task, pull request, test, deployment, or manual evidence in the same screen or under Delivery evidence.
3. Choose **Analyze Delivery**.
4. Inspect each requirement's assessment, supporting records, contradictory records, missing evidence, and next action.
5. Confirm, reject, or request more evidence. Decisions are append-only and survive reloads.

The deterministic safety rules always take precedence: an accepted failed test is reported as contradictory evidence, and no linked evidence is reported as an evidence gap rather than proof of missing implementation. When project AI consent and provider credentials are available, the service sends a bounded evidence inventory to the configured gateway for advisory explanation drafting. IDs are validated against the selected project and baseline; invalid or unavailable AI output falls back to the clearly labelled deterministic inventory.

The synthetic ShopFlow seed adds a merged password-reset pull request and a failed password-reset email test to the existing password-reset requirement. It also preserves the existing supporting, partial, and no-evidence examples:

```powershell
& .\.venv\Scripts\python.exe .\scripts\seed_supervisor_demo.py --complete --agency
```

The seed is fictional and deterministic. It does not fabricate live AI output or human decisions.

The project assistant also retrieves baseline-scoped delivery findings and persisted manager impact
reviews alongside requirements, change findings, and delivery artifacts. Saved assistant answers expose
whether they used deterministic retrieval only or deterministic retrieval plus validated LLM inference.

Relevant API routes:

- `POST /api/v1/projects/{project_id}/delivery-intelligence/analyze`
- `GET /api/v1/projects/{project_id}/delivery-intelligence`
- `GET /api/v1/projects/{project_id}/delivery-intelligence/{run_id}`
- `POST /api/v1/projects/{project_id}/delivery-intelligence/findings/{finding_id}/decision`

Start the Neon-backed Windows development stack from the repository root:

```powershell
docker compose --env-file .env --env-file .env.local up --build -d
```

The current implementation does not connect to GitHub, does not infer universal completion from similarity, and does not make autonomous delivery decisions. Application records and uploaded originals use Neon PostgreSQL and Neon Object Storage; Redis is a local supporting service in the Compose stack.
