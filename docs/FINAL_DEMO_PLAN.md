# Final AI engineering demonstration

For the newer product-first presentation, follow [the product walkthrough and startup commands](PRODUCT_IMPLEMENTATION_RESULTS.md). The AI-focused plan below is retained as historical preparation.

Updated 2026-10-26 after implementation and live experiments. Duration: 12–15 minutes.

The authoritative evidence is [AI verification results](./AI_VERIFICATION_RESULTS.md). The initial [assessment](./INTERNSHIP_AI_ENGINEERING_ASSESSMENT.md) is historical; do not present its old implementation gaps as the current state.

## Opening statement

“DeliveryGap AI helps reviewers compare change requests against approved document requirements. It preserves source evidence, combines BM25 and embedding retrieval, validates structured model output, and leaves approval to people. I can demonstrate real inference and tested database retrieval. Provider reliability and independent quality evaluation remain explicit limitations.”

## Timed walkthrough

| Time | Show | Explain |
| --- | --- | --- |
| 0–1 min | One scope document and a change request | Business value: distinguish proposals for existing scope, additions, conflicts, ambiguity and missing evidence |
| 1–3 min | Architecture and code | FastAPI domain layer; parsing/extraction workers; immutable baseline; scoped SQL retrieval; BM25/RRF; validators; human decision |
| 3–5 min | Real inference artifact | Actual upload/parsing succeeded, live extraction failed with 503, embeddings succeeded; this is an incomplete application chain |
| 5–7 min | Three saved live experiment reports | 13/27 completed; 14 provider failures; 13/13 structural citation checks; real Gemini models and observed tokens |
| 7–9 min | Retrieval ablation table and SQL oracle test | Identical inputs/settings per method; eight eligible cases per family; provisional labels; hybrid does not always win |
| 9–11 min | Fleet case 2 and one provider failure | A valid SMS quote accompanied a questionable CONFLICT classification for adding email; exact quotes do not establish entailment |
| 11–13 min | Human review workflow and queued drift test | Labels/support remain pending; changed execution settings reject queued jobs; manifests preserve actual prompts/configuration |
| 13–15 min | Decisions and next experiment | Explain limits, project authorization, provider availability, independent review and reproducibility |

Use the 12-minute version by shortening architecture and leaving three minutes for questions. Do not spend time on unrelated SaaS screens.

## Architecture sketch

```mermaid
flowchart LR
    D[Private document upload] --> P[Bounded parsing and source spans]
    P --> E[LLM extraction worker]
    E --> H[Human review]
    H --> B[Immutable approved baseline]
    Q[Change request] --> A[Atomic request decomposition]
    B --> L[BM25]
    B --> V[Embeddings and scoped pgvector search]
    A --> L
    A --> V
    L --> R[Reciprocal rank fusion]
    V --> R
    R --> C[LLM classification]
    C --> G[Schema and citation validation]
    G --> F[Proposed findings]
    F --> J[Human decision and history]
```

This is implemented architecture, not proof that every arrow completed in one live run. The standalone evaluation experiments bypass document ingestion, extraction, database retrieval and human review.

## Evidence to open before presenting

- [Verification results](./AI_VERIFICATION_RESULTS.md): actual successes, failures, denominators and limitations.
- [Upload/extraction probe](../artifacts/evaluation/live-inference-verification.json).
- [Clinic live run](../artifacts/evaluation/clinic-live-v1.json), [Fleet live run](../artifacts/evaluation/fleet-live-v1.json), [Archive live run](../artifacts/evaluation/archive-live-v1.json).
- [Grounded analysis implementation](../apps/api/app/grounded_analysis.py): postgres_semantic_query, BM25 and RRF.
- [Database ranking test](../apps/api/tests/test_pgvector_retrieval.py): exact oracle and project/baseline exclusions.
- [Regression tests](../apps/api/tests/test_ai_verification.py): drift rejection, RRF with database rankings, usage redaction, candidate datasets.
- [Human review instructions](../datasets/eval/HUMAN_REVIEW.md).

The Clinic/Fleet provisional metric objects contain a legacy misleading “human-reviewed” interpretation string; their dataset status and headline quality fields correctly remain unreviewed/withheld. Explain the reporting defect and its correction, or show the corrected interpretation in the results document. Do not hide or relabel the original artifacts.

## Real-model workflow rehearsal

The current evidence does **not** justify a completed live end-to-end claim. Only switch to a full live walkthrough after:

1. The real provider successfully extracts requirements from a safe synthetic uploaded document.
2. A person checks each proposal against source evidence, approves appropriate versions and publishes the baseline.
3. Actual embeddings and change analysis complete through the worker.
4. A person reviews a finding and records a decision, and the application reloads that persisted decision.
5. The run manifest links source hash, job IDs, baseline revision, provider/models, validation outcomes and review actions.

Use the existing Windows setup in [the client guide](./CLIENT_WORKING_GUIDE.md). Restart services to load changed code before rehearsal. No Docker is needed. Do not use the smoke server's injected providers as proof of live inference.

If availability remains unreliable, show the saved real artifacts and the documented failure. Avoid repeatedly retrying during the presentation.

## Interview explanations

**Why BM25 plus dense retrieval?** Exact words and numbers matter; embeddings can retrieve paraphrases. RRF combines ranks without equating their raw score scales. The measured provisional results do not show uniform hybrid superiority.

**Is pgvector really queried?** Yes. PostgreSQL uses a scoped cosine-distance query; exact rankings and exclusions were checked against a real database using temporary tables. SQLite uses the Python fallback. No ANN/load benchmark is claimed.

**How does RRF work?** A candidate ranked first lexically and second densely receives 1/61 + 1/62 with k=60. That is a ranking score, not confidence.

**What prevents hallucination?** Bounded candidate evidence, strict schemas, source membership and quote validation, downgrade behavior and human review. Semantic support can still fail despite an exact quote.

**What is your model accuracy?** Not established. There are 27 new candidate cases, 13 completed predictions and 14 failures; labels and citation support await independent review. Per-class F1 and macro-F1 are withheld.

**What did inference cost?** Successful responses reported 16,832 total tokens across the three runs, including reported thinking tokens. Missing usage is unknown. Monetary cost was not available and is not estimated as a measured charge.

**Why reject configuration drift?** A queued job should not silently run a different prompt or retrieval setup. The worker rejects incompatible snapshots and requires a new job.

**What would you improve next?** Provider availability, the real human-reviewed application chain, independent and less templated evaluation families, semantic grounding judgments and a reproducible reviewed benchmark.

## Presentation rules

- Findings are proposals; human review remains authoritative.
- Missing evidence is not proof of missing implementation.
- Distinguish live provider observations, deterministic fixtures, and offline software tests.
- Keep all failure denominators visible.
- Do not equate exact citation validity with correctness or injection resistance.
- Show personal ownership by explaining one implementation decision and one observed failure.
