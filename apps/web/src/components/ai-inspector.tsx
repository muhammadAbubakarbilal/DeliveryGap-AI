"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, message } from "@/lib/api";
import { processingLabel } from "@/lib/workflow-language";
import { useSession } from "./shell";

type ProviderAttempt = {
  attempt?: number;
  model?: string;
  status?: number;
  elapsed_ms?: number;
  usage?: Record<string, number>;
  failure?: Record<string, unknown>;
};
type Candidate = {
  id?: string;
  title?: string;
  source_span_id?: string;
  bm25_score?: number;
  cosine_similarity?: number;
  rrf_score?: number;
  fused_rank?: number;
  lexical_rank?: number;
  semantic_rank?: number;
};
type Segment = {
  request_index?: number;
  start?: number;
  end?: number;
  status?: string;
  error?: string;
  classification?: string;
  summary?: string;
  citation_valid?: boolean;
  candidates?: Candidate[];
  retrieval_rankings?: Record<string, Candidate[]>;
  citation_validation?: Record<string, unknown>;
  input_quote?: string;
  evidence_quote?: string;
  predicted_classification?: string;
  classification_status?: string;
};
type Provenance = {
  trace_id?: string;
  operation_id?: string;
  trace_stages?: Array<{name?: string; latency_ms?: number; status?: string}>;
  provider?: string;
  model?: string;
  prompt_version?: string;
  prompt_sha256?: string;
  inference?: string;
  inference_provenance?: string;
  retrieval?: string;
  retrieval_backend?: string;
  retrieval_parameters?: {
    candidate_limit?: number;
    top_k?: number;
    rrf_k?: number;
    embedding_dimensions?: number;
    embedding_model?: string;
  };
  retrieval_provenance?: {
    method?: string;
    scores_are_confidence?: boolean;
  };
  retrieval_rankings?: Record<string, Candidate[]>;
  processing_time_ms?: number;
  stage_timings_ms?: Record<string, number>;
  provider_attempts?: ProviderAttempt[];
  failure?: Record<string, unknown>;
  request_segments?: Segment[];
  request_count?: number;
  human_review_state?: unknown;
  generation_status?: string;
  generation_warning?: string;
  recommendations?: unknown;
  warning?: string;
  corpus_size?: number;
  records_sha256?: string;
};
type Run = {
  id: string;
  kind: string;
  status: string;
  error: string | null;
  attempts: number;
  created_at: string;
  provenance: Provenance;
};

type Baseline = { id: string; number: number };
type RagCandidate = {
  requirement_version_id: string;
  requirement_code: string;
  title: string;
  source_span_id?: string;
  source_document_id?: string;
  source_document_version_id?: string;
  source_document_title?: string;
  filename?: string;
  locator?: string;
  bm25_score?: number;
  cosine_similarity?: number;
  lexical_rank?: number;
  semantic_rank?: number;
  rrf_score?: number;
  fused_rank?: number;
};
type RagChunk = {
  chunk_id: string;
  span_id: string;
  document_id: string;
  document_version_id: string;
  document_title: string;
  filename: string;
  locator: string;
  char_start: number;
  char_end: number;
  text: string;
};
type RagSearchResult = {
  trace_id: string;
  original_query: string;
  normalized_query: string;
  retrieval_configuration: Record<string, unknown>;
  rankings: Record<string, RagCandidate[]>;
  selected_context: RagCandidate[];
  excluded_evidence: RagCandidate[];
  chunks: RagChunk[];
  retrieval_latency_ms: number;
};

const KIND_LABELS: Record<string, string> = {
  analysis: "Change analysis",
  extraction: "Requirement extraction",
  requirement_quality: "Requirement quality",
  assistant: "Project assistant",
  delivery_intelligence: "Delivery Intelligence",
  recovery_recommendation: "Recovery recommendation",
  workflow_explanation: "Workflow explanation",
  evidence_discovery: "Evidence discovery",
  evaluation: "Evaluation run",
  report: "Executive report",
};

function ProviderAttempts({ attempts }: { attempts?: ProviderAttempt[] }) {
  if (!attempts?.length) return null;
  return (
    <details>
      <summary>Provider calls ({attempts.length})</summary>
      <table>
        <thead><tr><th>#</th><th>Model</th><th>HTTP</th><th>Elapsed ms</th><th>Tokens</th><th>Failure</th></tr></thead>
        <tbody>
          {attempts.map((a, i) => (
            <tr key={i}>
              <td>{a.attempt ?? i + 1}</td>
              <td>{a.model ?? "—"}</td>
              <td>{a.status ?? "—"}</td>
              <td>{a.elapsed_ms?.toFixed(1) ?? "—"}</td>
              <td>{a.usage ? Object.entries(a.usage).map(([k, v]) => `${k}:${v}`).join(" ") : "—"}</td>
              <td>{a.failure ? JSON.stringify(a.failure) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function RetrievalRankings({ rankings }: { rankings?: Record<string, Candidate[]> }) {
  if (!rankings) return null;
  const methods = Object.keys(rankings).filter(m => rankings[m]?.length);
  if (!methods.length) return null;
  return (
    <details>
      <summary>Retrieval rankings</summary>
      {methods.map(method => (
        <div key={method}>
          <strong>{method}</strong>
          <table>
            <thead>
              <tr>
                <th>Rank</th><th>Span ID</th>
                {method === "lexical" && <th>BM25</th>}
                {method === "semantic" && <th>Cosine</th>}
                {method === "hybrid" && <th>RRF score</th>}
              </tr>
            </thead>
            <tbody>
              {(rankings[method] ?? []).map((c, i) => (
                <tr key={c.id ?? i}>
                  <td>{i + 1}</td>
                  <td>{c.source_span_id ?? c.id ?? "—"}</td>
                  {method === "lexical" && <td>{c.bm25_score?.toFixed(4) ?? "—"}</td>}
                  {method === "semantic" && <td>{c.cosine_similarity?.toFixed(4) ?? "—"}</td>}
                  {method === "hybrid" && <td>{c.rrf_score?.toFixed(6) ?? "—"}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </details>
  );
}

function Segments({ segments }: { segments?: Segment[] }) {
  if (!segments?.length) return null;
  return (
    <details>
      <summary>Request segments ({segments.length})</summary>
      {segments.map((seg, i) => (
        <article key={i} className="source-row">
          <div>
            <span className="badge">{seg.classification ?? seg.predicted_classification ?? "—"} · {seg.status ?? seg.classification_status ?? "—"}</span>
            {seg.summary && <p>{seg.summary}</p>}
            {seg.error && <p role="alert" className="alert">{seg.error}</p>}
            <small>
              Segment {(seg.request_index ?? i) + 1}
              {seg.start != null && seg.end != null ? ` · chars [${seg.start}, ${seg.end})` : ""}
              {seg.citation_valid != null ? ` · citation ${seg.citation_valid ? "valid" : "invalid"}` : ""}
            </small>
            <RetrievalRankings rankings={seg.retrieval_rankings} />
          </div>
        </article>
      ))}
    </details>
  );
}

function StageTiming({ timings }: { timings?: Record<string, number> }) {
  if (!timings || !Object.keys(timings).length) return null;
  return (
    <details>
      <summary>Stage timings</summary>
      <table>
        <thead><tr><th>Stage</th><th>ms</th></tr></thead>
        <tbody>
          {Object.entries(timings).map(([stage, ms]) => (
            <tr key={stage}><td>{stage}</td><td>{ms.toFixed(1)}</td></tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function TraceSummary({ provenance }: { provenance: Provenance }) {
  const stages = provenance.trace_stages ?? [];
  return (
    <div>
      {(provenance.trace_id || provenance.operation_id) && (
        <p><strong>Trace ID:</strong> <code>{provenance.trace_id ?? provenance.operation_id}</code></p>
      )}
      {!!stages.length && (
        <table>
          <thead><tr><th>Stage</th><th>Status</th><th>ms</th></tr></thead>
          <tbody>
            {stages.map((stage, index) => (
              <tr key={`${stage.name ?? "stage"}-${index}`}>
                <td>{stage.name ?? "—"}</td>
                <td>{stage.status ?? "—"}</td>
                <td>{stage.latency_ms?.toFixed(1) ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export function AiInspector({ projectId }: { projectId: string }) {
  const session = useSession();
  const [runs, setRuns] = useState<Run[]>([]);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [detailRun, setDetailRun] = useState<Run | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [ragBaseline, setRagBaseline] = useState("");
  const [ragQuery, setRagQuery] = useState("");
  const [ragBusy, setRagBusy] = useState(false);
  const [ragError, setRagError] = useState("");
  const [ragResult, setRagResult] = useState<RagSearchResult | null>(null);

  useEffect(() => {
    let active = true;
    // The loading flag is set as a local variable and committed via setState after the API call.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    api<Run[]>(`/projects/${projectId}/ai-inspector?page=${page}`)
      .then(rows => { if (active) { setRuns(rows); setLoading(false); } })
      .catch(e => { if (active) { setError(message(e)); setLoading(false); } });
    return () => { active = false; };
  }, [projectId, page]);

  useEffect(() => {
    let active = true;
    api<Baseline[]>(`/projects/${projectId}/baselines`)
      .then(rows => {
        if (active) {
          setBaselines(rows);
          setRagBaseline(rows[0]?.id ?? "");
        }
      })
      .catch(reason => {
        if (active) setRagError(message(reason));
      });
    return () => { active = false; };
  }, [projectId]);

  async function loadDetail(operationId: string) {
    setDetailLoading(true);
    setDetailError("");
    setDetailRun(null);
    try {
      const detail = await api<Run>(`/projects/${projectId}/ai-inspector/${operationId}`);
      setDetailRun(detail);
    } catch (e) {
      setDetailError(message(e));
    } finally {
      setDetailLoading(false);
    }
  }

  async function runRag(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setRagBusy(true);
    setRagError("");
    setRagResult(null);
    try {
      const result = await api<RagSearchResult>(
        `/projects/${projectId}/ai-inspector/rag-search`,
        {
          method: "POST",
          body: JSON.stringify({
            baseline_id: ragBaseline,
            query: ragQuery,
            top_k: 5,
            candidate_limit: 40,
            rrf_k: 60,
          }),
        },
        session.csrf_token,
      );
      setRagResult(result);
    } catch (reason) {
      setRagError(message(reason));
    } finally {
      setRagBusy(false);
    }
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ADVANCED · ENGINEERING WORKSPACE</div>
          <h1>AI Inspector</h1>
          <p>
            Inspect saved model runs, retrieval configuration, validation state, latency, and
            provider failures. Secrets, raw prompts, and source text are redacted.
          </p>
        </div>
      </div>
      <section className="panel" aria-labelledby="rag-explorer-title">
        <h2 id="rag-explorer-title">RAG Explorer</h2>
        <p className="subtle">
          Run an authorized live ranking against an approved published baseline. Scores are retrieval measurements, not confidence probabilities.
        </p>
        {ragError && <p role="alert" className="alert">{ragError}</p>}
        <form className="stack" onSubmit={runRag}>
          <label>
            Published baseline
            <select value={ragBaseline} onChange={event => setRagBaseline(event.target.value)} required>
              <option value="" disabled>Choose a baseline</option>
              {baselines.map(baseline => (
                <option key={baseline.id} value={baseline.id}>Baseline {baseline.number}</option>
              ))}
            </select>
          </label>
          <label>
            Retrieval query
            <input
              value={ragQuery}
              onChange={event => setRagQuery(event.target.value)}
              minLength={1}
              maxLength={20000}
              required
            />
          </label>
          <button className="primary" disabled={ragBusy || !ragBaseline}>
            {ragBusy ? "Retrieving…" : "Retrieve evidence"}
          </button>
        </form>
        {ragResult && (
          <div className="stack">
            <p><strong>Trace:</strong> <code>{ragResult.trace_id}</code></p>
            <p><strong>Normalized query:</strong> {ragResult.normalized_query}</p>
            <p><strong>Retrieval latency:</strong> {ragResult.retrieval_latency_ms.toFixed(1)} ms</p>
            <p><strong>Configuration:</strong> <code>{JSON.stringify(ragResult.retrieval_configuration)}</code></p>
            <details open>
              <summary>Selected context ({ragResult.selected_context.length})</summary>
              {ragResult.selected_context.map(candidate => (
                <article className="source-row" key={candidate.requirement_version_id}>
                  <strong>{candidate.requirement_code}: {candidate.title}</strong>
                  <p>
                    BM25 {candidate.bm25_score?.toFixed(4) ?? "—"} ·
                    cosine {candidate.cosine_similarity?.toFixed(4) ?? "—"} ·
                    RRF {candidate.rrf_score?.toFixed(6) ?? "—"}
                  </p>
                  <small>
                    Lexical rank {candidate.lexical_rank ?? "—"} ·
                    semantic rank {candidate.semantic_rank ?? "—"} ·
                    hybrid rank {candidate.fused_rank ?? "—"}
                  </small>
                  {candidate.source_document_title && (
                    <p>{candidate.source_document_title} · {candidate.filename} · {candidate.locator}</p>
                  )}
                </article>
              ))}
            </details>
            <details>
              <summary>Excluded evidence ({ragResult.excluded_evidence.length})</summary>
              {ragResult.excluded_evidence.map(candidate => (
                <article className="source-row" key={candidate.requirement_version_id}>
                  <strong>{candidate.requirement_code}: {candidate.title}</strong>
                  <small>Hybrid rank {candidate.fused_rank ?? "—"} · RRF {candidate.rrf_score?.toFixed(6) ?? "—"}</small>
                </article>
              ))}
            </details>
            <details>
              <summary>Retrieved source chunks ({ragResult.chunks.length})</summary>
              {ragResult.chunks.map(chunk => (
                <article className="source-row" key={chunk.chunk_id}>
                  <strong>{chunk.document_title} · {chunk.filename}</strong>
                  <small>{chunk.locator} · characters [{chunk.char_start}, {chunk.char_end})</small>
                  <blockquote>{chunk.text}</blockquote>
                </article>
              ))}
              {!ragResult.chunks.length && <p>No document chunks were available for the retrieved spans.</p>}
            </details>
          </div>
        )}
      </section>
      {error && <div className="alert" role="alert">{error}</div>}
      {loading && <p role="status">Loading AI operation history…</p>}
      <section className="panel">
        <h2>Project AI operations</h2><p className="subtle">Use this view to investigate processing and failures. Business decisions and approval controls remain in their source workflows.</p>
        {!loading && !runs.length && (
          <p>No AI operations recorded for this project yet.</p>
        )}
        {runs.map(run => {
          const p = run.provenance;
          return (
            <article className="source-row" key={run.id}>
              <div>
                <span className="badge">
                  {KIND_LABELS[run.kind] ?? run.kind} · {processingLabel(run.status)}
                </span>
                <h3>
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => void loadDetail(run.id)}
                    aria-label={`View technical details for ${KIND_LABELS[run.kind] ?? run.kind} operation ${run.id}`}
                  >
                    View technical details
                  </button>
                </h3>
                <p><strong>Recorded:</strong> {new Date(run.created_at).toLocaleString()}</p>
                {p.provider === "demo_fixture" && <p role="status" className="workflow-notice">
                  Simulated AI inference using synthetic fixtures only. This is not a live model response.
                </p>}
                {run.error && <p role="alert" className="alert">{run.error}</p>}
                {p.warning && <p className="workflow-notice">{p.warning}</p>}
                {p.failure && (
                  <p className="alert" role="alert">
                    Failure: {String(p.failure.category ?? "")} — {String(p.failure.message ?? JSON.stringify(p.failure))}
                  </p>
                )}
                <details>
                  <summary>Sanitized execution provenance</summary>
                  {p.provider && <p><strong>Provider:</strong> {p.provider} / {p.model}</p>}
                  {p.prompt_version && <p><strong>Prompt:</strong> {p.prompt_version}</p>}
                  <p><strong>Attempts:</strong> {run.attempts}</p>
                  {p.processing_time_ms != null && <p><strong>Latency:</strong> {p.processing_time_ms.toFixed(0)} ms</p>}
                  {p.inference_provenance && <p><strong>Inference:</strong> {p.inference_provenance}</p>}
                  {p.retrieval_provenance && (
                    <p>
                      <strong>Retrieval:</strong> {p.retrieval_provenance.method}
                      {p.retrieval_provenance.scores_are_confidence === false &&
                        " · Ranking scores are not confidence probabilities"}
                    </p>
                  )}
                  {p.retrieval_parameters && (
                    <p>
                      <strong>Embedding:</strong> {p.retrieval_parameters.embedding_model}
                      {" · "}Top {p.retrieval_parameters.top_k}
                      {" · "}RRF k={p.retrieval_parameters.rrf_k}
                    </p>
                  )}
                  {p.prompt_sha256 && <p><small>Prompt SHA-256: {p.prompt_sha256}</small></p>}
                  {(p.corpus_size != null || p.records_sha256) && (
                    <p><small>
                      {p.corpus_size != null && `Corpus: ${p.corpus_size} records`}
                      {p.records_sha256 && ` · Records SHA-256: ${p.records_sha256}`}
                    </small></p>
                  )}
                  <ProviderAttempts attempts={p.provider_attempts} />
                  <StageTiming timings={p.stage_timings_ms} />
                  <Segments segments={p.request_segments} />
                  <RetrievalRankings rankings={p.retrieval_rankings} />
                  {p.human_review_state != null && (
                    <details>
                      <summary>Human review state</summary>
                      <pre>{JSON.stringify(p.human_review_state, null, 2)}</pre>
                    </details>
                  )}
                </details>
              </div>            </article>
          );
        })}
        <nav aria-label="AI operation pages">
          <button disabled={page === 1 || loading} onClick={() => setPage(n => n - 1)}>Previous</button>
          {" "}Page {page}{" "}
          <button disabled={runs.length < 50 || loading} onClick={() => setPage(n => n + 1)}>Next</button>
        </nav>
      </section>
      {detailError && <div className="alert" role="alert">{detailError}</div>}
      {detailLoading && <p role="status">Loading detailed provenance…</p>}
      {detailRun && !detailLoading && (
        <section className="panel" aria-label="Operation detail">
          <div className="section-heading">
            <h2>Operation detail · {KIND_LABELS[detailRun.kind] ?? detailRun.kind}</h2>
            <button type="button" className="text-button" onClick={() => setDetailRun(null)}>Close detail</button>
          </div>
          <p><strong>ID:</strong> {detailRun.id} · <strong>Status:</strong> {processingLabel(detailRun.status)} · <strong>Attempts:</strong> {detailRun.attempts}</p>
          {detailRun.error && <p role="alert" className="alert">{detailRun.error}</p>}
          {(() => {
            const dp = detailRun.provenance;
            return (
              <div className="stack">
                <TraceSummary provenance={dp} />
                {dp.provider && <p><strong>Provider:</strong> {dp.provider} / {dp.model}</p>}
                {dp.provider === "demo_fixture" && <p role="status" className="workflow-notice">
                  Simulated AI inference using synthetic fixtures only. This is not a live model response.
                </p>}
                {dp.prompt_version && <p><strong>Prompt version:</strong> {dp.prompt_version}</p>}
                {dp.prompt_sha256 && <p><small>Prompt SHA-256: {dp.prompt_sha256}</small></p>}
                {dp.inference_provenance && <p><strong>Inference:</strong> {dp.inference_provenance}</p>}
                {dp.processing_time_ms != null && <p><strong>Latency:</strong> {dp.processing_time_ms.toFixed(0)} ms</p>}
                {dp.warning && <p className="workflow-notice">{dp.warning}</p>}
                {dp.failure && (
                  <p className="alert" role="alert">
                    Failure: {String(dp.failure.category ?? "")} — {String(dp.failure.message ?? "")}
                  </p>
                )}
                <ProviderAttempts attempts={dp.provider_attempts} />
                <StageTiming timings={dp.stage_timings_ms} />
                <Segments segments={dp.request_segments} />
                {dp.human_review_state != null && (
                  <details open>
                    <summary>Human review state (full findings context)</summary>
                    <pre>{JSON.stringify(dp.human_review_state, null, 2)}</pre>
                  </details>
                )}
              </div>
            );
          })()}
        </section>
      )}
    </>
  );
}
