"use client";
import { processingLabel } from "@/lib/utils/workflow-language";
import { QuotedPassage } from "@/components/shared/quoted-passage";
import { ProviderObservations } from "@/components/shared/provider-observations";
import { useEffect, useRef, useState } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

type Operation = components["schemas"]["OperationOut"];
type Baseline = components["schemas"]["BaselineOut"];
type RetrievalCandidate = {
  id: string;
  title: string;
  source_quote: string;
  lexical_rank: number | null;
  bm25_score: number | null;
  semantic_rank: number | null;
  cosine_similarity: number | null;
  fused_rank: number | null;
  rrf_score: number | null;
};

type RequestSegment = {
  request_index: number;
  start: number;
  end: number;
  text: string;
  status: string;
  error?: string;
  candidates: RetrievalCandidate[];
  retrievalRankings: Record<string, RetrievalCandidate[]>;
  classification?: string;
  summary?: string;
  evidenceQuote?: string;
  citationValid?: boolean;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isCandidate(row: unknown): row is RetrievalCandidate {
    if (!isRecord(row)) return false;
    const candidate = row;
    return typeof candidate.id === "string"
      && typeof candidate.title === "string"
      && typeof candidate.source_quote === "string"
      && (typeof candidate.fused_rank === "number" || candidate.fused_rank === null)
      && (typeof candidate.lexical_rank === "number" || candidate.lexical_rank === null)
      && (typeof candidate.semantic_rank === "number" || candidate.semantic_rank === null)
      && (typeof candidate.bm25_score === "number" || candidate.bm25_score === null)
      && (typeof candidate.cosine_similarity === "number" || candidate.cosine_similarity === null)
      && (typeof candidate.rrf_score === "number" || candidate.rrf_score === null);
}

function requestSegments(result: Operation["result"]): RequestSegment[] {
  const rows = result?.request_segments;
  if (!Array.isArray(rows)) return [];
  return rows.flatMap((row): RequestSegment[] => {
    if (!isRecord(row) || !Array.isArray(row.candidates)) return [];
    const candidates = row.candidates.filter(isCandidate);
    const rawRankings = isRecord(row.retrieval_rankings) ? row.retrieval_rankings : {};
    const retrievalRankings = Object.fromEntries(
      ["lexical", "semantic", "hybrid"].map(method => [
        method,
        Array.isArray(rawRankings[method])
          ? rawRankings[method].filter(isCandidate)
          : [],
      ]),
    );
    if (typeof row.request_index !== "number" || typeof row.start !== "number"
      || typeof row.end !== "number" || typeof row.text !== "string"
      || typeof row.status !== "string") return [];
    return [{
      request_index: row.request_index,
      start: row.start,
      end: row.end,
      text: row.text,
      status: row.status,
      error: typeof row.error === "string" ? row.error : undefined,
      candidates,
      retrievalRankings,
      classification: typeof row.classification === "string" ? row.classification : undefined,
      summary: typeof row.summary === "string" ? row.summary : undefined,
      evidenceQuote: typeof row.evidence_quote === "string" ? row.evidence_quote : undefined,
      citationValid: typeof row.citation_valid === "boolean" ? row.citation_valid : undefined,
    }];
  });
}

function formatMetric(value: unknown): string {
  return typeof value === "number" ? value.toFixed(3) : "—";
}

export function GroundedAnalysis({ projectId, baselines, canWrite, canCancel, externalAiConsent, onComplete }: {
  projectId: string; baselines: Baseline[]; canWrite: boolean; canCancel: boolean; externalAiConsent: boolean; onComplete: () => void;
}) {
  const session = useSession();
  const base = `/projects/${projectId}`;
  const [jobs, setJobs] = useState<Operation[]>([]);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const key = useRef<{payload: string; value: string} | null>(null);
  const retryKeys = useRef(new Map<string, string>());
  const submitted = useRef(new Set<string>());
  const complete = useRef(onComplete);
  useEffect(() => { complete.current = onComplete; }, [onComplete]);
  useEffect(() => {
    const controller = new AbortController(); let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const rows = await api<Operation[]>(`${base}/operations?kind=analysis&page=${page}`, {signal:controller.signal});
        setJobs(rows);
        for (const row of rows) if (row.status === "succeeded" && submitted.current.delete(row.id)) {
          complete.current();
        }
        if (rows.some(row => ["queued", "running"].includes(row.status))) timer = setTimeout(load, 3000);
      } catch(e) { if (!controller.signal.aborted) setError(message(e)); }
    }
    void load(); return () => { controller.abort(); clearTimeout(timer); };
  }, [base, page, refresh]);
  return <section className="panel"><h2>Analyze a change request</h2>
    <p>Paste the client request and choose its agreed baseline. AI proposes how each requested change relates to that agreement; a lead must check the evidence and decide.</p><details><summary>How AI analysis works and its limits</summary>
    <p>DeliveryGap compares a request with passages from the selected approved scope version and proposes a finding with supporting evidence. A project lead checks the original request and cited passages before deciding. Missing evidence is not proof that scope or implementation is missing.</p>
    <p>This AI assistance has not been evaluated against a separate set of human-reviewed examples. Its suggestions are not decisions and do not change the approved scope.</p>
    {!externalAiConsent && <p role="status">A project lead must enable external AI processing in project settings before analysis can be queued.</p>}
    <p>Analysis is queued for background processing. If the available evidence cannot answer the request, the result should say that more information is needed.</p></details>
    {!externalAiConsent && <p className="workflow-notice">AI assistance is off. Ask a lead to enable it in project Settings, or record a manual proposal above.</p>}
    {error && <p role="alert">{error} <button onClick={() => {setError(""); setRefresh(n => n + 1);}}>Refresh analysis jobs</button></p>}
    {canWrite && <form className="stack" onSubmit={event => {
      event.preventDefault(); const form = new FormData(event.currentTarget);
      const payload = JSON.stringify({baseline_id:form.get("baseline"), input_text:form.get("request")});
      if (key.current?.payload !== payload) key.current = {payload, value:crypto.randomUUID()};
      setBusy(true); setError("");
      void api<Operation>(`${base}/analysis-jobs`, {method:"POST", body:payload, headers:{"Idempotency-Key":key.current.value}}, session.csrf_token)
        .then(operation => {key.current = null; submitted.current.add(operation.id); setPage(1); setRefresh(n => n + 1);})
        .catch(e => setError(message(e))).finally(() => setBusy(false));
    }}><label>Approved scope version<select name="baseline" required><option value="">Choose a version</option>{baselines.map(b => <option key={b.id} value={b.id}>Version {b.number}</option>)}</select></label>
      <label>Change request<textarea name="request" required maxLength={4000} rows={4}/></label>
      <button className="primary" disabled={busy || !baselines.length || !externalAiConsent}>Queue change analysis</button></form>}
    {!jobs.length && <p>No analysis jobs on this page.</p>}
    {jobs.map(job => <div key={job.id} data-testid={`analysis-operation-${job.id}`}><p>Analysis · {job.display_status ?? processingLabel(job.status)} · {new Date(job.created_at).toLocaleString()}</p>
      {job.error && <p role="alert">{job.error}</p>}
      {job.status === "succeeded" && isRecord(job.result) && typeof job.result.message === "string"
        && <p role="status">{job.result.message}</p>}
      {canCancel && isRecord(job.result) && <>
        <details className="panel">
          <summary>Advanced: technical run details</summary>
          <p>Project {String(job.result.project_id ?? projectId)} · Approved scope version {String(job.result.baseline_number ?? "unknown")} · {String(job.result.baseline_id ?? "unknown")}</p>
          <p>Run {String(job.result.run_id ?? "Not completed")} · Operation {job.id}</p>
          {typeof job.result.input_text === "string" && <><h3>Original client request</h3><QuotedPassage text={job.result.input_text}/></>}
          <p>Semantic retrieval backend: {String(job.result.retrieval_backend ?? "Not recorded; do not infer PostgreSQL execution")}</p>
          <p>Semantic citation support: pending human review. Exact quote matches establish source membership, not correctness. Missing information is not proof of missing implementation.</p>
          <ProviderObservations result={job.result}/>
          <p>Processing time: {formatMetric(job.result.processing_time_ms)} ms. Timings are measured worker durations, not quality or confidence scores.</p>
          {isRecord(job.result.model_metadata) && <dl>
            <dt>Provider</dt><dd>{String(job.result.model_metadata.provider ?? "unknown")}</dd>
            <dt>Completion model</dt><dd>{String(job.result.model_metadata.completion_model ?? "unknown")}</dd>
            <dt>Embedding model</dt><dd>{String(job.result.model_metadata.embedding_model ?? "unknown")}</dd>
            <dt>Embedding dimensions</dt><dd>{String(job.result.model_metadata.embedding_dimensions ?? "unknown")}</dd>
          </dl>}
          {isRecord(job.result.prompt_versions) && <dl>
            <dt>Analysis prompt</dt><dd>{String(job.result.prompt_versions.analysis ?? "unknown")} · SHA-256 {String(job.result.prompt_versions.analysis_sha256 ?? "unavailable")}</dd>
            <dt>Request decomposition prompt</dt><dd>{String(job.result.prompt_versions.decomposition ?? "unknown")} · SHA-256 {String(job.result.prompt_versions.decomposition_sha256 ?? "unavailable")}</dd>
          </dl>}
          {isRecord(job.result.experiment_config) && <details>
            <summary>Frozen retrieval and budget parameters</summary>
            <pre>{JSON.stringify(job.result.experiment_config, null, 2)}</pre>
          </details>}
          {isRecord(job.result.stage_timings_ms) && <dl>
            {Object.entries(job.result.stage_timings_ms).map(([name, value]) =>
              <div key={name}><dt>{name.replaceAll("_", " ")}</dt><dd>{formatMetric(value)} ms</dd></div>)}
          </dl>}
          {typeof job.result.config_sha256 === "string" && <p>Run configuration SHA-256: <code>{job.result.config_sha256}</code></p>}
        </details>
      </>}
      {requestSegments(job.result).map(segment => <div key={segment.request_index}>
        <h3>Request {segment.request_index + 1} · {segment.status}</h3>
        {canCancel && <details><summary>Source location details</summary><p>Source characters {segment.start}–{segment.end} (zero-based Unicode code-point offsets; end is exclusive).</p></details>}
        <QuotedPassage text={segment.text} />
        {segment.error && <p role="alert">{segment.error}</p>}
        {segment.classification && <section aria-label={`Finding for request ${segment.request_index + 1}`}>
          <h4>Proposed classification: {segment.classification}</h4>
          {segment.summary && <p>{segment.summary}</p>}
          <p>What remains uncertain: check the full source context and ask for clarification if the cited passages do not settle the request. Missing evidence is not proof of missing work.</p>
          {canCancel && <p>Technical checks: citation existence and source membership {segment.citationValid ? "passed" : "failed"}; semantic support still requires human review.</p>}
          {segment.evidenceQuote && <QuotedPassage text={segment.evidenceQuote} />}
        </section>}
        {canCancel && segment.candidates.length > 0 && <>
          <details><summary>Advanced: retrieved scope passages</summary>
            <p>Ranks and similarity scores describe retrieval only; they are not confidence values.</p>
            <h4>Retrieved baseline candidates</h4>
            <ol>{segment.candidates.map(candidate => <li key={candidate.id}>
              <strong>{candidate.title}</strong> · fused rank {candidate.fused_rank ?? "not ranked"}; lexical rank {candidate.lexical_rank ?? "not ranked"}; semantic rank {candidate.semantic_rank ?? "not ranked"}
              {candidate.source_quote && <QuotedPassage text={candidate.source_quote} />}
            </li>)}</ol>
            {(["lexical", "semantic", "hybrid"] as const).map(method => <section key={method}>
              <h4>{method === "lexical" ? "BM25-only results" : method === "semantic" ? "Vector similarity results" : "Hybrid reciprocal-rank fusion results"}</h4>
              {!segment.retrievalRankings[method]?.length && <p>No candidates for this method.</p>}
              <ol>{(segment.retrievalRankings[method] ?? []).map(candidate => <li key={candidate.id}>
                <strong>{candidate.title}</strong> · Requirement {candidate.id}
                {method === "lexical" && <> · BM25 {formatMetric(candidate.bm25_score)} · rank {candidate.lexical_rank ?? "not ranked"}</>}
                {method === "semantic" && <> · cosine similarity {formatMetric(candidate.cosine_similarity)} · rank {candidate.semantic_rank ?? "not ranked"}</>}
                {method === "hybrid" && <> · RRF score {formatMetric(candidate.rrf_score)} · fused rank {candidate.fused_rank ?? "not ranked"}</>}
                <p>Baseline BM25 rank {candidate.lexical_rank ?? "not ranked"} · vector rank {candidate.semantic_rank ?? "not ranked"} · fused rank {candidate.fused_rank ?? "not ranked"}</p>
                {candidate.source_quote && <QuotedPassage text={candidate.source_quote} />}
              </li>)}</ol>
            </section>)}
          </details>
        </>}
      </div>)}
      {canWrite && job.status === "failed" && <button disabled={busy || !externalAiConsent || job.attempts >= 3} onClick={() => {
        const retryKey = retryKeys.current.get(job.id) ?? crypto.randomUUID();
        retryKeys.current.set(job.id, retryKey);
        setBusy(true); setError("");
        void api<Operation>(`${base}/operations/${job.id}/retry`, {method:"POST", body:"{}", headers:{"Idempotency-Key":retryKey}}, session.csrf_token)
          .then(() => {retryKeys.current.delete(job.id); setRefresh(n => n + 1);})
          .catch(e => setError(message(e))).finally(() => setBusy(false));
      }}>Retry failed analysis</button>}
      {job.status === "failed" && job.attempts >= 3 && <p role="status">Retry limit reached. Start a new analysis after checking the provider or baseline.</p>}
      {canCancel && ["queued", "running"].includes(job.status) && <button disabled={busy} onClick={() => {
        setBusy(true); void api(`${base}/operations/${job.id}/cancel`, {method:"POST"}, session.csrf_token)
          .then(() => setRefresh(n => n + 1)).catch(e => setError(message(e))).finally(() => setBusy(false));
      }}>Cancel analysis</button>}</div>)}
    <nav aria-label="Analysis job pages"><button disabled={page === 1} onClick={() => setPage(p => p - 1)}>Previous jobs</button> Page {page} <button disabled={jobs.length < 25} onClick={() => setPage(p => p + 1)}>Next jobs</button></nav>
  </section>;
}
