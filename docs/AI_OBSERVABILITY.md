# AI Observability

## Implemented

AI operations retain:

- Operation/trace ID.
- Project and actor scope.
- Operation kind, status and attempt count.
- Retry count.
- Grounded-analysis decomposition, embedding, retrieval, context construction, classification, citation validation and persistence stages.
- Provider and completion/embedding model metadata.
- Prompt version and prompt SHA-256.
- Retrieval settings and configuration SHA-256.
- Retrieval candidates and rank values.
- Stage timings.
- Provider attempts and sanitized failure observations.
- Reported token usage where supplied.
- Schema/citation validation state.
- Human review state where linked to a finding or plan.

## Storage and inspection

Operation results are persisted in the existing `operations` record and exposed through project-authorized AI Inspector routes. Inspector output is sanitized and redacts raw prompts, raw source text and credentials.

## Cost

Measured cost is recorded only when provider accounting supplies it. The gateway currently stores provider usage and sets measured cost to `null`; it does not manufacture an invoice estimate.

## Trace boundary

The operation ID acts as the trace ID for persisted AI operations. Request middleware also assigns an HTTP `X-Request-ID`. These are correlated in the API inspector at the operation level but are not yet stored in a dedicated universal trace table.
