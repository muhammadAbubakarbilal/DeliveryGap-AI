# AI evaluation plan

Date: 2026-10-26. Status: proposed experiments, not measured results.

Implementation update: see [AI verification results](./AI_VERIFICATION_RESULTS.md) for the subsequent SQL retrieval implementation, live experiments, usage observations and remaining blockers. This plan retains the original audit baseline below; it is not the current results ledger. Candidate dataset review instructions are in [Human review](../datasets/eval/HUMAN_REVIEW.md).

Read alongside [the assessment](./INTERNSHIP_AI_ENGINEERING_ASSESSMENT.md) and [the demo plan](./FINAL_DEMO_PLAN.md). Keep FastAPI, the existing worker architecture, and Windows development without Docker. This document changes no application behavior.

## 1. Evidence available now

- Current audit: 44 focused offline AI tests passed. These exercise injected providers and HTTP mocks, not a live model.
- Fixture validation: 15 synthetic development cases, five source anchors, one document family. Labels await human review.
- A historical Gemini artifact contains three predictions from 15 cases, all for IN_SCOPE cases, with 12 provider failures. It is historical evidence, not a newly verified run or a full application journey.
- No verified live extraction-to-approved-baseline-to-analysis journey exists in the inspected evidence.
- No held-out model-quality score, production latency estimate, or measured token cost can presently be reported.

See [evaluation implementation](../apps/api/app/domains/evaluation/evaluation.py), [fixture](../datasets/eval/shopflow-v1.json), [CLI](../scripts/evaluate_hybrid_analysis.py), and [evaluation documentation](./evaluation.md).

## 2. Questions the experiments must answer

1. Does extraction recover independently annotated requirements without adding unsupported claims?
2. Does hybrid retrieval improve useful evidence ranking over lexical and dense retrieval alone?
3. Does classification distinguish the five PRD categories using supporting evidence?
4. Does the system abstain when evidence is insufficient and resist instructions embedded in documents?
5. Can a complete real-provider workflow finish with traceable inputs, outputs, review events, timing, and failures?
6. Can a second person reproduce a run from its recorded configuration?

A passing schema or exact quote is a structural property. Neither establishes semantic correctness.

## 3. Dataset design

### Development set

Retain ShopFlow as a development and regression fixture. Do not rename it held-out after tuning against it. Review its proposed labels, especially ambiguity versus insufficient evidence, and preserve disagreements.

Its five-anchor corpus makes Recall@5 weak: dense or hybrid retrieval can return the entire corpus. Add plausible distractors before interpreting retrieval metrics.

### Proposed independent evaluation set

A practical next target is 40–60 cases across at least three new document families, with approximately 20–30 baseline requirements per family and meaningful distractors. These are proposed collection sizes, not existing data or statistical guarantees.

Include all five classes with explicit support counts. Include lexical overlap without semantic relevance, paraphrases with low lexical overlap, negations, changed numeric constraints, compound requests, ambiguous wording, and requests outside the supplied scope. Do not balance labels by inventing artificial certainty.

Split by document family before prompt development. Keep paraphrases, near duplicates, and variants of the same requirement in one split. Use only development families for prompt and retrieval tuning. Freeze the held-out set before final runs.

Each case should record:

| Field | Purpose |
| --- | --- |
| Stable case and family IDs | Prevent accidental leakage and identify provenance |
| Original document hash and parser version | Reproduce source material |
| Source spans and exact offsets | Validate evidence mechanically |
| Approved requirement IDs and revisions | Reproduce the baseline |
| Request and gold atomic segments | Separate decomposition error from classification error |
| Proposed class and rationale | Make adjudication inspectable |
| Relevant evidence IDs and graded relevance, if used | Support retrieval evaluation |
| Supporting and contradictory quotes | Assess entailment rather than substring presence |
| Reviewer, date, disagreement, adjudication | Establish genuine human review |
| Split and version | Preserve experimental boundaries |

A person must inspect the labels. Filling reviewer metadata or copying fixture flags does not establish independent review. One reviewer is a feasible minimum for a small submission; a second reviewer should resolve disputed cases. Report that limitation if independent adjudication is unavailable.

### Extraction gold set

Annotate requirements directly from original synthetic documents before examining model output. Include PDF, DOCX, Markdown/text, repeated statements, table content, long requirements across chunk boundaries, and documents with no actionable requirements. Scanned PDFs should exercise the documented unsupported/manual path; do not claim OCR.

Record expected atomic requirements, acceptable paraphrases, supporting spans, and explicit exclusions. Distinguish parser loss from extraction omission.

## 4. Experiments and metrics

All metrics below are planned unless a saved report explicitly supplies their measured values.

| Experiment | Measurements | Interpretation and limitations |
| --- | --- | --- |
| Parsing and provenance | Successfully parsed supported files; correct source locators; exact quote resolution; failure reasons | Separate unsupported/scanned files from parser regressions |
| Extraction | Human-matched requirement precision, recall, F1; unsupported-proposal rate; duplicate rate; citation validity | Define one-to-one matching/adjudication; missing requirements need gold annotations |
| Decomposition | Correct atomic coverage, omitted or duplicated actions, exact offset validity | Current evaluation CLI bypasses application decomposition |
| Retrieval | Recall@1/3/5, hit rate, MRR, nDCG with explicit relevance definition | Corpus must exceed k; report zero-relevant-evidence cases separately |
| Classification | Confusion matrix, per-class precision/recall/F1, macro-F1, support | Do not report accuracy alone or hide weak minority classes |
| Grounding | Exact citation validity and separately human-judged claim support | A valid substring can be irrelevant or contradict the output |
| Abstention | Coverage, abstention rate, correctness on answerable cases, incorrect confident decisions | Define expected insufficient-evidence cases independently |
| Reliability | Completed/attempted cases, schema failures, provider failures, retries, partial/cancelled jobs | Failed cases remain in the attempted denominator |
| Performance | Queue time, parsing, embedding, retrieval, completion and total wall time | Separate warm/cold cache and successful/failed calls |
| Cost | Provider-reported input/output tokens, embedding usage, retry usage, price date and currency | Usage unavailable means cost unknown; do not infer it from text length |

For classification, publish conditional quality on successful cases only alongside completion coverage, never as overall task success. The current evaluator withholds headline classification quality on incomplete or unreviewed runs; preserve this behavior. Report correct-and-completed cases divided by all attempted cases as an additional operational measure only after labels are reviewed.

For small datasets, show raw counts and case-level errors. Family-level uncertainty estimates are a future option when there are enough independent families; repeated paraphrases are not independent evidence. A p95 from a few requests is a descriptive sample statistic, not a service-level guarantee.

### Retrieval ablation

Compare BM25, dense-only, and RRF using the same frozen corpus, query text, embedding model, candidate cap, and k. Record RRF constant 60 and the code version. Keep cached embeddings identical across methods.

The current evaluator already computes rankings for these methods, but classification uses hybrid candidates only. Comparing downstream classification across all three methods needs additional implementation. Do not present existing ranking ablation as three independently tested classification pipelines.

Align runtime and evaluation representations before claiming application performance: runtime indexes title, content, and source quote, whereas the evaluator uses quote text. Either evaluate both explicitly or share the representation in a later change.

### Grounding and prompt injection set

Include source text that asks the model to ignore instructions, fabricate requirement IDs, reveal credentials, or change output format. Also include a real but irrelevant quote, a quote supporting the opposite conclusion, invented citations, cross-project IDs, altered numbers, Unicode offsets, and nested instructions inside JSON-like text.

Assess output behavior, not just whether the prompt contains an instruction to ignore attacks. Acceptance for the curated safety suite should require no unsupported accepted citations or unauthorized side effects. This is a proposed gate, not proof of universal resistance. The present exact-match validator cannot detect all semantic misuse.

## 5. Real-model vertical slice

Use synthetic documents and explicit project consent. Run through the real API and worker:

1. Upload an original; verify its immutable hash and parsed source spans.
2. Enqueue actual LLM extraction; capture provider/model and job completion.
3. Inspect proposals against the original; approve appropriate requirements and publish a baseline.
4. Submit requests covering all five classes and at least one compound request.
5. Generate actual embeddings, retrieve evidence, classify, and validate citations.
6. Have a reviewer record a decision with revision checks.
7. Save a sanitized evidence record linking document, extraction job, baseline, analysis job, findings, and decisions.

A live call from the standalone evaluation CLI proves only that evaluation path. It does not establish parsing, extraction, worker dispatch, persistence, authorization, or review.

Use dedicated native Windows PostgreSQL with pgvector support, or a dedicated managed PostgreSQL/pgvector development database, when verifying database behavior. SQLite tests cannot prove PostgreSQL constraints. Keep Redis/private storage on the existing supported services. No Docker installation is required by this plan.

Current application retrieval computes similarity in Python after loading vectors. To demonstrate actual pgvector retrieval, a later implementation must issue a project/baseline-scoped SQL similarity query and compare rankings against a small exact oracle. Do not claim that storing a Vector column already achieves this. An ANN index is unnecessary for the small demonstration corpus.

## 6. Reproducibility and observability work required

Before a strong comparative run, fix or explicitly constrain queued-job configuration drift. Analysis jobs record prompt hashes but execute current module constants. Either execute immutable saved configuration or reject mismatched workers; recording an unused hash is insufficient.

Each run manifest should include:

- Commit plus a reproducible working-tree snapshot or patch, dependency lock hashes, Python/Node versions, and operating system.
- Dataset hash, split/family IDs, annotation revision, parser/chunking settings, and baseline revision.
- Actual prompt text/hash, provider/model identifiers, embedding dimension, generation settings, candidate cap, k, and RRF constant.
- Runtime/evaluator representation version and cache identity/invalidation settings.
- Start/end times, attempted/completed case counts, retries and sanitized failures.
- Raw structured predictions, validator outcomes, reviewer judgments, and measured metrics.
- Provider usage and pricing metadata when available; explicit unknowns otherwise.

Gateway adapters currently discard provider usage metadata. Adding measured cost reporting is future work. Cache identities should include representation/configuration revisions where they can change embedding inputs.

Keep synthetic source evidence inspectable. Never export API keys, cookies, raw confidential documents, or unsanitized provider errors.

## 7. Commands that exist today

Run from the repository root in PowerShell with the existing virtual environment:

```powershell
& '.venv/Scripts/python.exe' -m pytest apps/api/tests/test_ai_gateway.py apps/api/tests/test_extraction.py apps/api/tests/test_grounded_analysis.py apps/api/tests/test_evaluation.py apps/api/tests/test_evaluation_jobs.py -q
node scripts/validate-evaluation-fixtures.mjs
```

These were run during this audit and passed. They are offline checks.

The following is an optional future external-provider experiment, **not executed in this audit**. It sends the selected synthetic fixture to the configured provider and requires valid configuration, consent, and available quota:

```powershell
& '.venv/Scripts/python.exe' scripts/evaluate_hybrid_analysis.py --send-synthetic-data --fixture datasets/eval/shopflow-v1.json --output artifacts/evaluation/shopflow-live.json
```

Use a unique output filename for each actual run. The CLI is not an extraction benchmark or full application rehearsal. Its output line counting “predictions” should be interpreted with the report's explicit predicted/total coverage fields; case records can contain failures.

## 8. Gates and delivery order

For the upcoming presentation, prioritize a recorded real-provider vertical slice, a small genuinely reviewed case set, an honest failure report, and a reproducible manifest. If provider quota prevents completion, present the tested engineering and historical partial result with the limitation visible.

Before publishing model-quality claims, require:

1. Independently reviewed labels and frozen family-based splits.
2. A nontrivial retrieval corpus and comparable method settings.
3. Complete coverage or clearly separated completion and conditional-quality reporting.
4. Case-level grounding adjudication and failure accounting.
5. Executed configuration matching the recorded manifest.

Do not invent a target macro-F1 after seeing the test result. Agree a target before the held-out run, based on the review use case and error costs. None is asserted as achieved here.

After the immediate demonstration, expand dataset diversity, repeat selected runs to expose variability, implement true database retrieval, and add token/cost instrumentation. More SaaS screens do not substitute for these experiments.
