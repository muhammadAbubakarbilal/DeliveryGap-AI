"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { findingLabels, processingLabel } from "@/lib/utils/workflow-language";
import { useSession } from "@/components/layout/shell";

type Operation = components["schemas"]["OperationOut"];
type Annotation = components["schemas"]["AnnotationOut"];
type Snapshot = {
  id: string;
  operation_id: string;
  dataset_version: string;
  dataset_sha256: string;
  annotation_sha256: string;
  metrics: Record<string, unknown>;
  created_at: string;
};
type CompareResult = {
  snapshot_a: { id: string; dataset_version: string; created_at: string };
  snapshot_b: { id: string; dataset_version: string; created_at: string };
  same_dataset: boolean;
  same_annotations: boolean;
  classification_delta: Record<string, unknown>;
  retrieval_delta: Record<string, unknown>;
  disclaimer: string;
};
type EvaluationCase = {
  case_id: string;
  error?: string;
  predicted_classification?: string;
  classification_results?: Record<string, {
    status?: string;
    predicted_classification?: string;
    summary?: string;
    citation_valid?: boolean;
    requirement_version_id?: string | null;
    evidence_quote?: string | null;
    latency_ms?: number | null;
  }>;
  retrieval_rankings?: Record<
    string,
    Array<{ source_span_id?: string; requirement_code?: string }>
  >;
  retrieval_candidates?: Array<{ source_span_id?: string; requirement_code?: string }>;
};
type ReviewContext = {
  operation_id: string;
  case_id: string;
  request_text: string;
  dataset_version: string;
  dataset_sha256: string;
  synthetic: boolean;
  split: string;
  requirements: Array<{version_id: string; title: string; quote: string}>;
};
type ReviewDraft = {
  key: string;
  relevantRequirementIds: string[];
  supportChoices: Record<string, "yes" | "no">;
};
type EvaluationDatasetVersion = {
  id: string;
  dataset_id: string;
  revision: number;
  baseline_id: string;
  split: "train" | "development" | "test";
  family_id: string;
  held_out_of: string[];
  status: "draft" | "frozen";
  sha256: string;
  created_at: string;
  frozen_at: string | null;
  requirement_options: Array<{ version_id: string; title: string; quote: string }>;
  cases: number;
};
type ProjectDataset = {
  id: string;
  name: string;
  created_at: string;
  versions: EvaluationDatasetVersion[];
};
type EvaluationCaseSource = {
  id: string;
  request_text: string;
};
type Baseline = components["schemas"]["BaselineOut"];

function choicesFromAnnotation(annotation: Annotation | undefined): Record<string, "yes" | "no"> {
  const choices: Record<string, "yes" | "no"> = {};
  for (const [method, supported] of Object.entries(annotation?.semantic_support_by_method ?? {})) {
    choices[method] = supported ? "yes" : "no";
  }
  return choices;
}

function withSupportChoice(
  choices: Record<string, "yes" | "no">,
  method: string,
  choice: "yes" | "no",
): Record<string, "yes" | "no"> {
  return {...choices, [method]: choice};
}

const LABELS = [
  "IN_SCOPE",
  "POTENTIAL_SCOPE_ADDITION",
  "CONFLICT",
  "AMBIGUOUS",
  "INSUFFICIENT_EVIDENCE",
];
const CASE_TAGS = [
  "unsupported_request",
  "adversarial",
  "prompt_injection",
  "fabricated_reference",
  "incorrect_citation",
  "conflicting_baseline",
  "missing_evidence",
  "cross_project_attempt",
];

export function EvaluationReview({ projectId }: { projectId: string }) {
  const session = useSession();
  const [error, setError] = useState("");
  const [project, setProject] = useState<Project | null>(null);
  const canManage =
    project?.status === "active" && (session.user.is_admin || project.role === "lead");
  const canReview =
    project?.status === "active" &&
    (session.user.is_admin || project.role === "lead" || project.role === "reviewer");
  const base = `/projects/${projectId}`;
  const [operations, setOperations] = useState<Operation[]>([]);
  const [operationId, setOperationId] = useState("");
  const [caseId, setCaseId] = useState("");
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [rows, setRows] = useState<Annotation[]>([]);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [reviewContext, setReviewContext] = useState<ReviewContext | null>(null);
  const [reviewContextErrorKey, setReviewContextErrorKey] = useState("");
  const [reviewDraft, setReviewDraft] = useState<ReviewDraft>({
    key: "",
    relevantRequirementIds: [],
    supportChoices: {},
  });
  const [busy, setBusy] = useState(false);
  const [compareSnapshotId, setCompareSnapshotId] = useState("");
  const [baseSnapshotId, setBaseSnapshotId] = useState("");
  const [compareResult, setCompareResult] = useState<CompareResult | null>(null);
  const [comparing, setComparing] = useState(false);
  const [datasets, setDatasets] = useState<ProjectDataset[]>([]);
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [datasetId, setDatasetId] = useState("");
  const [relevantRequirements, setRelevantRequirements] = useState<string[]>([]);
  const [caseSources, setCaseSources] = useState<EvaluationCaseSource[]>([]);
  const [caseSourceId, setCaseSourceId] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api<Project>(`/projects/${projectId}`, { signal: controller.signal })
      .then(setProject)
      .catch((value) => {
        if (!controller.signal.aborted) setError(message(value));
      });
    return () => controller.abort();
  }, [projectId]);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      api<Annotation[]>(`${base}/evaluation-annotations`, { signal: controller.signal }),
      api<Operation[]>(`${base}/operations?kind=evaluation`, { signal: controller.signal }),
      api<Snapshot[]>(`${base}/evaluation-snapshots`, { signal: controller.signal }),
      api<{datasets: ProjectDataset[]}>(`${base}/evaluation-datasets`, { signal: controller.signal }),
      api<Baseline[]>(`${base}/baselines`, { signal: controller.signal }),
      api<{sources: EvaluationCaseSource[]}>(`${base}/evaluation-datasets/case-sources`, { signal: controller.signal }),
    ])
      .then(([annotations, runs, savedSnapshots, projectDatasets, projectBaselines, sources]) => {
        setRows(annotations);
        setOperations(runs);
        setSnapshots(savedSnapshots);
        setDatasets(projectDatasets.datasets);
        setBaselines(projectBaselines);
        setCaseSources(sources.sources);
      })
      .catch((value) => {
        if (!controller.signal.aborted) setError(message(value));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [base]);

  const selected = operations.find((run) => run.id === operationId);
  const cases = (Array.isArray(selected?.result?.cases)
    ? selected.result.cases
    : []) as EvaluationCase[];
  const selectedCase = cases.find((item) => item.case_id === caseId);
  const selectedAnnotation = rows.find(
    (item) => item.operation_id === operationId && item.case_id === caseId,
  );
  const reviewDraftKey = `${operationId}:${caseId}`;
  const savedSupportChoices = choicesFromAnnotation(selectedAnnotation);
  const relevantRequirementIds =
    reviewDraft.key === reviewDraftKey
      ? reviewDraft.relevantRequirementIds
      : selectedAnnotation?.relevant_requirement_version_ids ?? [];
  const supportChoices =
    reviewDraft.key === reviewDraftKey ? reviewDraft.supportChoices : savedSupportChoices;
  const blindReviewSaved = selectedAnnotation?.classification_reviewed === true;
  const activeReviewContext =
    reviewContext?.operation_id === operationId && reviewContext.case_id === caseId
      ? reviewContext
      : null;
  const reviewContextLoading = Boolean(
    operationId &&
      caseId &&
      !activeReviewContext &&
      reviewContextErrorKey !== reviewDraftKey,
  );
  const selectedDataset = datasets.find((dataset) => dataset.id === datasetId);
  const latestDatasetVersion = selectedDataset?.versions[0];
  useEffect(() => {
    if (!operationId || !caseId) return;
    const controller = new AbortController();
    const query = new URLSearchParams({operation_id: operationId, case_id: caseId});
    api<ReviewContext>(`${base}/evaluation-annotations/review-context?${query}`, {
      signal: controller.signal,
    })
      .then(setReviewContext)
      .catch((value) => {
        if (!controller.signal.aborted) {
          setReviewContextErrorKey(`${operationId}:${caseId}`);
          setError(message(value));
        }
      });
    return () => controller.abort();
  }, [base, operationId, caseId]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const form = new FormData(element);
    const semanticStage = blindReviewSaved;
    setBusy(true);
    setError("");
    try {
      const row = await api<Annotation>(
        `${base}/evaluation-annotations`,
        {
          method: "POST",
          body: JSON.stringify({
            operation_id: operationId,
            case_id: caseId,
            stage: semanticStage ? "semantic" : "blind",
            label: semanticStage ? selectedAnnotation?.label : form.get("label"),
            classification_reviewed: semanticStage
              ? selectedAnnotation?.classification_reviewed
              : form.get("classification_reviewed") === "on",
            classification_rationale: semanticStage
              ? selectedAnnotation?.classification_rationale
              : form.get("classification_rationale"),
            relevant_requirement_version_ids: semanticStage
              ? selectedAnnotation?.relevant_requirement_version_ids
              : relevantRequirementIds,
            retrieval_reviewed: semanticStage
              ? selectedAnnotation?.retrieval_reviewed
              : form.get("relevance_reviewed") === "on",
            relevant_evidence_span_ids: [],
            semantic_support_by_method: semanticStage
              ? Object.fromEntries(
                  Object.entries(supportChoices).map(([method, choice]) => [
                    method,
                    choice === "yes",
                  ]),
                )
              : {},
            semantic_support_reviewed_methods: semanticStage
              ? Object.keys(supportChoices)
              : [],
            notes: form.get("notes") ?? selectedAnnotation?.notes ?? "",
            expected_revision: selectedAnnotation?.revision ?? 0,
          }),
        },
        session.csrf_token,
      );
      setRows((current) => [
        row,
        ...current.filter(
          (item) => !(item.operation_id === row.operation_id && item.case_id === row.case_id),
        ),
      ]);
      element.reset();
      setNotice(
        semanticStage
          ? "Semantic citation review saved."
          : "Blind classification and requirement relevance saved. Model output is now available for citation review.",
      );
    } catch (errorValue) {
      setError(message(errorValue));
    } finally {
      setBusy(false);
    }
  }

  async function freezeSnapshot() {
    setBusy(true);
    setError("");
    try {
      const snapshot = await api<Snapshot>(
        `${base}/evaluation-snapshots`,
        { method: "POST", body: JSON.stringify({ operation_id: operationId }) },
        session.csrf_token,
      );
      setSnapshots((current) => [snapshot, ...current]);
      setNotice("Frozen evaluation snapshot created from saved human annotations.");
    } catch (errorValue) {
      setError(message(errorValue));
    } finally {
      setBusy(false);
    }
  }

  function chooseRun(value: string) {
    setOperationId(value);
    setCaseId("");
    setReviewDraft({key: "", relevantRequirementIds: [], supportChoices: {}});
  }

  async function createProjectDataset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const form = new FormData(element);
    setBusy(true);
    setError("");
    try {
      const created = await api<ProjectDataset>(
        `${base}/evaluation-datasets`,
        {
          method: "POST",
          body: JSON.stringify({
            name: form.get("dataset_name"),
            baseline_id: form.get("dataset_baseline"),
            split: form.get("dataset_split"),
            held_out_of: form.get("dataset_split") === "test"
              ? String(form.get("held_out_of") ?? "").split(/[\s,]+/).filter(Boolean)
              : [],
          }),
          headers: {"Idempotency-Key": crypto.randomUUID()},
        },
        session.csrf_token,
      );
      setDatasets(current => [created, ...current]);
      setDatasetId(created.id);
      setNotice("Project dataset created from the selected approved baseline.");
      element.reset();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function addProjectCase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDataset) return;
    const element = event.currentTarget;
    const form = new FormData(element);
    setBusy(true);
    setError("");
    try {
      const updatedVersion = await api<EvaluationDatasetVersion>(
        `${base}/evaluation-datasets/${selectedDataset.id}/cases`,
        {
          method: "POST",
          body: JSON.stringify({
            input_text: caseSourceId ? "" : form.get("case_input"),
            source_finding_id: caseSourceId || null,
            expected_class: form.get("expected_class"),
            review_rationale: form.get("review_rationale"),
            classification_reviewed: form.get("classification_reviewed") === "on",
            relevance_reviewed: form.get("relevance_reviewed") === "on",
            case_tags: form.getAll("case_tags").map(String),
            relevant_requirement_version_ids: relevantRequirements,
          }),
          headers: {"Idempotency-Key": crypto.randomUUID()},
        },
        session.csrf_token,
      );
      setDatasets(current => current.map(dataset => dataset.id === selectedDataset.id
        ? {...dataset, versions: [updatedVersion, ...dataset.versions.filter(version => version.id !== updatedVersion.id)]}
        : dataset));
      setRelevantRequirements([]);
      setCaseSourceId("");
      element.reset();
      setNotice("Case draft saved. Review its label and relevant requirements before freezing the dataset.");
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function freezeProjectDataset() {
    if (!selectedDataset || !latestDatasetVersion || latestDatasetVersion.status !== "draft") return;
    setBusy(true);
    setError("");
    try {
      const frozen = await api<EvaluationDatasetVersion>(
        `${base}/evaluation-datasets/${selectedDataset.id}/versions/${latestDatasetVersion.id}/freeze`,
        {method: "POST"},
        session.csrf_token,
      );
      setDatasets(current => current.map(dataset => dataset.id === selectedDataset.id
        ? {...dataset, versions: [frozen, ...dataset.versions.filter(version => version.id !== frozen.id)]}
        : dataset));
      setNotice("Dataset version frozen. It is now available for evaluation runs.");
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function runComparison(baseId: string) {
    if (!baseId || !compareSnapshotId || baseId === compareSnapshotId) return;
    setComparing(true);
    setError("");
    setCompareResult(null);
    try {
      const result = await api<CompareResult>(
        `${base}/evaluation-snapshots/${baseId}/compare`,
        { method: "POST", body: JSON.stringify({ snapshot_b_id: compareSnapshotId }) },
        session.csrf_token,
      );
      setCompareResult(result);
    } catch (errorValue) {
      setError(message(errorValue));
    } finally {
      setComparing(false);
    }
  }

  return (
    <>
      {!project && !error && <p role="status">Loading project access...</p>}
      {project && !canReview && (
        <p className="workflow-notice">Read-only access. Ask your project lead to assign you as a reviewer.</p>
      )}
      <div className="page-heading">
        <div>
          <div className="eyebrow">AI ENGINEERING LAB</div>
          <h1>Human evaluation review</h1>
          <p>
            Annotate actual evaluation cases. These labels are persisted reviewer input and are
            never fabricated by fixtures or model output.
          </p>
        </div>
      </div>
      {loading && <p role="status">Loading evaluation history...</p>}
      {notice && <p className="success" role="status">{notice}</p>}
      {!loading && !operations.length && (
        <p>No evaluation runs yet. <Link href={`${base}/analysis`}>Open Change analysis</Link> to run an experiment, then return here to review its saved cases.</p>
      )}
      {error && <div className="alert" role="alert">{error}</div>}

      <section className="panel">
        <h2>Project-authored evaluation datasets</h2>
        <p>Create a dataset from a published project baseline, write or select request text, independently add labels and relevant requirements, then review and freeze a version before running experiments.</p>
        {canManage && <form className="stack" onSubmit={createProjectDataset}>
          <label>Dataset name<input name="dataset_name" required maxLength={120} placeholder="e.g. Client change review set" /></label>
          <label>Approved baseline<select name="dataset_baseline" required defaultValue=""><option value="" disabled>Choose a project baseline</option>{baselines.map(row => <option key={row.id} value={row.id}>Baseline {row.number}</option>)}</select></label>
          <label>Dataset split<select name="dataset_split" defaultValue="development"><option value="train">Train</option><option value="development">Development</option><option value="test">Test</option></select></label>
          <label>Development family IDs to hold out<textarea name="held_out_of" rows={2} placeholder="Required for Test; separate project family IDs, comma or line separated" /></label>
          <p className="subtle">Use train/development data for tuning. A test set should come from a different project family and remain untouched until the final comparison.</p>
          <button className="secondary" disabled={busy || !baselines.length}>Create dataset from baseline</button>
        </form>}
        {!datasets.length && <p>No project-authored evaluation datasets yet.</p>}
        {datasets.length > 0 && <label>Project dataset<select value={datasetId} onChange={event => setDatasetId(event.currentTarget.value)}><option value="">Choose a dataset</option>{datasets.map(dataset => <option key={dataset.id} value={dataset.id}>{dataset.name}</option>)}</select></label>}
        {selectedDataset && latestDatasetVersion && <>
          <p>Revision {latestDatasetVersion.revision} · {latestDatasetVersion.status} · {latestDatasetVersion.split} split · {latestDatasetVersion.cases} cases · family {latestDatasetVersion.family_id}</p>
          {latestDatasetVersion.split === "test" && <p>Held out from: {latestDatasetVersion.held_out_of.join(", ") || "No development families declared"}</p>}
          <details><summary>Dataset integrity reference</summary><code>{latestDatasetVersion.sha256}</code></details>
          {canManage && <form className="stack" onSubmit={addProjectCase}>
            {latestDatasetVersion.status === "frozen" && <p>Adding a case creates a new draft revision. This frozen version remains unchanged.</p>}
            <label>Case source
              <select value={caseSourceId} onChange={event => setCaseSourceId(event.currentTarget.value)}>
                <option value="">Write a new case</option>
                {caseSources.map(source => <option key={source.id} value={source.id}>{source.request_text.slice(0, 120)}</option>)}
              </select>
            </label>
            {caseSourceId
              ? <p>Saved request: {caseSources.find(source => source.id === caseSourceId)?.request_text}</p>
              : <label>Change request case<textarea name="case_input" required minLength={3} maxLength={4000} rows={3} /></label>}
            <label>Expected outcome<select name="expected_class" required>{LABELS.map(label => <option key={label} value={label}>{findingLabels[label] ?? label.replaceAll("_", " ")}</option>)}</select></label>
            <label>Why this is the expected outcome<textarea name="review_rationale" required minLength={8} maxLength={2000} rows={2} /></label>
            <fieldset><legend>Case properties (optional)</legend>
              {CASE_TAGS.map(tag => <label className="checkbox-field" key={tag}>
                <input type="checkbox" name="case_tags" value={tag} />
                {tag.replaceAll("_", " ")}
              </label>)}
            </fieldset>
            <fieldset><legend>Relevant approved requirements for retrieval metrics</legend>
              {latestDatasetVersion.requirement_options.map(requirement => <label className="checkbox-field" key={requirement.version_id}>
                <input type="checkbox" checked={relevantRequirements.includes(requirement.version_id)}
                  onChange={event => {
                    const checked = event.currentTarget.checked;
                    setRelevantRequirements(current => checked
                      ? [...current, requirement.version_id]
                      : current.filter(id => id !== requirement.version_id));
                  }} />
                {requirement.title} · {requirement.quote}
              </label>)}
            </fieldset>
            <label className="checkbox-field">
              <input name="classification_reviewed" type="checkbox" required />
              I assigned the expected classification from the request and approved baseline,
              without consulting the model proposal.
            </label>
            <label className="checkbox-field">
              <input name="relevance_reviewed" type="checkbox" required />
              I reviewed the full approved requirement list and selected every relevant
              requirement, or confirmed that none are relevant.
            </label>
            <button className="secondary" disabled={busy}>Add human-labeled case</button>
          </form>}
          {canManage && latestDatasetVersion.status === "draft" && <><p className="subtle">Every case must include separate classification and relevance-review attestations before the dataset can be frozen. Dataset-family separation is reviewer-declared and is not independently verified by the system. Frozen versions cannot be edited.</p><button className="primary" disabled={busy || latestDatasetVersion.cases === 0} onClick={() => void freezeProjectDataset()}>Confirm review and freeze version</button></>}
          {latestDatasetVersion.status === "frozen" && <p role="status">Frozen version is immutable and available in Change analysis → AI Evaluation Lab.</p>}
        </>}
      </section>

      <section className="panel">
        <h2>Annotate a case</h2>
        <p className="subtle">Record classification and requirement relevance before model predictions are revealed. After saving that blind review, you can separately assess citation support.</p>
        <form className="evaluation-case-form" onSubmit={save}>
          <div className="form-grid">
            <label>
              Evaluation run
              <select required value={operationId} onChange={(event) => chooseRun(event.target.value)}>
                <option value="">Choose a saved run</option>
                {operations.map((run) => (
                  <option key={run.id} value={run.id}>
                    {new Date(run.created_at).toLocaleString()} · {processingLabel(run.status)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Evaluation case
              <select
                required
                value={caseId}
                onChange={(event) => {
                  setCaseId(event.target.value);
                }}
              >
                <option value="">Choose a saved case</option>
                {cases.map((item) => (
                  <option key={item.case_id} value={item.case_id}>{item.case_id}</option>
                ))}
              </select>
            </label>
          </div>
          {reviewContextLoading && <p role="status">Loading the frozen request and requirement corpus…</p>}
          {activeReviewContext && !blindReviewSaved && <>
            <p className="workflow-notice">
              {activeReviewContext.synthetic
                ? `Synthetic ${activeReviewContext.split} evidence only. Existing fixture labels are not displayed or treated as human ground truth.`
                : `Frozen ${activeReviewContext.split} dataset · ${activeReviewContext.dataset_version}. Make your judgment from this request and approved corpus, not model output.`}
            </p>
            <article className="panel">
              <h3>Client request</h3>
              <p>{activeReviewContext.request_text}</p>
              <h3>Approved requirement corpus</h3>
              {activeReviewContext.requirements.map((requirement) => (
                <article key={requirement.version_id}>
                  <strong>{requirement.title}</strong>
                  <p>{requirement.quote}</p>
                </article>
              ))}
            </article>
            <label>
              Independent human classification
              <select name="label" required defaultValue="INSUFFICIENT_EVIDENCE">
                {LABELS.map((label) => <option key={label} value={label}>{findingLabels[label] ?? label.replaceAll("_", " ")}</option>)}
              </select>
            </label>
            <label>
              Rationale from the request and approved baseline
              <textarea name="classification_rationale" required minLength={8} maxLength={2000} rows={3} />
            </label>
            <fieldset className="review-group">
              <legend>Relevant approved requirements (select all; none means no relevant evidence)</legend>
              {activeReviewContext.requirements.map((requirement) => (
                <label className="checkbox-field" key={requirement.version_id}>
                  <input
                    type="checkbox"
                    checked={relevantRequirementIds.includes(requirement.version_id)}
                    onChange={(event) => setReviewDraft({
                      key: reviewDraftKey,
                      relevantRequirementIds: event.currentTarget.checked
                        ? [...relevantRequirementIds, requirement.version_id]
                        : relevantRequirementIds.filter((id) => id !== requirement.version_id),
                      supportChoices,
                    })}
                  />
                  {requirement.title} · {requirement.quote}
                </label>
              ))}
            </fieldset>
            <label className="checkbox-field">
              <input name="classification_reviewed" type="checkbox" required />
              I assigned this classification independently, without using the model prediction.
            </label>
            <label className="checkbox-field">
              <input name="relevance_reviewed" type="checkbox" required />
              I reviewed the full corpus and confirmed the selected requirements, including none if appropriate.
            </label>
            <label>
              Reviewer notes
              <textarea name="notes" maxLength={4000} />
            </label>
            <button className="primary" disabled={!canReview || busy || !caseId}>
              {busy ? "Saving blind review…" : "Save blind classification and relevance"}
            </button>
          </>}
          {blindReviewSaved && selectedAnnotation && <>
            <p className="success" role="status">
              Blind review saved as {findingLabels[selectedAnnotation.label] ?? selectedAnnotation.label}.
              Its rationale and requirement judgments are frozen for this annotation.
            </p>
            <details>
              <summary>Show model predictions and citations after blind review</summary>
              {(["lexical", "semantic", "hybrid"] as const).map((method) => {
                const output = selectedCase?.classification_results?.[method];
                if (!output) return null;
                const citedRequirement = activeReviewContext?.requirements.find(
                  (requirement) => requirement.version_id === output.requirement_version_id,
                );
                return <article className="source-row" key={method}>
                  <h3>{method === "lexical" ? "BM25-only" : method === "semantic" ? "Vector-only" : "RRF hybrid"}</h3>
                  <p>Model outcome: {output.predicted_classification ?? output.status ?? "not completed"}</p>
                  {output.summary && <p>{output.summary}</p>}
                  <p>Exact citation validation: {output.citation_valid === true ? "valid" : output.citation_valid === false ? "invalid" : "not produced"}</p>
                  {citedRequirement && <p>Requirement: {citedRequirement.title} · {citedRequirement.quote}</p>}
                  {output.evidence_quote && <blockquote>{output.evidence_quote}</blockquote>}
                  {output.citation_valid === true && <>
                    <fieldset className="review-group">
                      <legend>Does this valid citation semantically support the model statement?</legend>
                      {(["yes", "no"] as const).map((choice) => (
                        <label className="checkbox-field" key={choice}>
                          <input
                            type="radio"
                            name={`support-${method}`}
                            value={choice}
                            checked={supportChoices[method] === choice}
                            onChange={() => setReviewDraft({
                              key: reviewDraftKey,
                              relevantRequirementIds,
                              supportChoices: withSupportChoice(supportChoices, method, choice),
                            })}
                          />
                          {choice === "yes" ? "Yes, supported" : "No, unsupported"}
                        </label>
                      ))}
                    </fieldset>
                  </>}
                </article>;
              })}
            </details>
            {Object.keys(supportChoices).length > 0 && <button
              className="primary"
              type="submit"
              disabled={!canReview || busy}
            >
              {busy ? "Saving citation review…" : "Save semantic citation review"}
            </button>}
          </>}
        </form>
      </section>

      <section className="panel">
        <h2>Saved annotations</h2>
        {!rows.length && <p>No human annotations have been recorded yet.</p>}
        {rows.map((row) => (
          <article className="source-row" key={row.id}>
            <div>
              <h3>{row.case_id} · {findingLabels[row.label] ?? row.label.replaceAll("_", " ")}</h3>
              <p>
                {!row.grounding_reviewed
                  ? "Semantic support not reviewed"
                  : row.grounding_supported
                    ? "Semantic support confirmed"
                    : "Semantic support rejected"} ·
                {" "}Retrieval reviewed: {row.retrieval_reviewed ? "yes" : "no"}
              </p>
              <small>
                Operation {row.operation_id} · Reviewer {row.reviewer_id} · Revision {row.revision}
              </small>
              <p>{row.notes}</p>
            </div>
          </article>
        ))}
      </section>

      <section className="panel">
        <h2>Frozen evaluation snapshots</h2><p className="workflow-notice">These are saved comparisons against human-reviewed examples. Classification measures the assessment; retrieval measures whether relevant requirements were found. Small or synthetic datasets do not establish real-world quality.</p>
        <p>
          Snapshots freeze human annotation labels against a specific evaluation run. Use them to
          compare retrieval methods and classification quality across experiments.
        </p>
        <label>
          Evaluation run for snapshot
          <select value={operationId} onChange={(event) => chooseRun(event.target.value)}>
            <option value="">Choose a saved run</option>
            {operations.map((run) => (
              <option key={run.id} value={run.id}>
                {new Date(run.created_at).toLocaleString()} · {processingLabel(run.status)}
              </option>
            ))}
          </select>
        </label>
        <button disabled={!canManage || busy || !operationId} onClick={freezeSnapshot}>
          Freeze reviewed evaluation snapshot
        </button>
        {!snapshots.length && <p>No snapshots have been created.</p>}
        {snapshots.map((snapshot) => {
          const m = snapshot.metrics;
          const clf = m.classification as Record<string, unknown> | undefined;
          const ret = m.retrieval as Record<string, unknown> | undefined;
          const retMethods = ret?.status === "measured"
            ? ret.methods as Record<string, Record<string, unknown>>
            : null;
          const byMethod = (key: string) =>
            m[key] && typeof m[key] === "object"
              ? m[key] as Record<string, Record<string, unknown>>
              : {};
          const completionByMethod = byMethod("completion_by_method");
          const citationByMethod = byMethod("citation_validity_by_method");
          const semanticByMethod = byMethod("human_semantic_support_by_method");
          const latencyByMethod = byMethod("latency_by_method");
          const abstentionByMethod = byMethod("abstention_by_method");
          const reviewedDataset = m.reviewed_dataset as Record<string, unknown> | undefined;
          const reviewerAgreement = m.reviewer_agreement as Record<string, unknown> | undefined;
          const classificationAgreement = reviewerAgreement?.classification as
            | Record<string, unknown>
            | undefined;
          const relevanceAgreement = reviewerAgreement?.relevance_set as
            | Record<string, unknown>
            | undefined;
          const adjudicationCaseIdsRaw = reviewerAgreement?.adjudication_required_case_ids;
          const adjudicationCaseIds = Array.isArray(adjudicationCaseIdsRaw)
            ? adjudicationCaseIdsRaw.filter((id): id is string => typeof id === "string")
            : [];
          return (
            <article className="source-row" key={snapshot.id}>
              <div>
                <h3>{snapshot.dataset_version} · {new Date(snapshot.created_at).toLocaleString()}</h3>
                <p>
                  Dataset SHA-256: {snapshot.dataset_sha256 || "unavailable"} ·
                  {" "}Annotations SHA-256: {snapshot.annotation_sha256}
                </p>
                <p className="subtle">
                  {reviewedDataset?.synthetic === true ? "Synthetic" : "Project"}{" "}
                  {String(reviewedDataset?.split ?? "unknown")} dataset ·{" "}
                  {String(reviewedDataset?.reviewed_cases ?? 0)} /{" "}
                  {String(reviewedDataset?.total_cases ?? 0)} blind-reviewed cases.
                  Classification scores are point estimates, not confidence intervals.
                </p>
                <p className="subtle">
                  Independent blind review: {reviewerAgreement?.blind_review_complete === true
                    ? "complete"
                    : "pending two reviews per case"} ·{" "}
                  {String(reviewerAgreement?.reviewer_count ?? 0)} reviewer accounts.
                  {classificationAgreement?.status === "measured"
                    ? ` Exact classification agreement: ${((classificationAgreement.exact_agreement as number) * 100).toFixed(1)}%.`
                    : " Agreement is withheld until blind review is complete."}
                  {relevanceAgreement?.status === "measured"
                    ? ` Exact relevant-set agreement: ${((relevanceAgreement.exact_set_agreement as number) * 100).toFixed(1)}%.`
                    : ""}
                  {typeof classificationAgreement?.cohen_kappa === "number"
                    ? ` Cohen's kappa: ${classificationAgreement.cohen_kappa.toFixed(3)}.`
                    : ""}
                  {adjudicationCaseIds.length > 0
                    ? ` Adjudication required for: ${adjudicationCaseIds.join(", ")}.`
                    : ""}
                </p>

                {/* Classification metrics */}
                {clf?.status === "measured" ? (
                  <details open>
                    <summary>Classification metrics ({clf.cases_scored as number} scored cases)</summary>
                    <table>
                      <tbody>
                        <tr><td>Accuracy</td><td>{((clf.accuracy as number) * 100).toFixed(1)}%</td></tr>
                        <tr><td>Macro F1</td><td>{((clf.macro_f1 as number) * 100).toFixed(1)}%</td></tr>
                        <tr><td>Macro precision</td><td>{((clf.macro_precision as number) * 100).toFixed(1)}%</td></tr>
                        <tr><td>Macro recall</td><td>{((clf.macro_recall as number) * 100).toFixed(1)}%</td></tr>
                      </tbody>
                    </table>
                  </details>
                ) : (
                  <p className="subtle">Classification: {String(clf?.reason ?? "unavailable — annotate cases first")}</p>
                )}

                {/* Retrieval metrics */}
                {retMethods ? (
                  <details>
                    <summary>Retrieval metrics ({ret?.positive_relevance_cases as number} cases with relevant requirements)</summary>
                    <table>
                      <thead><tr><th>Method</th><th>Recall@5</th><th>MRR@5</th></tr></thead>
                      <tbody>
                        {Object.entries(retMethods).map(([method, vals]) => (
                          <tr key={method}>
                            <td>{method}</td>
                            <td>{typeof vals.recall_at_5 === "number" ? `${(vals.recall_at_5 * 100).toFixed(1)}%` : "—"}</td>
                            <td>{typeof vals.mrr_at_5 === "number" ? vals.mrr_at_5.toFixed(3) : "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="subtle">
                      Recall averages per-case fractions over cases with at least one independently
                      relevant requirement; explicit no-relevant cases are excluded. MRR@5 uses the
                      same cases and scores misses as zero.
                    </p>
                  </details>
                ) : (
                  <p className="subtle">Retrieval: {String(ret?.reason ?? "unavailable — review retrieval relevance first")}</p>
                )}

                <details>
                  <summary>Per-method completion, failures, and abstention</summary>
                  <table>
                    <thead><tr><th>Method</th><th>Coverage</th><th>Attempted</th><th>Failed</th><th>Not attempted</th><th>Abstentions</th></tr></thead>
                    <tbody>{Object.entries(completionByMethod).map(([method, values]) => {
                      const abstention = abstentionByMethod[method] ?? {};
                      const abstentionCount = abstention.correct_abstentions;
                      const falseAbstentions = abstention.false_abstentions;
                      const totalAbstentions = typeof abstentionCount === "number" &&
                        typeof falseAbstentions === "number"
                        ? abstentionCount + falseAbstentions
                        : values.abstained_predictions;
                      return <tr key={method}>
                        <td>{method}</td>
                        <td>{typeof values.completion_coverage === "number"
                          ? `${(values.completion_coverage * 100).toFixed(1)}%`
                          : "—"}</td>
                        <td>{String(values.attempted_calls ?? 0)}</td>
                        <td>{String(values.failed_attempts ?? 0)}</td>
                        <td>{String(values.not_attempted ?? 0)}</td>
                        <td>{String(totalAbstentions ?? "—")}</td>
                      </tr>;
                    })}</tbody>
                  </table>
                  <p className="subtle">
                    Coverage denominator: all frozen cases. An abstention is a completed prediction;
                    citation-validator downgrades and model abstentions are distinguished in the full metrics.
                  </p>
                </details>

                <details>
                  <summary>Citation validity and human semantic support</summary>
                  <table>
                    <thead><tr><th>Method</th><th>Valid citations</th><th>Structural validity rate</th><th>Semantic rate</th><th>Review coverage</th></tr></thead>
                    <tbody>{(["lexical", "semantic", "hybrid"] as const).map(method => {
                      const citation = citationByMethod[method] ?? {};
                      const support = semanticByMethod[method] ?? {};
                      const valid = citation.validation_observations;
                      return <tr key={method}>
                        <td>{method}</td>
                        <td>{`${String(citation.valid ?? 0)} / ${String(valid ?? 0)}`}</td>
                        <td>{typeof citation.rate === "number"
                          ? `${(citation.rate * 100).toFixed(1)}%`
                          : "—"}</td>
                        <td>{typeof support.rate === "number"
                          ? `${(support.rate * 100).toFixed(1)}%`
                          : "unreviewed"}</td>
                        <td>{typeof support.review_coverage === "number"
                          ? `${(support.review_coverage * 100).toFixed(1)}%`
                          : "—"}</td>
                      </tr>;
                    })}</tbody>
                  </table>
                  <p className="subtle">
                    Structural citation validation does not establish semantic support. Semantic
                    rates include only human-reviewed structurally valid citations.
                  </p>
                </details>

                <details>
                  <summary>Completion latency</summary>
                  <table>
                    <thead><tr><th>Method</th><th>Samples</th><th>Mean</th><th>p50</th><th>p95</th></tr></thead>
                    <tbody>{Object.entries(latencyByMethod).map(([method, values]) => <tr key={method}>
                      <td>{method}</td>
                      <td>{String(values.samples ?? 0)}</td>
                      <td>{typeof values.mean_ms === "number" ? `${values.mean_ms.toFixed(1)} ms` : "—"}</td>
                      <td>{typeof values.p50_ms === "number" ? `${values.p50_ms.toFixed(1)} ms` : "—"}</td>
                      <td>{typeof values.p95_ms === "number" ? `${values.p95_ms.toFixed(1)} ms` : "—"}</td>
                    </tr>)}</tbody>
                  </table>
                  <p className="subtle">Latency includes completed and failed calls that recorded a duration.</p>
                </details>

                <details>
                  <summary>Full metrics JSON</summary>
                  <pre>{JSON.stringify(m, null, 2)}</pre>
                </details>
              </div>
            </article>
          );
        })}

        {/* Snapshot comparison */}
        {snapshots.length >= 2 && (
          <section>
            <h3>Compare two snapshots</h3>
            <p>Select a baseline snapshot (A) and a comparison snapshot (B) to see improvement deltas.</p>
            <div className="form-grid">
              <label>
                Snapshot A (baseline)
                <select
                  value={baseSnapshotId}
                  onChange={(e) => { setBaseSnapshotId(e.target.value); setCompareSnapshotId(""); setCompareResult(null); }}
                >
                  <option value="">Select snapshot A</option>
                  {snapshots.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.dataset_version} · {new Date(s.created_at).toLocaleString()}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Snapshot B (new experiment)
                <select value={compareSnapshotId} onChange={(e) => { setCompareSnapshotId(e.target.value); setCompareResult(null); }}>
                  <option value="">Select snapshot B</option>
                  {snapshots.filter(s => s.id !== baseSnapshotId).map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.dataset_version} · {new Date(s.created_at).toLocaleString()}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <button
              disabled={comparing || !baseSnapshotId || !compareSnapshotId || baseSnapshotId === compareSnapshotId}
              onClick={() => void runComparison(baseSnapshotId)}
            >
              {comparing ? "Comparing…" : "Compare snapshots"}
            </button>
            {compareResult && (
              <div className="stack">
                <p className="subtle">{compareResult.disclaimer}</p>
                {!compareResult.same_dataset && (
                  <p className="workflow-notice">Snapshots are from different dataset versions — comparison may not be meaningful.</p>
                )}
                {(() => {
                  const cd = compareResult.classification_delta as Record<string, unknown>;
                  if (cd?.status !== "measured") return <p className="subtle">Classification delta unavailable: {String(cd?.reason ?? "")}</p>;
                  const delta = cd.macro_f1_delta as number;
                  return (
                    <details open>
                      <summary>Classification delta</summary>
                      <table>
                        <tbody>
                          <tr><td>Accuracy</td><td>{(cd.a_accuracy as number * 100).toFixed(1)}% → {(cd.b_accuracy as number * 100).toFixed(1)}%</td><td className={delta > 0 ? "success" : ""}>{delta > 0 ? "+" : ""}{((cd.accuracy_delta as number) * 100).toFixed(1)}%</td></tr>
                          <tr><td>Macro F1</td><td>{(cd.a_macro_f1 as number * 100).toFixed(1)}% → {(cd.b_macro_f1 as number * 100).toFixed(1)}%</td><td className={delta > 0 ? "success" : ""}>{delta > 0 ? "+" : ""}{(delta * 100).toFixed(1)}%</td></tr>
                        </tbody>
                      </table>
                    </details>
                  );
                })()}
                {(() => {
                  const rd = compareResult.retrieval_delta as Record<string, unknown>;
                  if (rd?.status !== "measured") return <p className="subtle">Retrieval delta unavailable: {String(rd?.reason ?? "")}</p>;
                  const methods = rd.by_method as Record<string, Record<string, unknown>>;
                  return (
                    <details open>
                      <summary>Retrieval delta</summary>
                      <table>
                        <thead><tr><th>Method</th><th>Recall@5 A→B</th><th>Δ</th><th>MRR@5 A→B</th><th>Δ</th></tr></thead>
                        <tbody>
                          {Object.entries(methods).map(([method, vals]) => {
                            const rd5 = vals.recall_at_5_delta as number;
                            const rm5 = vals.mrr_at_5_delta as number;
                            return (
                              <tr key={method}>
                                <td>{method}</td>
                                <td>{((vals.a_recall_at_5 as number) * 100).toFixed(1)}% → {((vals.b_recall_at_5 as number) * 100).toFixed(1)}%</td>
                                <td className={rd5 > 0 ? "success" : ""}>{rd5 > 0 ? "+" : ""}{(rd5 * 100).toFixed(1)}%</td>
                                <td>{(vals.a_mrr_at_5 as number).toFixed(3)} → {(vals.b_mrr_at_5 as number).toFixed(3)}</td>
                                <td className={rm5 > 0 ? "success" : ""}>{rm5 > 0 ? "+" : ""}{rm5.toFixed(3)}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </details>
                  );
                })()}
              </div>
            )}
          </section>
        )}
      </section>
    </>
  );
}
