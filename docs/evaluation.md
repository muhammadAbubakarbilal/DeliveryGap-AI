# Initial synthetic evaluation fixtures

The [ShopFlow scope](../datasets/synthetic_project/scope.md) and
[meeting note](../datasets/synthetic_project/meeting-notes.md) reproduce the fictional
PRD example. The [versioned case file](../datasets/eval/shopflow-v1.json) contains
15 development requests: four in-scope, three conflicts, three potential additions,
two ambiguous requests, and three insufficient-evidence cases.

All labels are agent-authored proposals **awaiting human review**. They do not yet
satisfy the plan's hand-labeling gate. There are no model predictions, accuracy
metrics, or claims of human approval in this dataset.

## Review rubric

- `IN_SCOPE`: the cited requirement entails the requested behavior.
- `CONFLICT`: quote an explicit condition incompatible with the request. Absence is insufficient.
- `POTENTIAL_SCOPE_ADDITION`: identify a concrete extension to supplied scope, preserve
  the caveat that other agreement provisions may cover it, and require human review.
- `AMBIGUOUS`: the request lacks enough specificity to determine the desired behavior.
- `INSUFFICIENT_EVIDENCE`: required evidence is unavailable or does not support a comparison.
  Topic overlap does not establish evidentiary support.

The two ambiguous and three insufficient-evidence cases comprise 5/15 difficult
cases (33%). This is a design choice, not a measured difficulty estimate. In particular,
SF-015 has a relevant checkout requirement but no gold supporting tax-policy citation.
Missing evidence never establishes missing implementation.

Review each input, label, rationale, and exact source quote. Record reviewer identity,
date, disagreements, and adjudication before promoting a new dataset version to
human-reviewed status. Keep this version immutable once used for an experiment.

## Structural validation and live evaluation

Run `node scripts/validate-evaluation-fixtures.mjs` from the repository root, or
`pnpm fixtures:validate`. CI runs this structural check. It checks unique identities,
the five-class vocabulary, baseline membership, exact source anchors, reference
integrity, and required evidence for supported conclusions. It does not assess semantic label correctness or execute a classifier.
To validate another fixture, pass its path from the repository root:
`node scripts/validate-evaluation-fixtures.mjs datasets/eval/your-fixture.json`.

The prediction evaluator reports classification and retrieval metrics only when
the fixture is synthetic, explicitly marked `human_reviewed`, belongs to the
`held_out` split, records its reviewer/date/adjudication, and identifies distinct
development families in `held_out_of`. Development fixtures like ShopFlow remain
metric-withheld even after their labels are reviewed. Classification output
includes accuracy, macro precision/recall/F1, per-class support and the confusion
matrix. Retrieval output reports Recall@5, hit rate@5, MRR@5 and nDCG@5 separately
for lexical BM25, dense retrieval, and their hybrid ranking over cases with gold
evidence. Classification metrics are withheld unless every held-out case has a
valid prediction; failed model cases remain visible in per-case outputs and are
not silently dropped from the scored set.

Span IDs are fixture-local anchors, not database IDs or parser output. Quotes resolve
against the UTF-8 Markdown source. Phase 1 must produce its own canonical offsets;
later fixture ingestion must map these anchors to authorized persisted source spans.
No baseline has been published in the application by adding these files.

All ShopFlow cases and future paraphrases belong to one `shopflow-checkout` family
and the development split. Do not randomly split this family into train/test data.
Grow separate fictional project families toward 100–150 human-reviewed cases and
freeze held-out families before tuning. Store dataset/config hashes and actual
per-case predictions before reporting metrics. Fixture workflow success is not
evidence of live-model quality.

## Hybrid runtime and evaluation runner

Queued change analysis now combines BM25 token ranking and exact cosine similarity over
cached 1024-dimension Neon Gateway embeddings, then fuses rankings with reciprocal-rank
fusion. Results persist the top-five candidate ranks/scores, exact input and baseline
quotes, a frozen configuration hash, and a warning that retrieval scores are not confidence.
Provider findings remain proposals; project-lead consent is required before extraction or
analysis sends material to the configured external provider.

The optional evaluation runner sends only a fixture whose JSON declares
`"synthetic": true`, and requires an explicit opt-in:

```powershell
& '.venv\Scripts\python.exe' scripts\evaluate_hybrid_analysis.py --send-synthetic-data
```

For another synthetic fixture, pass `--fixture` and optionally `--output`. The
script writes a per-case prediction artifact with dataset/config hashes, candidate
ranks, citation-validation outcomes, and provisional candidate coverage against
the fixture's evidence references. Classification and retrieval quality metrics
are withheld unless all human-review and held-out-family conditions above are
met. The command does not execute in CI and must never be run against real project
material. Select a provider and configure credentials locally in the ignored `.env` or
`.env.local`; never put keys in source control, command-line arguments, or chat.
For Gemini, set `AI_PROVIDER=gemini`, `GEMINI_API_KEY`, and, if needed,
`GEMINI_COMPLETION_MODEL` / `GEMINI_EMBEDDING_MODEL`. For Neon, set
`AI_PROVIDER=neon`, `NEON_AI_GATEWAY_BASE_URL`, and `NEON_AI_GATEWAY_TOKEN`.
The explicit flag authorizes transmission of the selected synthetic fixture to
the configured external provider.

The default Neon embedding configuration is `qwen3-embedding-0-6b` at 1024 dimensions.
The authorized live Gemini run on 2026-10-21 produced 3 predictions out of 15; all
three had valid citations. Twelve other cases failed with provider HTTP 429 (8) or
HTTP 503 (4). This indicates incomplete provider availability/quota, not an
evaluation score. The Neon run returned HTTP 403 before predictions were produced.
The Gemini key pasted into chat was exposed and must be revoked; the completed run
used the locally configured replacement. Browser/API tests use test-only provider
responses and prove request wiring, bounds, citation safety, consent checks,
cancellation, and persistence; they do not prove model quality. Human review and
held-out project families remain required before reporting classification quality.

## In-app AI inspector and experiment comparison

The **Change analysis** page now includes an AI run inspector for completed
provider-backed jobs. Per atomic request it displays separate BM25 and vector
rankings, hybrid reciprocal-rank-fusion order/score, the retrieved source quote,
the proposed classification and summary, and exact citation-validation
outcomes. The run-level details include completion/embedding model identifiers,
prompt versions and prompt hashes, the frozen configuration and hash, and
measured worker/stage durations. Old operation results remain viewable; fields
not persisted by earlier runs are shown as unavailable rather than inferred.
Similarity and retrieval scores are not correctness probabilities.

Project leads can queue an in-app experiment from the same page using a versioned
synthetic fixture or a frozen, project-authored dataset. Hosted evaluation requires
project external-AI consent and a separate confirmation for each run. Results are
stored as project-scoped background operations. Authorized project members can
inspect saved runs; only leads/admins can start one. Configuration snapshots
include provider/model IDs, prompt version/hash, embedding dimensions, ranking
limits, RRF `k`, dataset hash, and config hashes. Secrets are never included in
the artifact.

Each case is evaluated against lexical BM25, vector similarity, and hybrid
retrieval using the same request/evidence references. Retrieval summaries include
Recall@1/3/5 and MRR@5. Classification can use one selected retrieval method or
the opt-in **all methods** ablation, which runs the same case through each method
and records separate predictions, citations, latency, failures, and eligible
quality metrics. It may make up to three completion calls per case; a terminal
provider failure stops subsequent requests. Retrieval-only mode makes no completion
calls.
Latency reports include per-case totals, query embedding, retrieval, completion,
document-embedding setup, and evaluation elapsed time; provider failures and
failed cases stay visible. The current labels remain `pending_human_review` and
the fixture remains in the development split, so the comparison view correctly
withholds quality metrics. It may display provisional retrieval ablations
against the fixture's proposed evidence anchors, explicitly labeled as not
ground truth; these provisional values must not be reported as retrieval
quality. Provisional candidate coverage is likewise non-ground-truth.

Project-authored dataset splits are explicitly `train`, `development`, or `test`;
new datasets default to `development`. A test split must name the development
family IDs it excludes and cannot identify its own project family as development.
Each case stores a reviewer rationale and optional tags for unsupported,
adversarial, prompt-injection, fabricated-reference, incorrect-citation,
conflicting-baseline, missing-evidence, and cross-project cases. Adding a case
creates a draft; the lead's freeze action records a case-level review attestation
for the label, rationale, and relevance judgments. Only frozen test datasets with
complete case attestations and distinct declared development families qualify for
quality metrics. Family separation remains a reviewer declaration, not something
the application can infer from text.

This UI does not authorize sending real project documents to a provider.
Provider-backed extraction or analysis over project content continues to
require that project's lead-enabled consent. Before any real-data verification,
identify and approve the exact local project/source to be sent. If provider
credentials are unavailable, use test providers and report live verification
as blocked rather than claiming success.

The [AI engineering experiment report](./AI_ENGINEERING_EXPERIMENT_REPORT.md)
records the saved synthetic retrieval ablation, live-provider failures, and
limitations. Recompute its retrieval and reliability summary without provider
calls using `scripts/summarize_saved_ai_experiments.py`.
