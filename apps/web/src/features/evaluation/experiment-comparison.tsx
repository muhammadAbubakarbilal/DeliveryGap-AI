"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";
import { ProviderObservations } from "@/components/shared/provider-observations";

type Operation = components["schemas"]["OperationOut"];
type Catalog = components["schemas"]["EvaluationCatalog"];
type PromptTemplate = {
  id: string;
  name: string;
  version: string;
  purpose: string;
  template_sha256: string;
  model_compatibility: string[];
  active: boolean;
  change_description: string;
  created_at: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function metric(value: unknown): string {
  return typeof value === "number" ? value.toFixed(3) : "—";
}

function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

function methodLabel(method: string): string {
  if (method === "lexical") return "BM25-only";
  if (method === "semantic") return "Vector-only";
  return "Hybrid BM25 + vector + RRF";
}

export function ExperimentComparison({
  projectId,
  canRun,
  externalAiConsent,
}: {
  projectId: string;
  canRun: boolean;
  externalAiConsent: boolean;
}) {
  const session = useSession();
  const base = `/projects/${projectId}`;
  const [jobs, setJobs] = useState<Operation[]>([]);
  const [busy, setBusy] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [promptHistory, setPromptHistory] = useState<PromptTemplate[]>([]);
  const requestKey = useRef<{payload: string; key: string} | null>(null);

  // Experiment comparison state
  type CompareRunResult = {
    runs?: Array<{
      id: string;
      label: string;
      config?: Record<string, unknown>;
      config_sha256?: string;
      dataset_sha256?: string;
      metrics?: Record<string, number | null>;
      prediction_coverage?: Record<string, unknown>;
      latency_p95_ms?: number | null;
      label_agreement_status?: string;
      generated_at?: string;
    }>;
    summary?: Record<string, {
      status?: string;
      best?: string;
      best_value?: number;
      worst?: string;
      worst_value?: number;
      difference?: number;
      conclusion?: string;
    }>;
    note?: string;
  };
  const [compareResult, setCompareResult] = useState<CompareRunResult | null>(null);
  const [compareBusy, setCompareBusy] = useState(false);
  const [compareError, setCompareError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const [rows, options] = await Promise.all([
          api<Operation[]>(`${base}/operations?kind=evaluation&page=${page}`, { signal: controller.signal }),
          api<Catalog>(`${base}/evaluation-catalog`, { signal: controller.signal }),
        ]);
        setCatalog(options);
        setJobs(rows);
        void api<PromptTemplate[]>(`${base}/prompt-templates`, { signal: controller.signal })
          .then(prompts => { if (!controller.signal.aborted) setPromptHistory(prompts); })
          .catch(() => {});
        if (rows.some(row => row.status === "queued" || row.status === "running")) {
          timer = setTimeout(load, 3000);
        }
      } catch (reason) {
        if (!controller.signal.aborted) setError(message(reason));
      }
    }
    void load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [base, refresh, page]);

  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!confirmed || !externalAiConsent || !canRun) return;
    const form = new FormData(event.currentTarget);
    const dataset = catalog?.datasets.find(item => item.id === selectedDatasetId);
    if (!dataset) return;
    const payload = JSON.stringify({
      fixture_id: dataset.kind === "synthetic" ? dataset.id : null,
      project_dataset_version_id: dataset.kind === "project" ? dataset.project_dataset_version_id : null,
      completion_model:form.get("model"),
      prompt_version:form.get("prompt"), classification_method:form.get("method"),
      candidate_limit:Number(form.get("candidate_limit")), rrf_k:Number(form.get("rrf_k")),
      retrieval_only:form.get("retrieval_only") === "on",
      confirm_synthetic_provider_send: dataset.kind === "synthetic" ? true : undefined,
    });
    if (requestKey.current?.payload !== payload) requestKey.current = {payload, key:crypto.randomUUID()};
    setBusy(true);
    try {
      await api<Operation>(
        `${base}/evaluation-jobs`,
        {
          method: "POST",
          body: payload,
          headers: { "Idempotency-Key": requestKey.current.key },
        },
        session.csrf_token,
      );
      requestKey.current = null;
      setConfirmed(false);
      setRefresh(value => value + 1);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function cancel(operationId: string) {
    setError("");
    setBusy(true);
    try {
      await api(`${base}/operations/${operationId}/cancel`, { method: "POST" }, session.csrf_token);
      setRefresh(value => value + 1);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function compareSelected() {
    if (selected.length < 2) return;
    setCompareBusy(true);
    setCompareError("");
    setCompareResult(null);
    try {
      const result = await api<CompareRunResult>(
        `${base}/evaluation-snapshots/compare-experiments`,
        {
          method: "POST",
          body: JSON.stringify({
            operation_ids: selected,
            labels: selected.map((_, i) => `Run ${i + 1}`),
          }),
        },
        session.csrf_token,
      );
      setCompareResult(result);
    } catch (reason) {
      setCompareError(message(reason));
    } finally {
      setCompareBusy(false);
    }
  }

  return <section className="panel" aria-labelledby="experiment-comparison-title">
    <h2 id="experiment-comparison-title">AI Evaluation Lab</h2>
    <p>Compare BM25-only, vector-only and hybrid rankings on synthetic fixtures or your frozen, human-labeled project dataset. Scores are retrieval measurements, not confidence.</p>
    {!externalAiConsent && <p className="workflow-notice" role="status">A project lead must enable external AI processing before a hosted synthetic evaluation can run.</p>}
    {canRun && externalAiConsent && <form className="stack" onSubmit={run}>
      {!catalog && <p role="status">Loading evaluation configuration…</p>}
      <label>Evaluation dataset<select name="dataset" required value={selectedDatasetId} onChange={event => {setSelectedDatasetId(event.currentTarget.value); setConfirmed(false);}}><option value="" disabled>Choose a reviewed dataset</option>{catalog?.datasets.map(dataset => <option key={dataset.id} value={dataset.id}>{dataset.kind === "project" ? "Project · " : "Synthetic · "}{dataset.id} · {dataset.cases} cases · {dataset.review_status}</option>)}</select></label>
      <label>Configured completion model<select name="model" required>{catalog?.completion_models.map(model => <option key={model}>{model}</option>)}</select></label>
      <label>Prompt version<select name="prompt" required>{catalog?.prompt_versions.map(prompt => <option key={prompt}>{prompt}</option>)}</select></label>
      <label>Classification evidence method<select name="method" defaultValue="hybrid"><option value="lexical">BM25-only</option><option value="semantic">Dense-only</option><option value="hybrid">RRF hybrid</option><option value="all">Compare all methods (up to 3 model responses per case)</option></select></label>
      <p className="subtle">Comparing all methods uses up to three completion calls for each case. A provider quota failure stops later calls in the run.</p>
      <label>Candidate limit per retrieval method<input name="candidate_limit" type="number" min={1} max={40} defaultValue={40} required/></label>
      <label>RRF constant k<input name="rrf_k" type="number" min={1} max={100} defaultValue={60} required/></label>
      <label className="checkbox-field"><input name="retrieval_only" type="checkbox"/>Retrieval only (no completion calls)</label>
      {catalog && <p>Provider {catalog.provider} · embeddings {catalog.embedding_model} · candidate limit {catalog.candidate_limit} · top-k {catalog.top_k} · RRF k={catalog.rrf_k}. Only deployed model/prompt configurations are selectable.</p>}
      {catalog && <details><summary>Dataset versions, review status and SHA-256</summary><dl>{catalog.datasets.map(dataset => <div key={dataset.id}><dt>{dataset.id} · {dataset.split} · {dataset.review_status}</dt><dd><code>{dataset.sha256}</code></dd></div>)}</dl></details>}
      {!!promptHistory.length && <details>
        <summary>Prompt template history</summary>
        <table>
          <thead><tr><th>Name</th><th>Version</th><th>Active</th><th>SHA-256</th><th>Change</th></tr></thead>
          <tbody>{promptHistory.map(prompt => (
            <tr key={prompt.id}>
              <td>{prompt.name}</td>
              <td>{prompt.version}</td>
              <td>{prompt.active ? "Yes" : "No"}</td>
              <td><code>{prompt.template_sha256}</code></td>
              <td>{prompt.change_description || "—"}</td>
            </tr>
          ))}</tbody>
        </table>
      </details>}
      <label className="checkbox-field">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={event => setConfirmed(event.currentTarget.checked)}
          required
        />
        {selectedDatasetId && catalog?.datasets.find(dataset => dataset.id === selectedDatasetId)?.kind === "synthetic"
          ? "I authorize sending the selected versioned synthetic evaluation fixture to the configured hosted AI provider for this run."
          : "I authorize sending this project's reviewer-labeled cases to the configured hosted AI provider."}
      </label>
      <button className="primary" disabled={busy || !confirmed || !catalog}>
        {busy ? "Queueing evaluation…" : "Run retrieval comparison"}
      </button>
    </form>}
    {canRun && !externalAiConsent && <p>Ask a project lead to enable provider consent in project settings; UI access does not bypass server authorization.</p>}
    {error && <p role="alert">{error} <button onClick={() => { setError(""); setRefresh(value => value + 1); }}>Refresh evaluations</button></p>}
    {!jobs.length && <p>No saved evaluation runs yet.</p>}
    {selected.length > 0 && <section aria-label="Selected experiment comparison"><h3>Selected run comparison</h3><p>Compare quality only when dataset hashes, review status and completion coverage are compatible. Configuration differences are intentional experimental variables, not proof of improvement.</p>
      <div className="table-scroll"><table><caption>Saved observations; unavailable measurements remain unknown</caption><thead><tr><th>Run</th><th>Dataset hash</th><th>Method</th><th>Coverage</th><th>Macro F1</th></tr></thead><tbody>{jobs.filter(job => selected.includes(job.id)).map(job => {
        const result = job.result ?? {}; const dataset = isRecord(result.dataset) ? result.dataset : {}; const config = isRecord(result.config) ? result.config : {}; const coverage = isRecord(result.prediction_coverage) ? result.prediction_coverage : {}; const quality = isRecord(result.classification_quality) ? result.classification_quality : {};
        return <tr key={job.id}><td>{job.id}</td><td>{String(dataset.sha256 ?? "Unknown")}</td><td>{String(config.classification_retrieval_method ?? "Unknown")}</td><td>{String(coverage.predicted_cases ?? "?")} / {String(coverage.total_cases ?? "?")}</td><td>{metric(quality.macro_f1)}</td></tr>;
      })}</tbody></table></div>

      {/* Full side-by-side comparison via compare-experiments endpoint */}
      <div>
        {compareError && <p role="alert" className="alert">{compareError}</p>}
        <button
          className="primary"
          disabled={compareBusy || selected.length < 2}
          onClick={() => void compareSelected()}
        >
          {compareBusy ? "Comparing…" : `Compare ${selected.length} selected run${selected.length !== 1 ? "s" : ""} side-by-side`}
        </button>
      </div>

      {compareResult && (
        <div className="stack">
          {compareResult.note && (
            <p className="workflow-notice">{compareResult.note}</p>
          )}
          {!!compareResult.runs?.length && (
            <div className="table-scroll">
              <table>
                <caption>Side-by-side metric comparison — unavailable metrics shown as —</caption>
                <thead>
                  <tr>
                    <th>Metric</th>
                    {compareResult.runs.map(r => (
                      <th key={r.id}>{r.label}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(["accuracy","macro_f1","recall_at_5","ndcg_at_5","mrr_at_5","citation_precision","mean_groundedness_automated"] as const).map(key => (
                    <tr key={key}>
                      <th scope="row">
                        {key.replaceAll("_", " ")}
                        {key === "mean_groundedness_automated" && " ⚠"}
                      </th>
                      {compareResult.runs!.map(r => (
                        <td key={r.id}>{metric(r.metrics?.[key])}</td>
                      ))}
                    </tr>
                  ))}
                  <tr>
                    <th scope="row">Dataset SHA-256</th>
                    {compareResult.runs.map(r => (
                      <td key={r.id}><code>{String(r.dataset_sha256 ?? "—").slice(0,16)}…</code></td>
                    ))}
                  </tr>
                  <tr>
                    <th scope="row">Config SHA-256</th>
                    {compareResult.runs.map(r => (
                      <td key={r.id}><code>{String(r.config_sha256 ?? "—").slice(0,16)}…</code></td>
                    ))}
                  </tr>
                </tbody>
              </table>
              <p className="subtle">
                ⚠ mean_groundedness_automated is an automated LLM-based assessment,
                not ground truth. It requires human review before informing decisions.
              </p>
            </div>
          )}

          {/* Comparison summary — only asserts "better" when difference > 0.01 */}
          {compareResult.summary && Object.keys(compareResult.summary).length > 0 && (
            <details>
              <summary>Metric comparison summary</summary>
              <dl>
                {Object.entries(compareResult.summary).map(([key, val]) => (
                  <div key={key}>
                    <dt>{key.replaceAll("_", " ")}</dt>
                    <dd>
                      {val.status === "insufficient_data"
                        ? "Insufficient data"
                        : val.conclusion ?? "—"}
                    </dd>
                  </div>
                ))}
              </dl>
            </details>
          )}
        </div>
      )}
    </section>}
    <div className="stack">
      {jobs.map(job => {
        const result = isRecord(job.result) ? job.result : null;
        const dataset = result && isRecord(result.dataset) ? result.dataset : null;
        const config = result && isRecord(result.config) ? result.config : null;
        const reviewedRetrieval = result && isRecord(result.retrieval_quality_by_method_at_5)
          ? result.retrieval_quality_by_method_at_5
          : null;
        const retrieval = reviewedRetrieval
          ? reviewedRetrieval
          : result && isRecord(result.provisional_retrieval_metrics_by_method_at_5)
            ? result.provisional_retrieval_metrics_by_method_at_5
            : null;
        const classification = result && isRecord(result.classification_quality)
          ? result.classification_quality
          : null;
        const classificationByMethod = result && isRecord(result.classification_quality_by_method)
          ? result.classification_quality_by_method
          : null;
        const coverageByMethod = result && isRecord(result.classification_coverage_by_method)
          ? result.classification_coverage_by_method
          : null;
        const latency = result && isRecord(result.latency) ? result.latency : null;
        const coverage = result && isRecord(result.prediction_coverage)
          ? result.prediction_coverage
          : null;
        const citation = result && isRecord(result.citation_validation)
          ? result.citation_validation
          : null;
        return <article className="panel" key={job.id}>
          <h3>Experiment · {job.display_status ?? job.status} · {new Date(job.created_at).toLocaleString()}</h3>
          <label className="checkbox-field"><input type="checkbox" checked={selected.includes(job.id)} disabled={!selected.includes(job.id) && selected.length >= 2} onChange={event => setSelected(ids => event.target.checked ? [...ids, job.id] : ids.filter(id => id !== job.id))}/>Compare run {job.id}</label>
          {job.error && <p role="alert">{job.error}</p>}
          {canRun && (job.status === "queued" || job.status === "running") && <button disabled={busy} onClick={() => { void cancel(job.id); }}>Cancel experiment</button>}
          {result && <>
            {dataset && <p>Dataset {String(dataset.version)} · family {String(dataset.family_id)} · {String(dataset.split)} · labels {String(dataset.review_status)}</p>}
            <p>{String(result.label_agreement_status ?? "No classification metric status reported")}</p>
            {classification
              ? <p>Classification · macro precision {metric(classification.macro_precision)} · macro recall {metric(classification.macro_recall)} · macro F1 {metric(classification.macro_f1)}</p>
              : <p role="status">Classification quality is withheld until every prediction is complete and the fixture is human-reviewed, adjudicated, and held out by project family.</p>}
            {config?.classification_retrieval_method === "all" && <div>
              <h4>Downstream classification by evidence method</h4>
              <p>Each method received the same request and frozen evidence set. Quality scores require a human-reviewed, held-out dataset and complete predictions.</p>
              <div className="table-scroll"><table>
                <caption>Per-method model outputs and eligible classification metrics</caption>
                <thead><tr><th scope="col">Evidence method</th><th scope="col">Predictions</th><th scope="col">Failed / not attempted</th><th scope="col">Macro F1</th></tr></thead>
                <tbody>{["lexical", "semantic", "hybrid"].map(method => {
                  const quality = classificationByMethod && isRecord(classificationByMethod[method])
                    ? classificationByMethod[method]
                    : null;
                  const coverageForMethod = coverageByMethod && isRecord(coverageByMethod[method])
                    ? coverageByMethod[method]
                    : null;
                  return <tr key={method}>
                    <th scope="row">{methodLabel(method)}</th>
                    <td>{String(coverageForMethod?.predicted_cases ?? 0)} / {String(coverageForMethod?.total_cases ?? 0)}</td>
                    <td>{String(coverageForMethod?.failed_cases ?? 0)} / {String(coverageForMethod?.not_attempted_cases ?? 0)}</td>
                    <td>{metric(quality?.macro_f1)}</td>
                  </tr>;
                })}</tbody>
              </table></div>
            </div>}
            {retrieval
              ? <div className="table-scroll"><table>
                <caption>{reviewedRetrieval
                  ? "Human-reviewed identical-case retrieval ablation metrics"
                  : "Provisional retrieval ablation against proposed labels (not ground truth)"}</caption>
                <thead><tr><th scope="col">Method</th><th scope="col">Recall@1</th><th scope="col">Recall@3</th><th scope="col">Recall@5</th><th scope="col">MRR@5</th><th scope="col">nDCG@5</th><th scope="col">Cases scored</th></tr></thead>
                <tbody>{["lexical", "semantic", "hybrid"].map(method => {
                  const values: Record<string, unknown> = isRecord(retrieval[method])
                    ? retrieval[method]
                    : {};
                  const recall: Record<string, unknown> = isRecord(values.recall_at_k)
                    ? values.recall_at_k
                    : {};
                  return <tr key={method}>
                    <th scope="row">{methodLabel(method)}</th>
                    <td>{metric(recall["1"])}</td>
                    <td>{metric(recall["3"])}</td>
                    <td>{metric(recall["5"] ?? values.recall_at_5)}</td>
                    <td>{metric(values.mrr_at_5)}</td>
                    <td>{metric(values.ndcg_at_5)}</td><td>{String(values.cases_scored ?? "Unknown")}</td>
                  </tr>;
                })}</tbody>
              </table></div>
              : <p role="status">No evidence references are available for retrieval scoring.</p>}
            {!reviewedRetrieval && retrieval && <p role="status">These are measured retrieval results against agent-proposed references only. Human-reviewed held-out retrieval quality remains withheld.</p>}
            <p>Prediction coverage: {String(coverage?.predicted_cases ?? 0)} / {String(coverage?.total_cases ?? 0)}. Citation-valid outputs: {String(citation?.valid ?? 0)} / {String(citation?.cases_with_prediction ?? 0)} (rate {metric(citation?.validity_rate)}).</p>
            {result.abstention_quality && <details><summary>Abstention measurements</summary><pre>{formatJson(result.abstention_quality)}</pre></details>}
            {isRecord(result.faithfulness) && (
              <details>
                <summary>
                  Faithfulness / groundedness — automated assessment
                  {isRecord(result.faithfulness) && typeof (result.faithfulness as Record<string, unknown>).mean_groundedness === "number"
                    ? ` · ${((result.faithfulness as Record<string, number>).mean_groundedness * 100).toFixed(1)}% grounded`
                    : " · unavailable"}
                </summary>
                <p className="workflow-notice">
                  {String((result.faithfulness as Record<string, string>).assessment_note ?? "LLM-based verification is an automated assessment, not ground truth.")}
                </p>
                <pre>{formatJson(result.faithfulness)}</pre>
              </details>
            )}
            {latency && <details><summary>Measured latency and provider failures</summary><pre>{formatJson(latency)}</pre></details>}
            <ProviderObservations result={result}/>
            <p>Exact citation validity does not establish semantic support. Human citation support: {isRecord(result.human_citation_support) ? String(result.human_citation_support.status) : "Not reviewed"}.</p>
            {classification && <details><summary>Per-class precision, recall, F1 and confusion matrix</summary><pre>{formatJson(classification)}</pre></details>}
            {Array.isArray(result.cases) && <details><summary>Case predictions and failure analysis</summary>{result.cases.filter(isRecord).map((row, index) => <article key={index}><h4>{String(row.case_id)}</h4><p>Primary prediction: {String(row.predicted_classification ?? "Not completed")}</p>{typeof row.error === "string" && <p>{row.error}</p>}<p>Exact citation: {String(row.citation_valid ?? "Not measured")}</p><p>{String(row.evidence_quote ?? "No evidence quote")}</p>{isRecord(row.classification_results) && <details><summary>Classification results by retrieval method</summary><pre>{formatJson(row.classification_results)}</pre></details>}</article>)}</details>}
            {isRecord(result.source_manifest) && <details><summary>Executed source manifest</summary><pre>{formatJson(result.source_manifest)}</pre></details>}
            {config && <details><summary>Reproducibility snapshot · prompts, models, and retrieval parameters</summary>
              <pre>{formatJson(config)}</pre>
              <p>Dataset SHA-256: {String(dataset?.sha256 ?? "unavailable")}</p>
              <p>Configuration SHA-256: {String(result.config_sha256 ?? "unavailable")}</p>
              <p>Operation snapshot SHA-256: {String(result.operation_config_sha256 ?? "unavailable")}</p>
            </details>}
            {typeof result.warning === "string" && <p>{result.warning}</p>}
          </>}
        </article>;
      })}
    </div>
    <nav aria-label="Evaluation history pages"><button disabled={page === 1} onClick={() => {setSelected([]); setPage(value => value - 1);}}>Previous evaluations</button> Page {page} <button disabled={jobs.length < 25} onClick={() => {setSelected([]); setPage(value => value + 1);}}>Next evaluations</button></nav>
  </section>;
}
