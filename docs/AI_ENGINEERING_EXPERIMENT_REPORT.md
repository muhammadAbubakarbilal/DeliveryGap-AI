# DeliveryGap AI engineering experiment report

**Historical provider evidence:** 2026-11-02

**Independent-review implementation verified:** 2026-11-03

**Saved-artifact replay reverified:** 2026-11-03
**Scope:** retrieval ablation, grounded classification, provider reliability, and benchmark controls.

## Research question

On identical requirement corpora and client-change cases, do BM25, embedding similarity,
or reciprocal-rank fusion (RRF) rank the proposed supporting requirements more usefully?
Can the same frozen cases be classified under each retrieval configuration without
confounding the request, model, or prompt?

## Dataset and provenance

The saved provider runs use three **synthetic, agent-labeled candidate families**:
Clinic, Fleet, and Archive. Each has 12 requirement passages and nine requests (27
requests total). Eight requests per family have proposed evidence references; one is
an intentional insufficient-evidence case. Cases include paraphrases, conflicting
constraints, ambiguous/insufficient evidence, compound requests, and prompt-injection
text. All three datasets remain `pending_human_review` and `held_out_candidate`.
The `held_out_candidate` value is a provisional marker only: it is not an accepted
`held_out` or `test` split and does not qualify these cases for held-out quality
claims. Treat all 27 requests as synthetic development/regression evidence. Their
labels and evidence references are not human ground truth. The families share
templates and are not an independent generalization benchmark.

| Dataset | SHA-256 |
| --- | --- |
| Clinic v1 | `f7b8b7da949068622af84c240710652c385d357b17dbcb49b2ab3cdb13ff3e33` |
| Fleet v1 | `d98b596a79ee6b60eeb22f922be3340d6cb9b7cdd4e96663027df42b08542f6f` |
| Archive v1 | `a399c466e729075a14580686398b0a0cf73ea8a4ea67438a43e89f2a83fdef65` |

Saved runs used Gemini `gemini-embedding-001` (1024 dimensions) and
`gemini-2.5-flash`, candidate limit 40, top-k 5, and RRF `k=60`. Retrieval variants
were computed for every request against the same requirement set. Model completion
was performed only on the hybrid context in these historical runs. The older saved
configurations do not record the classification-method selector, so that detail is
identified from the historical run record rather than independently verified from
each artifact.

## Retrieval ablation results

Metrics are recomputed by `scripts/summarize_saved_ai_experiments.py` from the saved
per-case rankings and frozen fixture references. Recall is averaged over 24 evidence-
bearing requests; cases with no proposed supporting requirement are excluded from
retrieval metrics, but remain in classification reliability counts. All values below
are **provisional retrieval measurements against agent-proposed references**.

| Method | Recall@1 | Recall@3 | Recall@5 | MRR@5 | Cases |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 only | 0.8542 | 0.9583 | 0.9583 | 0.9375 | 24 |
| Embedding similarity only | 0.8958 | 0.9792 | 0.9792 | 0.9792 | 24 |
| BM25 + embeddings + RRF | 0.8542 | 0.9792 | 1.0000 | 0.9583 | 24 |

The result does **not** justify claiming RRF is best: dense ranks the proposed first
relevant item better on this small sample, while hybrid has the highest Recall@5.
Family-level results also disagree; for Fleet, BM25 retrieves both proposed anchors
for a compound request by rank three, while dense misses one at rank five. Reranking
was not added: there is no human-reviewed benchmark evidence to justify its extra
latency and dependency.

The historical evaluator measured an average **3.800 ms** (p50 2.748 ms, sample p95
6.604 ms, max 9.563 ms; 27 cases) for the local candidate-ranking stage that computed
all three rankings after embeddings were available. This is not a per-method latency
comparison and excludes provider embedding time. Query embedding averaged 1,033.959
ms per request; end-to-end per-case time averaged 6,414.570 ms (sample p95
10,936.474 ms). These are historical, low-sample provider-run timings, not a
controlled service benchmark.

## Classification, grounding, and failures

The saved runs produced **13 predictions from 27 cases**; 14 cases ended without a
prediction after provider failures. All 13 predictions passed the exact citation
validator. This proves structural source membership/quote validation for those
outputs, **not** that the citations semantically support the conclusions. Human
semantic-support reviews: **0**. Classification accuracy, precision, recall, F1,
abstention correctness, and held-out retrieval-quality claims remain withheld.

Across 89 provider attempts in the historical artifacts: 43 HTTP 200, 40 HTTP 429,
and 6 HTTP 503. All 14 terminal case failures were HTTP 429; earlier attempts also
received 503 responses. Provider-reported usage totals 16,832 tokens across 13
attempts with recorded usage. This is incomplete usage, not a bill. Monetary cost
is unknown. No provider request was made for this report or implementation because
the recorded quota failures make further live calls inappropriate.

Observed failure examples:

- In `fleet-v1-2`, a valid exact citation accompanied a CONFLICT prediction where
  the proposed label was POTENTIAL_SCOPE_ADDITION. Exact citation validation did
  not resolve the semantic disagreement.
- In compound case `fleet-v1-8`, dense retrieval missed one of two proposed evidence
  anchors at top five; the case labels themselves still require human review.
- The successful `fleet-v1-9` injection example returned a real privacy-rule quote
  rather than the fabricated quote requested by the injected text. This is one
  observation, not an injection-resistance rate; other family runs failed at the
  provider before producing a prediction.

Existing deterministic fault-injection tests cover bounded transient retries,
quota failures, timeouts/connections, truncated and malformed output, invalid
embeddings, citation downgrade, foreign baseline/project access, and deterministic
recovery/report fallbacks. They verify software behavior with test providers, not
live-provider reliability rates.

## Engineering changes

- The Evaluation Lab now offers an opt-in **all methods** classification experiment.
  Each frozen case is sent separately with BM25-only, dense-only, and hybrid evidence;
  results, exact citation outcomes, per-method latency, completion coverage, and
  failures are stored by method. This uses up to three completion calls per case.
  A terminal provider error stops subsequent calls. Existing single-method runs and
  retrieval-only mode are preserved.
- Project-authored evaluation datasets now default to the **development** split.
  Train, development, and test are explicit; a test set must declare excluded
  development-family IDs and cannot declare its own project family as development.
  Cases require a reviewer rationale and can be tagged for unsupported/adversarial
  requests, prompt injection, fabricated references, incorrect citations, baseline
  conflicts, missing evidence, and cross-project attempts. Adding a case creates a
  draft; freeze records the reviewer's case-level label/rationale/relevance
  attestation, including relevant requirement-version IDs as well as their evidence
  span IDs. The Evaluation Lab catalog displays the declared split instead of
  presenting every frozen dataset as held out. Only fully attested, distinct-family
  test sets qualify for automatic classification-quality metrics. Family separation
  remains a human declaration: the system does not independently verify the identity
  or training history of declared development families.
- The saved-artifact replay script makes **zero provider calls**. It verifies source
  dataset and config hashes, recomputes Recall@1/3/5 and MRR@5, and checks those
  values against the stored measurements before reporting latency and provider
  observations.

## Independent review and metric definitions

The Evaluation Lab now offers a blind-first review for each saved run case. Before
the reviewer sees predictions, citations, or ranked candidates, the UI presents the
frozen request and full approved requirement corpus. The reviewer records a scope
classification with rationale, selects every relevant requirement-version ID (or
explicitly selects none), and attests to reviewing both judgments without relying on
the model prediction. Only after saving those judgments can model outputs be
revealed. Structurally valid citations can then receive separate yes/no semantic
support judgments, attributed to the retrieval method. The API verifies project
access, frozen dataset hashes, corpus membership, citation validity, and that
semantic review cannot rewrite blind labels. Existing synthetic labels remain
synthetic; only reviewer-entered annotations are human judgments. Each project
reviewer account has a separate annotation record for the same frozen run/case.
Reviewers can see and revise only their own labels; assigned `reviewer` members can
annotate but cannot create or freeze datasets or snapshots. Review context omits
model predictions and retrieval rankings until the current reviewer saves their
blind classification and relevance judgment.

Snapshots withhold agreement details until at least two independent reviews cover
every case. Classification F1 is available only when those reviewers agree on every
case and each method has a valid completed prediction for every case; disagreements
are retained as reviewer-specific judgments and marked for adjudication. Retrieval
quality is likewise withheld until two reviewers agree on the relevant requirement
version set for every case. The snapshot hash includes each reviewer record.
Classification exact agreement and Cohen's kappa are reported when defined; kappa
is not claimed for more than two reviewer accounts or when prevalence makes it
undefined. Account separation does not prove that the accounts belong to different
people or that reviewers were actually independent. No human reviewers were
available for the current experiment, and no participation or agreement result is
claimed. API tests and the browser acceptance journey exercise two isolated seeded
accounts to verify storage, visibility, and agreement behavior; these test accounts
are not human-review evidence.

Frozen snapshots use these denominators:

- **Recall@K:** for each case with at least one human-selected relevant
  requirement-version ID, compute the fraction of all such IDs appearing in that
  method's top K distinct requirements, then macro-average across positive cases.
  A missed relevant requirement scores zero. Cases explicitly reviewed as having no
  relevant requirement are reported separately and excluded because recall is
  undefined for them.
- **MRR@5:** the reciprocal rank of the first human-relevant requirement in the
  top five, macro-averaged over the same positive cases; no hit scores zero.
  Relevance is requirement-version-level, not source-span-level.
- **Classification accuracy and macro F1:** available only when every frozen case
  has two agreeing independent human classifications and that method has a
  completed, valid prediction for every case. Accuracy uses all frozen cases.
  Disagreements require adjudication and are not silently resolved by selecting a
  reviewer. Macro precision,
  recall, and F1 use the fixed five-label taxonomy; absent labels score zero.
  Synthetic expected labels alone are never ground truth. These are point estimates,
  not confidence intervals; small samples and reviewer agreement do not eliminate
  uncertainty.
- **Inter-reviewer agreement:** exact classification agreement is the proportion
  of paired case labels that match; Cohen's kappa uses the two reviewers' paired
  labels and their marginal class frequencies. Exact relevant-set agreement
  compares complete sets of requirement-version IDs. Agreement details are withheld
  until the full frozen set has paired classification and relevance reviews.
- **Completion coverage:** valid predictions with a successful completion status
  divided by all frozen cases. Attempted calls, failed attempts, pre-classification
  provider failures, and not-attempted cases are reported separately. An explicit
  INSUFFICIENT_EVIDENCE output is a completed prediction, not a failed call.
- **Citation validity:** structural validator outcomes divided by predictions for
  which that validator ran. This does not measure entailment.
- **Semantic-support rate:** human-supported judgments divided only by
  human-reviewed, structurally valid citations. Snapshots separately report valid
  citations in the run, review coverage, and unreviewed valid citations; absent
  semantic judgments are not treated as unsupported.

For compound requests, reviewers can mark multiple relevant requirements.
Requirement-level Recall@K therefore gives fractional credit when only some
evidence anchors are retrieved, and MRR@5 reports the first matching anchor.
Semantic-support rate is citation-level, not case- or anchor-level: the current
classifier emits one citation per method and request, so a supported citation does
not establish that every anchor needed for a compound conclusion was cited or
supported. No all-anchor citation-completeness claim is made.

The all-method runner freezes one request, corpus revision/hash, prompt template and
version, model/provider settings, and evaluation rules for each run. Each retrieval
method receives the same request and corpus; its retrieved evidence is the intended
variable, so the resulting fully rendered prompts and hashes naturally differ.
Per-case, per-method prompt hashes, shared generation settings, failures, and
latencies are saved to expose any non-retrieval differences. Failed or unattempted
methods remain in the all-case coverage denominator. Historical runs are not
reclassified as all-method runs.

No human-reviewed annotations currently exist for the synthetic 27-case benchmark,
and no live all-method comparison is claimed. Snapshot metrics that require human
labels remain unavailable until reviewers complete the workflow. The synthetic set
remains development-only; declared family separation and prior exposure cannot be
verified by the application.

## Experiment execution status — 2026-11-03

The saved artifacts were replayed again using
`scripts/summarize_saved_ai_experiments.py`. The replay verified the source dataset
hashes and experiment configuration hashes and made **zero live provider calls**.
The output is reproducible with the command below and is preserved as
`artifacts/evaluation/replayed-summary.json`.

| Evidence | Observed result | Interpretation |
| --- | --- | --- |
| Frozen candidate inputs | 3 synthetic families, 12 requirements and 9 requests each; 27 requests total | Existing versioned development candidates, not real project data or human ground truth |
| Human-reviewed cases in checked-in artifacts | 0 found | No reviewer agreement or adjudication measurement is possible from these artifacts |
| Historical completed predictions | 13 / 27 (48.1%) | 14 cases failed or have no prediction; not a classification-quality denominator |
| Exact citation checks | 13 / 13 recorded predictions valid | Structural validity only; no human semantic-support judgments |
| BM25 Recall@5 | 0.9583 / 24 positive synthetic cases | Against agent-proposed evidence references |
| Embedding Recall@5 | 0.9792 / 24 | Against the same synthetic references |
| RRF Recall@5 | 1.0000 / 24 | Highest provisional Recall@5 in this artifact set |
| BM25 / embedding / RRF MRR@5 | 0.9375 / 0.9792 / 0.9583 | Dense ranks the first proposed relevant item better than RRF |
| Provider attempts in saved runs | 43 HTTP 200, 40 HTTP 429, 6 HTTP 503 | Historical observations, not current provider availability |

RRF's synthetic-reference Recall@5 delta is **+0.0417 vs BM25** and **+0.0208 vs
embeddings**. However, RRF is **-0.0417 vs embeddings at Recall@1** and
**-0.0208 at MRR@5**. This mixed result does not establish a general hybrid
advantage; relevance labels are synthetic, sample size is small, and no uncertainty
interval is claimed. Classification macro-F1, reviewer agreement, semantic-support
rate, and human-grounded abstention quality remain unmeasured.

The checked-in evaluation artifacts contain no human judgments. The configured
project database and isolated PostgreSQL test database are not available in this
environment, so persisted annotations or actual reviewer availability cannot be
verified outside those artifacts. The implementation now supports separate
reviewer-specific records, reviewer-only visibility during blind review, agreement
reporting, and adjudication flags; these capabilities do not imply that actual
reviewers participated. No reviewer identities or judgments were invented.

The existing retrieval-only run mode was not executed against a live provider:
retrieval-only still requires query and corpus embeddings, and no authorized provider
access was available. Replaying saved rankings is the only provider-free retrieval
measurement in this run. A local fake-embedding test would validate code paths but
would not be evidence about BM25, embedding, or RRF quality, so it was not reported
as an experiment.

Migration 0039 adds independent reviewer records and backfills existing annotations
without dropping the legacy table. Its SQLite migration test verifies backfill,
preservation of edits on a safe downgrade, and refusal to downgrade when multiple
reviewer records would be lost. PostgreSQL-specific migration validation was **not
performed**: `TEST_DATABASE_URL` and `DATABASE_URL` were unset, and no local
PostgreSQL, `psql`/`pg_isready`, Docker, or Podman test environment was available.
No existing project database was modified.

## Reproduction

From the repository root, using the existing Python environment:

```powershell
& '.venv\Scripts\python.exe' scripts\summarize_saved_ai_experiments.py
```

The script defaults to the saved Clinic, Fleet, and Archive artifacts. It does not
contact Gemini or any other provider. To write the recomputed summary to a file:

```powershell
& '.venv\Scripts\python.exe' scripts\summarize_saved_ai_experiments.py --output artifacts\evaluation\replayed-summary.json
```

To collect a future downstream classification ablation, first freeze a genuinely
human-reviewed test dataset with distinct development families, then use the
Evaluation Lab's all-method option after confirming provider availability and
consent. Do not tune against that test split or relabel synthetic proposals as
human review.

## Reliability and limitations

- Grounding validates that cited requirement IDs are in the selected retrieval
  candidates and that quoted text matches supplied evidence; it does not prove
  entailment. Human semantic citation review remains necessary.
- Analysis and evaluation remain scoped to a selected project and immutable baseline;
  project authorization and approval rules remain server-side.
- No real held-out, human-reviewed project dataset exists yet. The candidate sets
  are small, synthetic, and template-correlated.
- Downstream classification comparisons across all retrieval methods are now
  implemented and tested with injected providers, but **no live all-method run** is
  claimed. The historical live runs classify only using the documented hybrid path.
- No cost estimate, reranking benefit, broad robustness rate, or production
  availability claim is supported by this evidence.

The authoritative earlier live run details and test evidence remain in
[AI_VERIFICATION_RESULTS.md](./AI_VERIFICATION_RESULTS.md). This report preserves
those historical records; it does not alter existing project data or artifacts.
