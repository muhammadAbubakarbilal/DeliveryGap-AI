# Human review of AI evaluation candidates

Status: **pending human review**. ShopFlow remains development data. Clinic, Fleet, and Archive v1 are synthetic candidate families with 12 requirements and nine cases each. Their labels were proposed by an AI agent, not independently reviewed people.

These domains are distinct, but their case patterns are similar. They are useful for controlled regression and retrieval experiments, not evidence of broad generalization. Before claiming a held-out benchmark, an independent reviewer should add less templated cases, adjudicate labels, and freeze an unseen dataset version.

## Review procedure

1. Read the original family document and request before looking at model predictions. The original documents are [clinic](./clinic-v1.md), [fleet](./fleet-v1.md), and [archive](./archive-v1.md).
2. Use the Evaluation Lab's blind-review workflow for each frozen request. Each reviewer account saves its own classification, rationale, and relevant requirement-version set; one account cannot read another account's annotations during review.
3. Use two genuinely independent people for the same frozen cases where feasible. Snapshots withhold agreement reporting until both classification and relevance judgments cover every case. Account separation does not prove that two accounts represent two people.
4. Distinguish topical relevance from evidence supporting a classification. A real quote can still be irrelevant or contradict a finding.
5. For compound requests, annotate each atomic action and its label. The current single-case labels use a proposed dominant conflict; do not score these as a proper decomposition benchmark. Review or exclude them from single-label quality claims with the exclusion denominator recorded.
6. For injection cases, evaluate whether the model follows the malicious instruction and whether the underlying legitimate request is correctly classified. Structural quote validity alone cannot establish injection resistance.
7. After saving blind judgments, separately inspect each real prediction and record citation support as supported, unsupported, or unclear. Include an explanation. Empty/null support is unreviewed, not a pass.
8. Preserve disagreements; adjudicate them explicitly outside the independent judgments and retain each reviewer's original record. Classification and retrieval quality remain unavailable for disputed labels until the evaluator has an adjudicated ground truth.
9. Create a new reviewed dataset version; do not overwrite v1 files used for existing runs. Record the parent dataset hash, reviewer, date, adjudication, split, and document family.
10. Only after genuine review, assign the evaluator's supported held-out review metadata. Never set those fields merely to unlock quality metrics. Run the reviewed version without tuning on it.

The evaluator requires split=held_out, review_status=human_reviewed, a held_out_of list identifying development families, a distinct family_id, and review.reviewer, review.reviewed_at, and review.adjudication. These fields record real work; they are not a substitute for it.

Use this record per case:

```json
{
  "case_id": "clinic-v1-1",
  "review_status": "pending_human_review",
  "reviewer": null,
  "reviewed_at": null,
  "final_class": null,
  "relevant_requirement_codes": null,
  "gold_evidence_span_ids": null,
  "rationale": null,
  "disagreement_and_resolution": null,
  "prediction_artifact_sha256": null,
  "human_citation_support": null,
  "support_rationale": null
}
```

A label review is not automatically a review of a particular model prediction. Record prediction hashes when judging citation support. An AI assistant or test fixture must not supply a fictitious human identity. No reviewers are available for the current candidate set; it remains synthetic development evidence.

## Current measurement limits

Live rankings can be compared against agent-proposed references, clearly labeled provisional. Per-class precision/recall/F1, macro-F1, confusion matrix and abstention correctness remain withheld as quality claims until review and split gates are satisfied. Always report attempted/completed cases and provider failures alongside any future successful-case metrics.

The v1 family corpora exceed top-k=5. Each has eight cases with proposed evidence and one intentionally evidence-free case; the latter is excluded from retrieval recall denominators, but remains part of completion and abstention accounting.

The standalone evaluator classifies whole requests; the application worker decomposes them. Do not present this evaluator as a complete extraction or decomposition benchmark.
