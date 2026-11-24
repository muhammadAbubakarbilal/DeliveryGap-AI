# RAG Pipeline

## Data flow

1. Parse an authorized document version and retain exact source offsets.
2. Chunk bounded text while preserving source metadata.
3. Embed approved requirement representations with the frozen model and representation version.
4. Rank approved baseline requirement versions using BM25 and vector cosine similarity.
5. Fuse ranks using reciprocal rank fusion.
6. Send only the top bounded evidence context to analysis.
7. Validate input/evidence quotes and requirement IDs.
8. Persist findings, candidates, rankings and stage timings.

Implementation: `apps/api/app/grounded_analysis.py`.

## Inspector visibility

The project AI Inspector shows operation trace IDs, configured provider/model/prompt, stage timings, BM25 scores, cosine similarity, RRF scores and redacted rank candidates. Raw source text and prompt templates are not exposed by inspector APIs.

The project-authorized `POST /api/v1/projects/{project_id}/ai-inspector/rag-search` endpoint performs a live ranking for a published baseline and persists a trace. It returns original/normalized query, configuration, lexical/semantic/hybrid rankings, selected and excluded evidence, source document/version/span/chunk provenance, and retrieval latency.

## Provenance

Candidate records retain requirement IDs/codes, source-span IDs and ranking fields. Scores are not probabilities and are not interpreted as confidence.

## Known limitations

- OCR is not implemented.
- Large-document and scanned-PDF behavior is limited to supported selectable text.
- The RAG Explorer is currently represented through the AI Inspector rather than a separate named search API.
- Live database and Redis recovery are not part of existing passing local evidence.
