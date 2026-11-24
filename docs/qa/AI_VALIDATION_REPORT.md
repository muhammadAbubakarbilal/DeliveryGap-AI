# AI validation report

**Assessment date:** 2026-11-03
**Evidence classes:** automated tests, synthetic development fixtures, historical saved provider artifacts. These classes are kept separate.

## Checks

| Validation | Status | Evidence |
|---|---|---|
| Structured output and schema validation | **PASS (automated)** | Backend tests exercise malformed/invalid provider output handling and validation paths with mock transports. The later live-provider run is reported separately below. |
| Retrieval implementation/replay | **PASS (saved artifacts)** | Existing replay and benchmark summarization were used; no framework was rebuilt. Retrieval configuration and dataset details are recorded in [AI_ENGINEERING_EXPERIMENT_REPORT.md](../AI_ENGINEERING_EXPERIMENT_REPORT.md). |
| Synthetic fixture structure | **PASS (development only)** | `node scripts/validate-evaluation-fixtures.mjs`: 15 synthetic cases and 5 source anchors passed structural validation. Labels await human review; no model evaluation was run by this validator. |
| Saved retrieval ablation | **PASS (provisional only)** | Existing report records 27 synthetic requests across three families; metrics use 24 evidence-bearing cases and agent-proposed references. |
| Human-reviewed ground truth | **NOT TESTED** | No actual independent human reviewer participation or accepted human-labeled dataset was available. |
| Live model classification comparison across methods | **NOT TESTED** | Historical runs classified only hybrid context; model execution was not performed under all retrieval variants. |
| Live provider reliability under quota/HTTP fault injection | **PARTIAL** | The 2026-11-24 synthetic run observed real HTTP 429 responses and verified the application's deterministic recovery fallback. Controlled provider fault injection, a reliability distribution, and provider quality evaluation remain untested. See the follow-up below. |
| Semantic citation support by independent reviewers | **NOT TESTED** | Human judgments remain unavailable. Structural citation validity must not be presented as semantic support. |
| Prompt-injection safety against live model | **NOT TESTED** | Automated fixture cases only. |

Command executed for the synthetic fixture structural check: `node scripts/validate-evaluation-fixtures.mjs`.

## Historical saved retrieval metrics

The existing experiment report records the following provisional retrieval results, computed against synthetic agent-proposed references (24 evidence-bearing requests):

| Method | Recall@1 | Recall@3 | Recall@5 | MRR@5 |
|---|---:|---:|---:|---:|
| BM25 | 0.8542 | 0.9583 | 0.9583 | 0.9375 |
| Embedding similarity | 0.8958 | 0.9792 | 0.9792 | 0.9792 |
| BM25 + embeddings + RRF | 0.8542 | 0.9792 | 1.0000 | 0.9583 |

These numbers are development evidence, not human-grounded estimates and not evidence that RRF is universally superior. The benchmark is small, template-related and not a held-out test set. The one insufficient-evidence case per dataset is excluded from retrieval recall but retained in classification/reliability counts, per the source report.

## Interpretation limits

- Do not claim classification F1 or semantic-support rates as human-quality measurements without accepted human labels and sufficient provider completion coverage.
- Retrieval scores are not confidence probabilities.
- A relevant requirement in top-k does not prove that the generated conclusion is correct.
- Historical artifacts and fixture runs are not new executions. The 2026-11-03 assessment made no live Gemini calls; see the dated follow-up below for the later bounded run.
- Reliability counts must distinguish success, failure and abstention; absent denominator/source artifacts must remain unreported rather than inferred.

No new metrics were calculated in this QA pass. For full provenance and configuration limitations see [AI_ENGINEERING_EXPERIMENT_REPORT.md](../AI_ENGINEERING_EXPERIMENT_REPORT.md).

## Live-provider follow-up — 2026-11-24

The bounded synthetic live-provider acceptance tests used the configured Gemini provider (`gemini-2.5-flash` and `gemini-embedding-001`) with an isolated SQLite test database and synthetic source text. No configured application database or customer material was used.

| Check | Result | Evidence |
|---|---|---|
| Upload, parse, requirement extraction, embedding | **PASS** | Two draft proposals were extracted with source quotes; a 1,024-dimensional embedding completed. [Run artifact](../../artifacts/evaluation/live-inference-0144f0be19d248139934f056ccfffe23.json) |
| Grounded change analysis and citation validation | **PASS for this synthetic case** | Gemini returned a grounded finding with an exact valid citation; the synthetic reviewer decision persisted. This is not a quality estimate. [Run artifact](../../artifacts/evaluation/live-scope-513d8303951e436d8ca7ae43793fbba5.json) |
| AI recovery recommendation | **BLOCKED by provider quota** | Gemini returned HTTP 429 on all recovery retries. The application persisted the explicitly labeled deterministic fallback; the test's AI-generated-only assertion therefore failed. [Recovery artifact](../../artifacts/evaluation/live-recovery-8c1827e3574d4c148e9f93046be8e79a.json) |
| Product workflow inference | **PARTIAL** | Analysis, assistant, and delivery stages completed; recovery hit the same HTTP 429 and used deterministic fallback, failing the live-AI-only assertion. [Run artifact](../../artifacts/evaluation/live-product-87a802628c4848329c21873c8d66932e.json) |

Overall: **1 passed, 3 failed** across the four opt-in live tests. The three failures are the recovery-generation provider-quota condition, not evidence that the fallback path failed. The fallback preserved the draft approval gate and created no task before approval. The artifacts contain no measured-cost data, so actual spend is unknown. Further live calls were stopped at the user's direction; recovery inference and provider quality remain unverified.
