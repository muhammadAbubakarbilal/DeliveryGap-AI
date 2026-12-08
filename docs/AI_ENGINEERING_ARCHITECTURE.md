# AI Engineering Architecture

## Runtime

FastAPI is the domain and AI execution layer. Next.js is a UI and reverse-proxy layer. PostgreSQL is the project-scoped persistence layer, with SQLite retained for local tests. Long-running work uses persisted operations and the worker/queue path where available.

## Implemented paths

- Document parsing and source spans: `apps/api/app/domains/sources/source_parsers.py`, `source_service.py`, `extraction.py`.
- Approved-baseline retrieval and grounded change analysis: `grounded_analysis.py`, `analysis_models.py`, `analysis_routes.py`.
- Provider abstraction and observations: `ai_gateway.py`.
- Evaluation: `evaluation.py`, `evaluation_service.py`, `evaluation_routes.py`, `evaluation_dataset_*`.
- Sanitized operation traces: `inspector_service.py`, `inspector_routes.py`.
- Human decisions: finding and recovery decision services.
- Frontend: grounded analysis, evaluation lab, and AI Inspector components.

## Retrieval pipeline

Approved requirement versions in the selected baseline are represented as title, content and source quote. A bounded query is normalized, embedded and searched lexically and semantically. BM25, cosine similarity and reciprocal rank fusion produce inspectable rankings. Only project and baseline members approved in the selected baseline enter the candidate set.

Scores are ranking measurements, not calibrated confidence probabilities.

## Generation pipeline

The change-analysis worker decomposes the request, retrieves candidates, sends a bounded evidence context to a provider, parses exactly one Pydantic finding, validates input/evidence quotes, verifies requirement membership and persists proposals plus diagnostics. Invalid citations produce insufficient-evidence findings rather than unsupported confident findings. Human approval remains separate.

## Security boundary

Project membership and lead/consent checks run in API and worker paths. Inspector output removes raw source text, prompt templates, credentials and raw provider response bodies. External document and Jira content is treated as untrusted input.

## Known boundaries

- OCR is not implemented.
- Independent human ground truth is incomplete.
- Live Redis/RQ, private S3, Redis recovery, deployment and external OAuth remain unverified.
- Cost is unknown unless a provider supplies reliable billing information; the repository keeps measured cost unset rather than inventing it.
