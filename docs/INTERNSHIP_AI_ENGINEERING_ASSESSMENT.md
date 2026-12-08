# Internship AI Engineering Assessment

Date: 2026-10-26. Scope: the current working tree of DeliveryGap AI on Windows.
Base commit: `6e84a556b6f17bb7914509f41827a38c53381364`.
The tree contains substantial uncommitted work; this commit alone does not reproduce the assessed state.

## Interviewer verdict

**64/100 for demonstrated AI engineering evidence.** This is an engineering assessment,
not model accuracy, a percentile, or a production-readiness score.

The repository demonstrates considerably more than API wrapping: bounded extraction,
provenance, custom BM25/RRF, exact-vector ranking, scoped embedding caches, structured
validation, citation downgrade behavior, asynchronous processing, and reviewer-controlled
baselines. The weakest evidence is experimental: no verified full live-model journey,
no human-reviewed held-out dataset, no demonstrated retrieval improvement, and no token/cost
accounting. More SaaS screens would not address those weaknesses.

I would advance this submission to a technical interview on systems/grounding strengths.
I would not accept claims of proven AI quality or production pgvector retrieval yet.
Personal architectural ownership cannot be established from source alone; it requires
the candidate to explain and modify the design under interview conditions.

Only these three assessment/plan documents were authored for this request. No application
fixes, live provider calls, migrations, dependency installations, or Docker operations
were performed during this assessment.

## Evidence standard

- **Implemented:** traced in source; not automatically verified with a real model.
- **Offline verified:** executed tests using mocks, fixed vectors, SQLite, or synthetic providers.
  These are legitimate software-engineering evidence, not model-quality evidence.
- **Historical artifact:** an existing result inspected now, not a newly witnessed provider run.
- **Unverified:** documentation claim or missing runtime evidence. No points awarded merely for a claim.
- Severity describes the impact on internship credibility: **critical** blocks a central AI claim;
  **high** materially weakens it; **medium** limits rigor or robustness; **low** is localized polish.

## Weighted score

Weights emphasize AI implementation and experimental evidence, not feature count.

| Area | Weight | Earned | Basis for credit / withheld credit |
|---|---:|---:|---|
| 1. LLM requirement extraction | 10 | 6 | Real adapter/worker path and injected-provider tests; no witnessed live extraction |
| 2. Parsing, chunking, provenance | 8 | 7 | Concrete bounded parsing and immutable provenance; limited document-quality evaluation |
| 3. Embeddings and pgvector retrieval | 8 | 4 | Validated embeddings/cache/exact cosine; pgvector SQL retrieval absent |
| 4. BM25 | 5 | 4 | Inspectable implementation and ranking tests; no meaningful measured baseline |
| 5. Reciprocal rank fusion | 5 | 4 | Correct rank fusion structure and toy ablations; no real-data benefit established |
| 6. Grounded classification | 9 | 6 | Scoped pipeline, decomposition, abstention and partial results; quality unproven |
| 7. Structured output validation | 6 | 5 | Pydantic validation and failure behavior; no systematic live schema study |
| 8. Citation/hallucination mitigation | 8 | 6 | Exact quote/ID validation and safe downgrade; semantic support unverified |
| 9. Human review | 5 | 5 | Server-controlled review, immutable versions and optimistic concurrency |
| 10. Evaluation datasets/metrics | 12 | 5 | Metric code and gating tests; no real held-out benchmark |
| 11. Failure handling/injection defenses | 7 | 5 | Bounds, fencing, retries, consent; adversarial model resistance not tested |
| 12. Latency/cost/observability | 5 | 2 | Stage timing/model metadata; no usage/cost records or performance study |
| 13. Reproducibility/versioning | 5 | 3 | Hashes/config snapshots; runtime drift and missing experiment provenance |
| 14. End-to-end real-model functionality | 4 | 0 | No complete non-mocked source-to-report live-model evidence |
| 15. Quality/tests/ownership | 3 | 2 | Strong testable boundaries; formatting failure and personal ownership unverified |
| **Total** | **100** | **64** | **Source/test evidence score; unsupported claims receive no credit** |

The score is a reviewer judgment with explicit weights, not a statistical measurement.
The 36 unearned points should not be interpreted as a forecast of improvement.

## Verification ledger

### Executed for this assessment

| Command | Observed result | Interpretation |
|---|---|---|
| `& '.venv/Scripts/python.exe' -m pytest apps/api/tests/test_ai_gateway.py apps/api/tests/test_extraction.py apps/api/tests/test_grounded_analysis.py apps/api/tests/test_evaluation.py apps/api/tests/test_evaluation_jobs.py -q` | 44 passed; one Starlette deprecation warning | Real software tests; HTTP responses/completions/embeddings are mocked or injected |
| `node scripts/validate-evaluation-fixtures.mjs` | 15 development cases and 5 anchors validated | Structural correctness only; human review pending |
| `& '.venv/Scripts/python.exe' -m ruff check apps/api scripts` | Passed | Static lint |
| `& '.venv/Scripts/python.exe' -m ruff format --check apps/api scripts` | Failed: 1 file would change, 97 already formatted | [evaluation_service.py](../apps/api/app/domains/evaluation/evaluation_service.py#L129), formatting only; left unchanged |
| `& '.venv/Scripts/python.exe' -m mypy` | Passed, 47 source files | Static backend typing |

Earlier execution in this same conversation, before this read-only assessment, recorded
117 backend tests passed / 8 skipped, 16 browser tests passed, and passing frontend
typecheck/lint/build. A separate browser journey with hydration detection passed.
Those runs were **not repeated wholesale for this assessment**. The eight skips comprised
five infrastructure cases, two PostgreSQL concurrency cases, and one Windows symlink case.
They are not pgvector, Redis, S3, or live-model acceptance evidence.

[Test database setup](../apps/api/tests/conftest.py#L17) defaults to isolated SQLite without
`TEST_DATABASE_URL`. [Browser setup](../scripts/serve_smoke_api.py#L126) injects deterministic
extraction, analysis, and embedding functions. CI defines PostgreSQL/infrastructure jobs,
but a [workflow definition](../.github/workflows/ci.yml) is not evidence those jobs passed.
Docker is neither required nor proposed for the internship plan.

### Historical model artifact inspected

[Saved Gemini report](../.cache/rag-gemini-20261021-144143.json), timestamp
`2026-10-21T09:42:24.161905+00:00`, records:

- Gemini `gemini-2.5-flash` and `gemini-embedding-001`, 1024 dimensions.
- 3 predictions / 15 cases; all three have exact-citation validity recorded.
- Successful cases SF-001, SF-002, SF-004 are all classified `IN_SCOPE`.
- 8 HTTP 429 failures and 4 HTTP 503 failures.
- Classification and held-out retrieval quality fields are null; latency is absent.
- Dataset hash matches the current [ShopFlow fixture](../datasets/eval/shopflow-v1.json):
  `a5b34953a6449d327acce0e82f577f9d82ae8648d5a7d918c49b86abf6236277`.
- Artifact SHA-256:
  `6f3a0a72f29fb789d9f58a5bbc2a338bb7ba02bca277c0695bf2195ffcbcc9bb`.

This supports a **historical partial provider-result record**, not independently reverified
live success, live extraction, or a full application journey. Three valid citations do
not mean three semantically correct classifications, nor 100% model reliability. The
artifact lives under ignored local cache and may not accompany a submission checkout.
The documented Neon HTTP 403 is a historical documentation claim; no independent Neon
result artifact was verified in this assessment.

## Detailed assessment

### 1. Real LLM-based requirement extraction — high gap

**Source/functions:** [extraction.py](../apps/api/app/domains/sources/extraction.py#L52):
`source_batches`, `enqueue`, `run_extraction`;
[ai_gateway.py](../apps/api/app/ai_gateway.py#L57): `NeonGateway.complete`,
`GeminiGateway.complete`; [operation_jobs.py](../apps/api/app/jobs/operation_jobs.py#L35):
worker dispatch.

**Implemented:** queued provider-backed extraction; frozen source, prompt and model
configuration; bounded overlapping passages; exact-source citations; deduplication;
checkpointed batches; atomic publication of draft requirements, never automatic approval.

**Mocks/fixtures:** ordinary tests inject completion functions.
[Browser fixture_extraction](../scripts/serve_smoke_api.py#L126) recognizes synthetic input;
the showcase seed creates manual requirements, not LLM-extracted ones.

**Actually tested:** [test_extraction.py](../apps/api/tests/test_extraction.py#L43)
passed in the focused suite: citation rejection, duplicate delivery, cancelled work,
batch overlap, checkpoint resume, failed later batch, consent/revocation.
Gateway tests mock HTTP transport. No fresh real extraction was run.

**Missing / improvement:** demonstrate one fresh synthetic document through the actual
gateway and worker; preserve operation/source/model IDs, accepted/rejected draft review,
and extraction omission/unsupported-proposal counts. Add a gold atomic-requirement set.
A provider adapter and successful fixture extraction do not establish model extraction quality.

### 2. Parsing, chunking, source provenance — medium gap

**Source/functions:** [source_parsers.py](../apps/api/app/domains/sources/source_parsers.py#L32):
`validate_original`, `parse_original`;
[source_jobs.py](../apps/api/app/jobs/source_jobs.py#L58): `run_parse`;
[source_models.py](../apps/api/app/domains/sources/source_models.py#L34):
`DocumentVersion`, `SourceSpan`, `DocumentChunk`;
[extraction.source_batches](../apps/api/app/domains/sources/extraction.py#L52).

**Implemented:** PDF pages, DOCX body/table paragraphs, UTF-8 TXT/Markdown lines;
private immutable originals, SHA-256 checks, locators and span-relative character offsets.
Persisted chunks are 2000 characters with 400 overlap. Extraction independently creates
1000-character windows with 200 overlap and bounded JSON batches.

**Mocks/fixtures:** upload API tests often use in-memory storage; browser documents are
synthetic. Parser libraries are real, not mocked by the implementation.

**Actually tested:** earlier full suite covered source upload/idempotency, malformed
input, project access, immutable history and storage recovery in
[test_sources.py](../apps/api/tests/test_sources.py),
[test_source_guards.py](../apps/api/tests/test_source_guards.py), and
[test_source_recovery.py](../apps/api/tests/test_source_recovery.py).
Focused extraction overlap/Unicode tests were rerun now.

**Missing / improvement:** no scored parsing/requirement-recall corpus for complex PDFs,
headers, tables, or long requirements. No OCR, correctly reported as unavailable.
Persisted document chunks are not the retrieval unit used for approved-scope analysis.
Document the two chunking layers and measure boundary failures before changing sizes;
include a real synthetic PDF and DOCX in the evidence pack.

### 3. Embedding generation and pgvector retrieval — high gap

**Source/functions:** [gateway embed_many](../apps/api/app/ai_gateway.py#L101);
[embed_bounded](../apps/api/app/grounded_analysis.py#L156),
`run_analysis`, `cosine_similarity`, `rank_candidates`;
[RequirementEmbedding](../apps/api/app/requirement_models.py#L69);
[migration 0016](../apps/api/alembic/versions/0016_hybrid_retrieval.py).

**Implemented:** batched real-provider adapter paths, count/dimension/finite-value checks,
1024-dimensional cache keyed by project/version/provider-model; Vector storage on PostgreSQL,
JSON on SQLite. Approved baseline vectors are loaded into Python and ranked by exact cosine.

**Mocks/fixtures:** gateway tests use MockTransport; ranking tests use fixed/toy vectors.
The historical artifact records provider embedding use but does not test PostgreSQL search.

**Actually tested:** vector validation, order restoration, caching, scoped analysis, and
zero-lexical-overlap retrieval wiring passed. The latter uses fixed vectors and proves
fallback mechanics, not learned semantic relevance.

**Missing / improvement:** **no SQL cosine-distance search or vector index query path found**;
pgvector storage is not pgvector retrieval. Implement a scoped exact SQL distance query
first, compare IDs/scores against Python, test foreign-project exclusion in a dedicated
PostgreSQL database, and record timings. ANN indexing is not necessary at this scale.
Retain SQLite/Windows operation as an explicitly separate runtime.

### 4. BM25 lexical retrieval — medium gap

**Source/functions:** [tokens and bm25_ranking](../apps/api/app/grounded_analysis.py#L131).
**Implemented:** casefolded word tokens, small query stop-word set, term frequency,
document frequency, smoothed IDF, length normalization; k1=1.2, b=0.75;
top-40 positive scores and deterministic ID tie-breaking.

**Mocks/fixtures:** the algorithm is real; test documents are tiny synthetic examples.
**Actually tested:** [ranking/diagnostic tests](../apps/api/tests/test_grounded_analysis.py#L167)
passed and evaluator tests preserve method-specific rankings.

**Missing / improvement:** no independent BM25 reference parity test, measured tokenization
tradeoff, or relevant real-model experiment. Production searchable text repeats title,
content and source quote; evaluator text uses the quote only. Align or explicitly compare
those document representations. Measure Recall@1/3 and MRR on a corpus larger than k.

### 5. Reciprocal rank fusion — medium gap

**Source/functions:** [rank_candidates](../apps/api/app/grounded_analysis.py#L222),
[fuse_candidates](../apps/api/app/grounded_analysis.py#L284).
**Implemented:** sum of 1/(60+rank) over lexical/dense lists; union of candidates,
deterministic ties, top-five output and separate scores/ranks.

**Mocks/fixtures:** toy vectors deliberately control ordering.
**Actually tested:** distinct lexical/semantic ranks and ablation result lists pass in
[test_grounded_analysis.py](../apps/api/tests/test_grounded_analysis.py#L167).

**Missing / improvement:** no demonstrated gain over either constituent. Five requirements
with top-k=5 mean successful dense/hybrid retrieval returns the entire corpus, making
Recall@5 non-discriminative there. Add plausible distractors, report top-1/top-3/MRR/nDCG,
and retain cases where fusion loses. Do not describe RRF scores as confidence probabilities.

### 6. Grounded change classification — high gap

**Source/functions:** [decompose_request](../apps/api/app/grounded_analysis.py#L109),
[run_analysis](../apps/api/app/grounded_analysis.py#L388),
[analysis routes](../apps/api/app/domains/analysis/analysis_routes.py).
**Implemented:** up to ten exact ordered, non-overlapping Unicode spans; approved
baseline/project filtering; hybrid evidence; five-class proposals; no-evidence fallback;
non-actionable success and per-segment partial outcomes.

**Mocks/fixtures:** [analysis_service.classify](../apps/api/app/domains/analysis/analysis_service.py#L21)
is an exact currency fixture, not the general classifier. Manual proposals are user labels.
Browser and worker tests inject model outputs.

**Actually tested:** valid/invalid citations, isolation, cancellation, Unicode span fidelity,
partial results, no-actionable requests, malformed decomposition, and retries passed.
Historical successful classifications cover only IN_SCOPE.

**Missing / improvement:** no demonstrated full five-class live behavior or decomposition
accuracy. Dense retrieval supplies candidates even for irrelevant inputs; absence of lexical
overlap does not force abstention. Measure both retrieval and evidence-conditioned decisions,
especially plausible but irrelevant passages and missing policy.

### 7. Structured output validation — medium gap

**Source/functions:** [Extracted/Proposal](../apps/api/app/domains/sources/extraction.py#L39),
[Output/RequestDecomposition](../apps/api/app/grounded_analysis.py#L81),
gateway `complete` methods.

**Implemented:** Pydantic extra-field rejection, length/count limits, enum labels, strict
span integers, JSON parsing, exact-one classification check after parsing, output-size guards.
Gemini requests JSON MIME type/temperature zero; Neon requests text completion without a
provider-native JSON schema. Application validation remains authoritative.

**Mocks/fixtures:** malformed payloads are injected; valid JSON is assembled by test providers.
**Actually tested:** invalid embeddings/quotes, invalid/overlapping spans and validation
failure paths in the focused suite.

**Missing / improvement:** no comprehensive extra-key/missing-key/truncation/empty-output
matrix or live schema-valid rate. No schema-repair loop; retries are not schema-guided repair.
Measure first-attempt and final validity separately, preserving failure denominators.
Only add bounded repair if evidence justifies it.

### 8. Citation validation and hallucination mitigation — high gap

**Source/functions:** [extraction validation](../apps/api/app/domains/sources/extraction.py#L214),
[validate_citations](../apps/api/app/grounded_analysis.py#L293),
[final finding persistence](../apps/api/app/grounded_analysis.py#L758),
[requirement check_source](../apps/api/app/domains/requirements/requirement_service.py#L134).

**Implemented:** exact supplied passage/quote membership; candidate requirement ID checks;
input-quote checks; invalid classification citations downgrade to INSUFFICIENT_EVIDENCE,
drop unsupported evidence, and preserve only valid input references. Extraction rejects
an invalid batch instead of saving ungrounded drafts.

**Mocks/fixtures:** hallucinated quotes/IDs are fabricated by tests.
**Actually tested:** invalid citation downgrade, no-draft rejection and project-scoped
evidence checks pass. Historical report has 3 exact-citation-valid predictions.

**Missing / improvement:** quote existence is **not entailment**. A model can quote a real
USD sentence while making an unsupported summary or choosing the wrong label. The pipeline
does not independently establish semantic support. Add real-quote/wrong-claim negatives,
negation and exception cases, human support annotations, and a claim-support metric.
Do not market substring checks as eliminating hallucination.

### 9. Human review and approval — low gap

**Source/functions:** [requirement review](../apps/api/app/domains/requirements/requirement_service.py#L220),
[publish](../apps/api/app/domains/requirements/requirement_service.py#L377),
[finding decide](../apps/api/app/domains/analysis/analysis_service.py#L116);
[review/baseline models](../apps/api/app/requirement_models.py#L117).

**Implemented:** cited drafts, lead-controlled approval, immutable published revisions,
append-only decision records, expected-version/status concurrency, and server authorization.
AI proposals remain distinct from reviewer decisions.

**Mocks/fixtures:** browser users/data are synthetic; complete showcase decisions are scripted.
**Actually tested:** earlier full suite includes requirement approval, ungrounded rejection,
member/lead separation, revision/baseline preservation and stale decisions; 16 prior browser
tests include the review-to-report journey.

**Missing / improvement:** no empirical reviewer-agreement or correction study. Show one
actual reviewer correcting a model proposal and preserving the original run; do not call
seeded approvals an independent labeling exercise.

### 10. Evaluation datasets and metrics — critical gap

**Source/functions:** [shopflow-v1.json](../datasets/eval/shopflow-v1.json),
[evaluation.py](../apps/api/app/domains/evaluation/evaluation.py#L44): classification/retrieval/abstention
metrics, `_human_reviewed_held_out`, `evaluate_fixture`;
[fixture validator](../scripts/validate-evaluation-fixtures.mjs).

**Implemented:** 15 cases, one development family, five requirements; class counts 4/3/3/2/3.
Metric implementations include per-class precision/recall/F1, macro metrics/confusion,
Recall@1/3/5, MRR/nDCG/hit rate, abstention, coverage, citation validity and latency.
Classification quality is withheld for incomplete or non-reviewed held-out results.

**Mocks/fixtures:** tests supply fake completions/vectors; the held-out-gate test relabels a
temporary copy to test code behavior, not to create a genuine independent test family.
**Actually tested:** all six evaluator tests and structural validator passed now.

**Missing / improvement:** no human-adjudicated held-out family, extraction benchmark,
uncertainty analysis or credible ablation result. Evaluator bypasses document parsing,
extraction, approval, DB retrieval and request decomposition; its direct classification
test is not end-to-end evaluation. Review gates are metadata checks, not proof reviewers
actually reviewed. See [evaluation plan](./AI_EVALUATION_PLAN.md) for a feasible evidence design.

### 11. Failure handling and prompt-injection defenses — high gap

**Source/functions:** [gateway retry](../apps/api/app/ai_gateway.py#L42),
[extraction worker](../apps/api/app/domains/sources/extraction.py#L155),
[grounded worker](../apps/api/app/grounded_analysis.py#L388),
[source recovery](../apps/api/app/jobs/source_jobs.py#L173), prompt constants in extraction/analysis.

**Implemented:** three bounded HTTP attempts for selected retryable statuses; capped delay,
45-second HTTP timeout, worker leases/fences, consent/membership rechecks, idempotency,
checkpointed extraction, safe error messages and bounds. Prompts label input as untrusted;
model calls expose no tool execution interface.

**Mocks/fixtures:** HTTP 429/503 retry tests, simulated failures/cancellation, fake queues.
**Actually tested:** focused retry/consent/cancellation/partial tests pass; historical artifact
records actual-looking provider failures, not recovery success. Earlier storage/worker tests
exercise injected failures.

**Missing / improvement:** no dedicated adversarial prompt-injection corpus found. Prompt
instructions alone are not a security guarantee. Transport exceptions are sanitized but
not retried by the HTTP-status loop. Nested worker/HTTP retries can exceed a nominal
logical-call count. Evaluate injected instructions, role spoofing, forged evidence IDs and
valid-but-misleading quotes; measure failure categories without claiming immunity.

### 12. Latency, cost and model observability — medium gap

**Source/functions:** [analysis timing](../apps/api/app/grounded_analysis.py#L388),
[extraction timing](../apps/api/app/domains/sources/extraction.py#L210),
[evaluation latency summary](../apps/api/app/domains/evaluation/evaluation.py#L141),
[AI inspector](../apps/web/src/components/grounded-analysis.tsx#L150).

**Implemented:** worker/stage durations, model names, rankings, hashes, evaluation latency
summaries and provider-failure counts; UI inspection for persisted successful runs.
**Mocks/fixtures:** tests assert timing fields exist/nonnegative; this is not benchmarking.
**Actually tested:** timing metadata assertions pass. Historical Gemini artifact has no latency.

**Missing / improvement:** adapters return strings/vectors and discard token usage, request IDs,
finish reasons and provider model revisions. No monetary cost ledger, cache-hit telemetry,
budget enforcement, queue-delay measurement or complete early-failure timing. Capture usage
and physical attempts; report cost from a dated price snapshot, or explicitly unavailable.
Separate cold/warm cache and successful/failed latency samples.

### 13. Reproducible experiments/configuration versioning — high gap

**Source/functions:** [extraction enqueue](../apps/api/app/domains/sources/extraction.py#L70),
[analysis enqueue](../apps/api/app/grounded_analysis.py#L319),
[evaluation worker](../apps/api/app/domains/evaluation/evaluation_service.py#L33),
[evaluate_fixture](../apps/api/app/domains/evaluation/evaluation.py#L219).

**Implemented:** source/input/config hashes, provider/model identifiers, prompt hashes,
retrieval parameters and dataset hashes. Extraction stores and uses its prompt template.

**Mocks/fixtures:** tests check metadata shape and hash presence.
**Actually tested:** historical dataset hash matches current bytes; focused metadata tests pass.

**Missing / improvement:** analysis stores prompt hashes but executes global PROMPT and
DECOMPOSITION_PROMPT; ranking uses current constants. Evaluation likewise reads the fixture
at execution and calls current evaluator constants. A queued run can therefore report an
enqueue-time snapshot while executing changed code. No code revision/dirty-tree identity,
lockfile hashes or cache preprocessing version in the run manifest. Freeze executable inputs,
or reject mismatches, and test enqueue → code/config change → execute. Model aliases and
temperature zero do not guarantee identical outputs.

### 14. End-to-end real-model functionality — critical gap

**Source/functions:** [operation dispatch](../apps/api/app/jobs/operation_jobs.py),
[local worker](../scripts/local_worker.py),
[extraction](../apps/api/app/domains/sources/extraction.py),
[analysis](../apps/api/app/grounded_analysis.py),
[report service](../apps/api/app/domains/reporting/report_service.py).
**Implemented:** connected routes/workers and an optional external-model path exist.
**Mocks/fixtures:** browser API explicitly substitutes providers; complete showcase is manual.

**Actually tested:** prior 16 browser tests verify app workflow with synthetic providers.
The historical evaluator records partial direct classification results; it does not prove
source upload → real extraction → reviewed baseline → real analysis → decision → report.

**Missing / improvement:** record one uninterrupted real-provider vertical slice with a
fresh synthetic document, real persisted IDs, exact source evidence, model metadata,
review correction, and downloadable snapshot. Then exercise all five categories and show
errors honestly. No such live run was performed during this read-only assessment.

### 15. Code quality, tests and architectural ownership — medium gap

**Source/functions:** [gateway](../apps/api/app/ai_gateway.py),
[services/workers](../apps/api/app/grounded_analysis.py),
[test suite](../apps/api/tests), [CI](../.github/workflows/ci.yml),
[plan](../IMPLEMENTATION_PLAN.md).
**Implemented:** separated API/domain/model layers, injectable provider boundaries,
generated frontend types, bounded workers and useful negative-path tests.
**Mocks/fixtures:** injection is deliberate and appropriate for CI; it does not excuse missing
external acceptance. Assertions on mocked responses are weaker than semantic evaluations.

**Actually tested:** 44 focused tests and lint/mypy pass now. Format check fails one file.
Earlier full/browser/static results are identified separately above.

**Missing / improvement:** no remote CI run was inspected; an uncommitted tree and ignored
historical artifacts weaken reproducibility. Large analysis/evaluation functions increase
audit burden, but refactoring is lower priority than evidence. Have the candidate explain
RRF numerically, quote-valid versus supported, stale-run fencing, evaluation leakage and
the actual database retrieval path. Source volume or agent-assisted code generation alone
does not establish personal ownership.

## Five highest-impact improvements, in order

1. **Prove a real-model vertical slice.** Synthetic document → actual extraction →
   human-corrected approval → real analysis → reviewed report. Save IDs, sanitized model
   metadata, failures and elapsed times. Exit: independently replayable evidence, no test
   provider substitution. Include five-class cases, not just the currency fixture.
2. **Build a small, honest held-out evaluation with nontrivial retrieval.** Human-review
   development labels; add separate fictional project families with distractors well beyond
   k=5; freeze held-out families. Compare lexical/dense/hybrid on identical cases and report
   coverage, error analysis and uncertainty. Exit: actual artifacts, not invented scores.
3. **Measure grounding and injection failure modes.** Test real quotes supporting wrong
   claims, negation, missing policy, instruction-bearing source text and cross-project IDs.
   Exit: adjudicated support/safety cases, explicit failure counts, regression tests.
4. **Make run snapshots truthful and reproducible.** Execute frozen prompt/config inputs or
   fail on mismatch; version embedding preprocessing/cache keys; include code and fixture hashes.
   Exit: enqueue-versus-execution drift test and a sanitized portable experiment manifest.
5. **Demonstrate the claimed vector stack and instrument its tradeoffs.** Add or explicitly
   defer PostgreSQL SQL similarity retrieval; verify against the exact Python reference using
   a dedicated non-production pgvector database, without Docker. Record cold/warm latency,
   provider usage and cost availability. Exit: measured, scoped query results or an honest
   “Python exact cosine; PostgreSQL storage only” claim.

Do not spend the remaining internship effort on billing, multi-tenancy, more CRUD screens,
or an ANN index without a demonstrated need. See [evaluation plan](./AI_EVALUATION_PLAN.md)
and [final demo plan](./FINAL_DEMO_PLAN.md) for evidence-first execution and presentation.
