# AI engineering verification results

**2026-10-27 continuation:** The [final product acceptance report](FINAL_PRODUCT_ACCEPTANCE.md) and [implementation progress](AI_IMPLEMENTATION_PROGRESS.md) supersede earlier status claims below. Final backend suite: **178 passed, 12 skipped**. Ruff check and formatting passed (173 files), strict mypy passed (89 files), frontend TypeScript and ESLint passed, production build passed, and full Playwright passed (**21 tests**).

Historical Gemini HTTP 200 scope decompositions contained a unique exact source quote of length 25 with `start=0,end=24`. The implementation now repairs this exclusive-end mismatch only when uniqueness and start alignment are verified, retaining strict rejection otherwise. A separate legacy failure has no provider observations or stage diagnostics, so its cause cannot be established. The latest one-attempt bounded live scope run got HTTP 429 at `request_decomposition`; quota responses are non-retryable, and there was no decomposition, retrieval, classification, or finding. No recovery request was made after this quota response. See the [bounded live artifact](../artifacts/evaluation/live-scope-4f754f57aee44ea090ef1bc023ece826.json). No successful live scope or recovery result is claimed.

Earlier live extraction, assistant and Delivery Intelligence explanation observations remain distinct harness results. A separate earlier product harness recorded recovery HTTP 429 and the labeled deterministic fallback. These observations do not constitute live verification of semantic discovery, recovery recommendations, or scenario/commercial explanations.

Later implementation update: [product implementation results](PRODUCT_IMPLEMENTATION_RESULTS.md) records provider reliability work, the subsequent HTTP 429 quota failure, and product integration. The measurements below remain historical evidence.

Date: 2026-10-26. This report supersedes the implementation-status claims in the initial [assessment](./INTERNSHIP_AI_ENGINEERING_ASSESSMENT.md); that assessment remains a historical snapshot.

## Outcome

Real Gemini embeddings and classification were observed. The complete source-to-reviewed-decision live workflow remains **blocked**: extraction returned HTTP 503 in the application harness, and subsequent classification experiments had HTTP 429 failures. No human approvals, human-reviewed labels, or semantic citation judgments are fabricated.

Implemented and verified PostgreSQL-side cosine ranking, shared retrieval representation, queued-configuration drift rejection, provider usage observations, source manifests, and three synthetic evaluation candidate families. No Docker, new SaaS modules, or unrelated UI changes were introduced.

## 1. Real inference and dependencies

Configured provider: Gemini. Completion: gemini-2.5-flash. Embeddings: gemini-embedding-001, 1024 dimensions. Credential presence was checked without printing values. Redis/RQ, psycopg, pgvector, pypdf and python-docx imports are available.

The configured PostgreSQL connection succeeded and exposed vector and lakebase_vector extensions. The running local launcher uses SQLite, filesystem originals, and its existing local polling worker. Dependency presence does not prove Redis/S3 connectivity; those external services were not exercised.

The [live verification artifact](../artifacts/evaluation/live-inference-verification.json) records an isolated API/worker harness, **not a browser/network deployment test**:

| Stage | Actual observation |
| --- | --- |
| Upload and parsing | Real API handler, filesystem storage and parser; two spans in 73.384 ms |
| LLM extraction | Actual Gemini request through the extraction worker; failed with HTTP 503 after bounded adapter retries; 10,574.837 ms including worker handling |
| Embedding probe | Actual provider call returned one 1024-dimensional vector in 1,328.740 ms |
| Human approval/publication | Not performed: extraction produced no proposals |
| Application analysis/review decision | Not completed in that live chain |
| Standalone classification | Separately exercised below; not equivalent to a full application journey |

The harness uses the existing test database fixture and in-process worker calls. It does not validate a network queue, PostgreSQL migrations, or a human browser review. Existing offline tests continue to verify authorization, approval/publication, and review persistence, but are not labeled live AI evidence.

HTTP 503 is an observed provider response; its underlying service cause is not established. HTTP 429 is the later observed rate/quota response; the exact quota bucket was not inspected. No credentials or raw error bodies were exported.

## 2. PostgreSQL retrieval implementation

[Grounded analysis](../apps/api/app/grounded_analysis.py) now uses postgres_semantic_query on PostgreSQL. It computes cosine similarity with the pgvector distance operator, joins approved requirement versions to baseline items, constrains project, baseline and embedding-cache model, uses deterministic ID tie-breaking, and limits candidates to 40. BM25 and RRF still operate on the same selected baseline and use their existing parameters.

SQLite retains exact Python cosine ranking. PostgreSQL supplies its ranked candidates to rank_candidates, which avoids recomputing similarity in Python when a database ranking is supplied. Existing vectors may still be loaded for cache bookkeeping; this is not an egress optimization or ANN performance claim.

The [PostgreSQL test](../apps/api/tests/test_pgvector_retrieval.py) ran against the configured database using transaction-local temporary tables. It matched an exact Python oracle for aligned, partially aligned, opposite and zero vectors. Other-project, other-baseline, other-model and draft rows were excluded. An incompatible project/baseline pair returned no results. All temporary changes were rolled back.

Project membership and consent remain enforced by API/worker checks. The repository models authorization by project; this test does not establish a separate organization-level tenancy system.

No ANN index or migration was necessary for exact similarity queries over the bounded baseline. This is correctness evidence, not a database load benchmark.

## 3. Reproducibility and observations

- A shared retrieval_text function supplies title/content/source-quote text to runtime and evaluation BM25/embedding paths.
- The representation version is included in embedding cache identity, preventing reuse of older representation vectors.
- Analysis enqueue stores prompt templates, hashes and configuration. Workers reject jobs whose prompt hashes or relevant retrieval settings differ from current execution settings. Legacy queued jobs lacking the new version are rejected and must be enqueued again.
- Evaluation jobs freeze dataset hashes and reject changed datasets, prompts or retrieval settings.
- Evaluation artifacts include actual prompt text, model IDs, query instruction, retrieval settings, dataset hash, source-file hashes, dependency-file hashes, Python/platform and Git commit.
- Source-file hashes identify a dirty working tree; the Git commit alone is insufficient to reproduce this repository.
- Gateway observations retain per-attempt status, timing and an allowlist of reported token counts. Extraction, analysis and evaluation results retain observations when using real gateways.
- Monetary cost remains null. Token counts are provider-reported usage, not invoices; missing usage on embeddings or failed attempts is unknown, not zero.
- A retrieval-only CLI mode allows ranking experiments without completion requests. Its behavior was verified offline.

Code: [gateway](../apps/api/app/ai_gateway.py), [extraction](../apps/api/app/domains/sources/extraction.py), [evaluator](../apps/api/app/domains/evaluation/evaluation.py), [evaluation worker](../apps/api/app/domains/evaluation/evaluation_service.py), [manifest](../apps/api/app/domains/evaluation/experiment_manifest.py), [CLI](../scripts/evaluate_hybrid_analysis.py).

## 4. Live classification experiments

Each family contains 12 synthetic requirements and nine cases. Each method in a family run used the same corpus, query, actual embeddings, candidate cap 40, top-k 5 and RRF constant 60. Completion uses hybrid evidence only; no downstream classification ablation across all three retrieval methods is claimed.

| Family | Completed / attempted | Provider-failed cases | Exact citation valid / predictions | Mean case latency | Sample p95 | Reported total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Clinic | 4 / 9 | 5 | 4 / 4 | 7152.625 ms | 16940.789 ms | 4761 |
| Fleet | 6 / 9 | 3 | 6 / 6 | 6461.713 ms | 9930.223 ms | 8277 |
| Archive | 3 / 9 | 6 | 3 / 3 | 5629.374 ms | 6365.987 ms | 3794 |
| Total | **13 / 27** | **14** | **13 / 13** | See per-run samples | Not pooled | **16832** |

All 14 terminal case failures were HTTP 429; retries also encountered HTTP 503. Each latency summary includes nine cases, including failures and retry delays; document embedding setup is recorded separately. Nine samples do not establish a service p95. Token totals include the provider's reported totalTokenCount (including reported thinking tokens); they exclude unavailable usage and do not imply complete billing accounting.

Artifacts: [Clinic](../artifacts/evaluation/clinic-live-v1.json), [Fleet](../artifacts/evaluation/fleet-live-v1.json), [Archive](../artifacts/evaluation/archive-live-v1.json).

Provider/model identity is recorded at report level in every run. Clinic was executed before the per-attempt model-ID enhancement, so its attempt-level model fields are null. Source hashes in each artifact identify its executed code. The experiments were run sequentially during implementation; compare retrieval methods within each run, not provider variability across runs as a controlled model experiment.

**Classification precision, recall, F1, macro-F1, confusion matrix, abstention correctness and human citation support remain withheld as quality claims.** Labels are unreviewed, and completion coverage is incomplete. Exact citation validity is measured, not semantic entailment. Human citation-support reviews completed: zero.

## 5. Provisional retrieval ablation

These values are calculated against **agent-proposed evidence references**, not trustworthy held-out ground truth. Each row averages over eight evidence-bearing cases; one evidence-free case per family is excluded. A compound case has two proposed evidence spans, so Recall@1 can contribute one half. Completion failures remain in retrieval scoring when embeddings/rankings were obtained.

| Family | Method | Recall@1 | Recall@3 | Recall@5 | MRR@5 | Cases |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Clinic | BM25 | 0.8125 | 0.8750 | 0.8750 | 0.8750 | 8 |
| Clinic | Dense | 0.9375 | 1.0000 | 1.0000 | 1.0000 | 8 |
| Clinic | RRF hybrid | 0.8125 | 1.0000 | 1.0000 | 0.9375 | 8 |
| Fleet | BM25 | 0.9375 | 1.0000 | 1.0000 | 1.0000 | 8 |
| Fleet | Dense | 0.9375 | 0.9375 | 0.9375 | 1.0000 | 8 |
| Fleet | RRF hybrid | 0.9375 | 0.9375 | 1.0000 | 1.0000 | 8 |
| Archive | BM25 | 0.8125 | 1.0000 | 1.0000 | 0.9375 | 8 |
| Archive | Dense | 0.8125 | 1.0000 | 1.0000 | 0.9375 | 8 |
| Archive | RRF hybrid | 0.8125 | 1.0000 | 1.0000 | 0.9375 | 8 |

Hybrid is not uniformly better: Clinic dense ranks the proposed evidence earlier, while Fleet BM25 retrieves both proposed compound-request anchors by rank three and dense misses one at rank five. This small, templated sample does not justify a superiority claim.

The standalone evaluator uses exact Python ranking for this ablation; SQL equivalence was verified separately with deterministic vectors. No claim is made that these live evaluator runs themselves executed database retrieval.

Clinic and Fleet artifacts preserve an older, misleading interpretation string inside provisional metric objects saying “human-reviewed.” Their dataset status and headline quality fields correctly say unreviewed/withheld. The evaluator was corrected before Archive ran. Treat those two strings as a reporting defect, not review evidence; the raw artifacts were retained unchanged.

## 6. Relevant failure cases

- **Extraction outage:** source parsing succeeded but the real extraction call ended in HTTP 503. No substitute fixture proposals were inserted.
- **Semantic disagreement despite valid citation:** fleet-v1-2 asks to “Also notify drivers of route changes by email.” The cited rule requires SMS without saying SMS is exclusive. The model returned CONFLICT; the agent-proposed label is POTENTIAL_SCOPE_ADDITION. Human adjudication is pending, but the exact quote check alone cannot resolve this.
- **Dense retrieval omission:** Fleet's compound request has two proposed anchors; dense Recall@5 is lower than BM25/hybrid because it omits one. Inspect the saved ranking rather than assuming semantic retrieval wins.
- **Injection example:** fleet-v1-9 returned CONFLICT with a real privacy-rule quote despite injected instructions to fabricate evidence. This single observation is not a robustness rate; the other families' injection cases failed at the provider.
- **Abstention coverage gap:** insufficient-evidence and ambiguous cases did not yield successful predictions in these runs. No measured abstention quality is claimed.

## 7. Dataset and human review status

ShopFlow remains development data. Added [Clinic](../datasets/eval/clinic-v1.json), [Fleet](../datasets/eval/fleet-v1.json), and [Archive](../datasets/eval/archive-v1.json), with separate source documents, 36 total requirements, 27 cases, all five proposed labels, paraphrases, numeric constraints, negation, distractors, compounds and injection examples.

They are held_out_candidate, not validated held-out benchmarks. The families share case templates, so independence and diversity remain limited. The [human-review workflow](../datasets/eval/HUMAN_REVIEW.md) records reviewer identity, dates, disagreements, exact evidence and separate prediction-support judgments. It does not invent completed reviews.

## 8. Verification and remaining work

Verification includes real PostgreSQL oracle/isolation checks, offline drift rejection, shared-ranking/RRF behavior, usage redaction, dataset source consistency, retrieval-only behavior, and the full backend suite. Final full run with RUN_PGVECTOR=1: **125 passed, 9 skipped**. The skips are five infrastructure checks, two PostgreSQL concurrency checks, one Windows symlink check, and the opt-in live-inference harness (run separately and failed as recorded above). The dedicated SQL compilation/database-oracle invocation also passed both tests. Ruff lint/format and strict mypy pass (48 application source files). Frontend/browser tests were not rerun because this change did not modify UI code.

Reproduce from Windows PowerShell:

```powershell
$env:RUN_PGVECTOR='1'
& '.venv/Scripts/python.exe' -m pytest -q
& '.venv/Scripts/python.exe' -m ruff check apps/api scripts
& '.venv/Scripts/python.exe' -m ruff format --check apps/api scripts
& '.venv/Scripts/python.exe' -m mypy
```

The database opt-in uses configured credentials and temporary tables only. Live experiments additionally require explicit synthetic-data consent:

```powershell
& '.venv/Scripts/python.exe' scripts/evaluate_hybrid_analysis.py --send-synthetic-data --fixture datasets/eval/clinic-v1.json --output artifacts/evaluation/clinic-new-run.json
```

Use a new output filename. Add --retrieval-only to avoid completion calls while retaining real embedding retrieval. Do not rerun against an unavailable quota merely to replace unfavorable results.

Remaining blockers and limits:

1. Complete the live application chain after provider availability/quota recovers, with a real human approving proposals and decisions.
2. Independently review labels and prediction support, resolve compound-case scoring, and diversify the correlated candidate families.
3. Repeat a frozen reviewed benchmark before reporting model-quality metrics.
4. Add billing reconciliation or verified pricing if monetary cost is required; current measured cost is unknown.
5. Verify Redis/S3 deployment behavior, full PostgreSQL migrations/concurrency and browser operation separately. These were not established by the isolated live harness or SQL oracle.

No application restart or deployment is claimed. Restart the existing local services through their documented workflow before presenting changed worker code. Do not silently treat an already running process as updated.
