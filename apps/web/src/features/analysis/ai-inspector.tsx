"use client";
import { useEffect, useState, type FormEvent } from "react";
import { api, message } from "@/lib/api";
import { processingLabel } from "@/lib/utils/workflow-language";
import { useSession } from "@/components/layout/shell";

// ---------------------------------------------------------------------------
// Shared types
// ---------------------------------------------------------------------------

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
  trace_stages?: Array<{ name?: string; latency_ms?: number; status?: string }>;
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
  retrieval_provenance?: { method?: string; scores_are_confidence?: boolean };
  retrieval_rankings?: Record<string, Candidate[]>;
  processing_time_ms?: number;
  stage_timings_ms?: Record<string, number>;
  provider_attempts?: ProviderAttempt[];
  failure?: Record<string, unknown>;
  request_segments?: Segment[];
  request_count?: number;
  human_review_state?: unknown;
  claim_verifications?: ClaimVerificationSummary[];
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

// ---------------------------------------------------------------------------
// Claim verification types
// ---------------------------------------------------------------------------

type ClaimVerdict =
  | "supported"
  | "partially_supported"
  | "contradicted"
  | "unsupported"
  | "unable_to_verify";

type VerifiedClaim = {
  claim_index: number;
  claim_text: string;
  span_start?: number;
  span_end?: number;
  verdict: ClaimVerdict;
  verification_method: "entailment_llm" | "no_evidence";
  llm_explanation?: string | null;
  is_llm_automated?: boolean;
  citation_check_passed?: boolean;
  supporting_evidence_ids?: string[];
  contradicting_evidence_ids?: string[];
  latency_ms?: number;
};

type ClaimVerificationSummary = {
  id?: string;
  finding_id?: string;
  status: string;
  claim_count?: number;
  supported_count?: number;
  contradicted_count?: number;
  unsupported_count?: number;
  has_contradiction?: boolean;
  policy_warning?: string | null;
  claims?: VerifiedClaim[];
  total_latency_ms?: number;
  assessment_note?: string;
  created_at?: string;
  feedback?: ClaimFeedback[];
};

type ClaimFeedback = {
  id: string;
  claim_index: number;
  reviewer_verdict: string;
  rationale?: string | null;
  actor_id: string;
  created_at: string;
};

// ---------------------------------------------------------------------------
// Adaptive RAG types
// ---------------------------------------------------------------------------

type RagCandidate = {
  requirement_version_id: string;
  requirement_code: string;
  title: string;
  source_span_id?: string;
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
type AdaptiveRetrieval = {
  query_classification?: {
    query_type?: string;
    method?: string;
    confidence?: string;
    reasoning?: string;
    latency_ms?: number;
  };
  retrieval_strategy?: string;
  original_query?: string;
  rewritten_query?: string | null;
  rewrite_rationale?: string | null;
  bm25_scores?: Array<{ id?: string; score?: number }>;
  semantic_scores?: Array<{ id?: string; score?: number }>;
  rrf_rankings?: Array<{ id?: string; rrf_score?: number; rank?: number }>;
  excluded_evidence?: Array<{ requirement_version_id?: string; requirement_code?: string }>;
  retrieval_latency_ms?: number;
  hop_steps?: number;
  multi_hop_trace?: {
    original_query: string;
    steps: Array<{
      step: number;
      subquery: string;
      original_query_connection?: string;
      retrieved_ids?: string[];
      new_ids?: string[];
      evidence_count?: number;
      latency_ms?: number;
    }>;
    all_retrieved_ids?: string[];
    total_latency_ms?: number;
    max_steps_reached?: boolean;
    deduplication_note?: string;
  } | null;
  note?: string;
};
type AdaptiveRagResult = {
  trace_id?: string;
  original_query?: string;
  normalized_query?: string;
  retrieval_configuration?: Record<string, unknown>;
  rankings?: Record<string, RagCandidate[]>;
  selected_context?: RagCandidate[];
  excluded_evidence?: RagCandidate[];
  chunks?: RagChunk[];
  retrieval_latency_ms?: number;
  adaptive_retrieval?: AdaptiveRetrieval;
  total_adaptive_latency_ms?: number;
};

// ---------------------------------------------------------------------------
// Verdict display helpers
// ---------------------------------------------------------------------------

const VERDICT_LABELS: Record<ClaimVerdict, string> = {
  supported: "Supported",
  partially_supported: "Partially supported",
  contradicted: "Contradicted",
  unsupported: "Unsupported",
  unable_to_verify: "Unable to verify",
};

const VERDICT_CLASSES: Record<ClaimVerdict, string> = {
  supported: "badge green",
  partially_supported: "badge",
  contradicted: "badge red",
  unsupported: "badge",
  unable_to_verify: "badge",
};

function verdictLabel(v: string): string {
  return VERDICT_LABELS[v as ClaimVerdict] ?? v.replaceAll("_", " ");
}
function verdictClass(v: string): string {
  return VERDICT_CLASSES[v as ClaimVerdict] ?? "badge";
}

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
  rag_search: "RAG search",
};

// ---------------------------------------------------------------------------
// Reusable sub-components (unchanged from original where possible)
// ---------------------------------------------------------------------------

function ProviderAttempts({ attempts }: { attempts?: ProviderAttempt[] }) {
  if (!attempts?.length) return null;
  return (
    <details>
      <summary>Provider calls ({attempts.length})</summary>
      <table>
        <thead>
          <tr>
            <th>#</th><th>Model</th><th>HTTP</th><th>Elapsed ms</th><th>Tokens</th><th>Failure</th>
          </tr>
        </thead>
        <tbody>
          {attempts.map((a, i) => (
            <tr key={i}>
              <td>{a.attempt ?? i + 1}</td>
              <td>{a.model ?? "—"}</td>
              <td>{a.status ?? "—"}</td>
              <td>{a.elapsed_ms?.toFixed(1) ?? "—"}</td>
              <td>
                {a.usage
                  ? Object.entries(a.usage).map(([k, v]) => `${k}:${v}`).join(" ")
                  : "—"}
              </td>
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
            <span className="badge">
              {seg.classification ?? seg.predicted_classification ?? "—"}{" "}
              · {seg.status ?? seg.classification_status ?? "—"}
            </span>
            {seg.summary && <p>{seg.summary}</p>}
            {seg.error && <p role="alert" className="alert">{seg.error}</p>}
            <small>
              Segment {(seg.request_index ?? i) + 1}
              {seg.start != null && seg.end != null
                ? ` · chars [${seg.start}, ${seg.end})`
                : ""}
              {seg.citation_valid != null
                ? ` · citation ${seg.citation_valid ? "valid" : "invalid"}`
                : ""}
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
        <thead>
          <tr><th>Stage</th><th>ms</th></tr>
        </thead>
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
        <p>
          <strong>Trace ID:</strong>{" "}
          <code>{provenance.trace_id ?? provenance.operation_id}</code>
        </p>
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

// ---------------------------------------------------------------------------
// Step 2: Claim verification panel
// ---------------------------------------------------------------------------

function ClaimVerificationPanel({
  projectId,
  findingId,
  isLead,
}: {
  projectId: string;
  findingId: string;
  isLead: boolean;
}) {
  const session = useSession();
  const [data, setData] = useState<ClaimVerificationSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  // Feedback form state
  const [feedbackIndex, setFeedbackIndex] = useState<number | null>(null);
  const [feedbackVerdict, setFeedbackVerdict] = useState("correct");
  const [feedbackRationale, setFeedbackRationale] = useState("");
  const [feedbackBusy, setFeedbackBusy] = useState(false);
  const [feedbackError, setFeedbackError] = useState("");
  const [feedbackNotice, setFeedbackNotice] = useState("");

  useEffect(() => {
    let active = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    api<ClaimVerificationSummary>(
      `/projects/${projectId}/ai-inspector/findings/${findingId}/claims`
    )
      .then(result => { if (active) { setData(result); setLoading(false); } })
      .catch(e => {
        if (active) {
          const err = e instanceof Error ? e : new Error(String(e));
          // 404 means no claim verification ran (e.g. provider unavailable during analysis).
          if ("status" in err && (err as { status: number }).status === 404) {
            setData(null);
            setLoading(false);
          } else {
            setError(message(e));
            setLoading(false);
          }
        }
      });
    return () => { active = false; };
  }, [projectId, findingId]);

  async function submitFeedback(claimIndex: number) {
    setFeedbackBusy(true);
    setFeedbackError("");
    setFeedbackNotice("");
    try {
      await api(
        `/projects/${projectId}/ai-inspector/findings/${findingId}/claims/feedback`,
        {
          method: "POST",
          body: JSON.stringify({
            claim_index: claimIndex,
            reviewer_verdict: feedbackVerdict,
            rationale: feedbackRationale || null,
          }),
        },
        session.csrf_token,
      );
      setFeedbackNotice(
        "Feedback recorded as evaluation data. It does not modify the original verification."
      );
      setFeedbackIndex(null);
      setFeedbackRationale("");
      // Refresh to show new feedback.
      const updated = await api<ClaimVerificationSummary>(
        `/projects/${projectId}/ai-inspector/findings/${findingId}/claims`
      );
      setData(updated);
    } catch (e) {
      setFeedbackError(message(e));
    } finally {
      setFeedbackBusy(false);
    }
  }

  if (loading) return <p role="status">Loading claim verification…</p>;
  if (error) return <p role="alert" className="alert">{error}</p>;
  if (!data) {
    return (
      <p className="subtle">
        No claim verification was recorded for this finding. The verification runs when a
        structured AI provider is available during analysis.
      </p>
    );
  }

  const { status, claim_count, supported_count, contradicted_count, has_contradiction,
    policy_warning, claims, assessment_note, total_latency_ms, feedback } = data;

  return (
    <section aria-labelledby="claim-verification-heading">
      <h4 id="claim-verification-heading">Claim-level verification</h4>

      {assessment_note && (
        <p className="workflow-notice">{assessment_note}</p>
      )}
      {has_contradiction && (
        <p role="alert" className="alert">
          One or more claims in this finding are contradicted by the retrieved evidence.
          Human review is required before relying on this finding.
        </p>
      )}
      {policy_warning && (
        <p className="workflow-notice">{policy_warning}</p>
      )}

      <p>
        <strong>Status:</strong> {status.replaceAll("_", " ")}{" "}
        · <strong>Claims verified:</strong> {claim_count ?? 0}{" "}
        {supported_count != null && `· Supported: ${supported_count}`}{" "}
        {contradicted_count != null && contradicted_count > 0 && `· Contradicted: ${contradicted_count}`}{" "}
        {total_latency_ms != null && `· ${total_latency_ms.toFixed(0)} ms`}
      </p>

      {status === "skipped" && (
        <p className="subtle">
          Verification was skipped — the finding had no summary to verify or the
          structured provider was unavailable.
        </p>
      )}
      {status === "no_claims_found" && (
        <p className="subtle">No verifiable factual claims were extracted from this summary.</p>
      )}

      {feedbackNotice && <p role="status" className="success">{feedbackNotice}</p>}

      {!!claims?.length && (
        <div>
          {claims.map(claim => (
            <article key={claim.claim_index} className="source-row">
              <div>
                <span className={verdictClass(claim.verdict)}>
                  {verdictLabel(claim.verdict)}
                </span>
                {claim.is_llm_automated && (
                  <span className="subtle"> · automated assessment</span>
                )}
                {claim.citation_check_passed && (
                  <span className="subtle"> · evidence located via quoted phrase</span>
                )}
                <p>{claim.claim_text}</p>
                {claim.llm_explanation && (
                  <p className="subtle">
                    <em>Assessment rationale (automated):</em> {claim.llm_explanation}
                  </p>
                )}
                {!!claim.supporting_evidence_ids?.length && (
                  <p><small>Supporting: {claim.supporting_evidence_ids.join(", ")}</small></p>
                )}
                {!!claim.contradicting_evidence_ids?.length && (
                  <p><small>Contradicting: {claim.contradicting_evidence_ids.join(", ")}</small></p>
                )}
                {claim.latency_ms != null && (
                  <p><small>Verification: {claim.latency_ms.toFixed(0)} ms</small></p>
                )}

                {/* Human feedback */}
                {isLead && feedbackIndex !== claim.claim_index && (
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => {
                      setFeedbackIndex(claim.claim_index);
                      setFeedbackError("");
                      setFeedbackNotice("");
                    }}
                  >
                    Record your assessment of this verdict
                  </button>
                )}
                {isLead && feedbackIndex === claim.claim_index && (
                  <div className="stack">
                    <label>
                      Your verdict on this automated assessment
                      <select
                        value={feedbackVerdict}
                        onChange={e => setFeedbackVerdict(e.target.value)}
                      >
                        <option value="correct">Correct</option>
                        <option value="incorrect">Incorrect</option>
                        <option value="partially_correct">Partially correct</option>
                        <option value="unable_to_assess">Unable to assess</option>
                      </select>
                    </label>
                    <label>
                      Rationale (optional, max 500 characters)
                      <input
                        value={feedbackRationale}
                        onChange={e => setFeedbackRationale(e.target.value.slice(0, 500))}
                        maxLength={500}
                      />
                    </label>
                    {feedbackError && (
                      <p role="alert" className="alert">{feedbackError}</p>
                    )}
                    <div>
                      <button
                        type="button"
                        className="primary"
                        disabled={feedbackBusy}
                        onClick={() => void submitFeedback(claim.claim_index)}
                      >
                        {feedbackBusy ? "Saving…" : "Save assessment"}
                      </button>
                      {" "}
                      <button
                        type="button"
                        onClick={() => { setFeedbackIndex(null); setFeedbackError(""); }}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Previous feedback — append-only, never modifies history */}
      {!!feedback?.length && (
        <details>
          <summary>Reviewer feedback ({feedback.length})</summary>
          <p className="subtle">
            Feedback is stored as evaluation data and does not modify the original verification.
          </p>
          {feedback.map(fb => (
            <article key={fb.id} className="source-row">
              <small>
                Claim {fb.claim_index} · {fb.reviewer_verdict.replaceAll("_", " ")}
                {fb.rationale ? ` · "${fb.rationale}"` : ""}
                {" · "}{new Date(fb.created_at).toLocaleString()}
              </small>
            </article>
          ))}
        </details>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Step 3: Adaptive RAG result display
// ---------------------------------------------------------------------------

function AdaptiveRagResult({ result }: { result: AdaptiveRagResult }) {
  const ar = result.adaptive_retrieval;
  const strategy = ar?.retrieval_strategy ?? "hybrid";

  return (
    <div className="stack">
      {ar && (
        <section aria-labelledby="rag-diagnostics-heading">
          <h3 id="rag-diagnostics-heading">Retrieval diagnostics</h3>

          {ar.note && <p className="subtle">{ar.note}</p>}

          <p>
            <strong>Strategy:</strong>{" "}
            {strategy === "multi_hop"
              ? "Multi-hop (independent parallel retrieval steps — not iterative reasoning)"
              : strategy === "hybrid_rewrite"
              ? "Hybrid with query rewriting"
              : "Standard hybrid BM25 + embedding + RRF"}
          </p>

          {ar.query_classification && (
            <p>
              <strong>Query classified as:</strong>{" "}
              {ar.query_classification.query_type?.replaceAll("_", " ")}{" "}
              · <strong>Method:</strong> {ar.query_classification.method ?? "—"}{" "}
              · <strong>Confidence:</strong> {ar.query_classification.confidence ?? "—"}
              {ar.query_classification.reasoning && (
                <span className="subtle"> · {ar.query_classification.reasoning}</span>
              )}
            </p>
          )}

          {ar.rewritten_query && ar.rewritten_query !== ar.original_query && (
            <p>
              <strong>Rewritten query:</strong> {ar.rewritten_query}
              {ar.rewrite_rationale && (
                <span className="subtle"> · {ar.rewrite_rationale}</span>
              )}
            </p>
          )}

          {ar.multi_hop_trace && (
            <details>
              <summary>
                Multi-hop trace ({ar.multi_hop_trace.steps.length} retrieval step
                {ar.multi_hop_trace.steps.length !== 1 ? "s" : ""})
              </summary>
              <p className="subtle">{ar.multi_hop_trace.deduplication_note}</p>
              {ar.multi_hop_trace.max_steps_reached && (
                <p className="workflow-notice">Maximum retrieval steps reached.</p>
              )}
              {ar.multi_hop_trace.steps.map(step => (
                <article key={step.step} className="source-row">
                  <div>
                    <strong>Step {step.step}:</strong> {step.subquery}
                    {step.original_query_connection && (
                      <span className="subtle"> ({step.original_query_connection})</span>
                    )}
                    <p>
                      <small>
                        {step.evidence_count ?? 0} new items retrieved
                        {step.latency_ms != null && ` · ${step.latency_ms.toFixed(0)} ms`}
                      </small>
                    </p>
                  </div>
                </article>
              ))}
              <p>
                <small>
                  Total unique evidence items: {ar.multi_hop_trace.all_retrieved_ids?.length ?? 0}
                </small>
              </p>
            </details>
          )}

          {ar.retrieval_latency_ms != null && (
            <p>
              <small>Retrieval latency: {ar.retrieval_latency_ms.toFixed(1)} ms</small>
              {result.total_adaptive_latency_ms != null && (
                <span>
                  {" · "}Total (including classification/rewrite):{" "}
                  {result.total_adaptive_latency_ms.toFixed(0)} ms
                </span>
              )}
            </p>
          )}
        </section>
      )}

      {/* Selected context — same display as standard RAG */}
      {!!result.selected_context?.length && (
        <details open>
          <summary>Selected context ({result.selected_context.length})</summary>
          {result.selected_context.map(candidate => (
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
      )}

      {!!result.excluded_evidence?.length && (
        <details>
          <summary>Excluded evidence ({result.excluded_evidence.length})</summary>
          {result.excluded_evidence.map(candidate => (
            <article className="source-row" key={candidate.requirement_version_id}>
              <strong>{candidate.requirement_code}: {candidate.title}</strong>
              <small>
                Hybrid rank {candidate.fused_rank ?? "—"} ·
                RRF {candidate.rrf_score?.toFixed(6) ?? "—"}
              </small>
            </article>
          ))}
        </details>
      )}

      {!!result.chunks?.length && (
        <details>
          <summary>Retrieved source chunks ({result.chunks.length})</summary>
          {result.chunks.map(chunk => (
            <article className="source-row" key={chunk.chunk_id}>
              <strong>{chunk.document_title} · {chunk.filename}</strong>
              <small>
                {chunk.locator} · characters [{chunk.char_start}, {chunk.char_end})
              </small>
              <blockquote>{chunk.text}</blockquote>
            </article>
          ))}
          {!result.chunks.length && (
            <p>No document chunks were available for the retrieved spans.</p>
          )}
        </details>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main AiInspector component
// ---------------------------------------------------------------------------

export function AiInspector({ projectId }: { projectId: string }) {
  const session = useSession();

  const [runs, setRuns] = useState<Run[]>([]);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [detailRun, setDetailRun] = useState<Run | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [projectRole, setProjectRole] = useState<string | null>(null);

  // RAG explorer state — shared between standard and adaptive modes
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [ragBaseline, setRagBaseline] = useState("");
  const [ragQuery, setRagQuery] = useState("");
  const [ragBusy, setRagBusy] = useState(false);
  const [ragError, setRagError] = useState("");
  const [ragMode, setRagMode] = useState<"standard" | "adaptive">("standard");

  // Standard RAG result
  type StandardRagResult = {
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
  const [standardRagResult, setStandardRagResult] = useState<StandardRagResult | null>(null);
  const [adaptiveRagResult, setAdaptiveRagResult] = useState<AdaptiveRagResult | null>(null);

  // Finding detail for claim verification
  const [claimFindingId, setClaimFindingId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    api<Run[]>(`/projects/${projectId}/ai-inspector?page=${page}`)
      .then(rows => { if (active) { setRuns(rows); setLoading(false); } })
      .catch(e => { if (active) { setError(message(e)); setLoading(false); } });
    return () => { active = false; };
  }, [projectId, page]);

  // Load project to determine lead access for feedback controls.
  useEffect(() => {
    let active = true;
    type ProjectBrief = { role: string };
    api<ProjectBrief>(`/projects/${projectId}`)
      .then(p => { if (active) setProjectRole(p.role); })
      .catch(() => { /* non-fatal */ });
    return () => { active = false; };
  }, [projectId]);

  const isLead = session.user.is_admin || projectRole === "lead";

  useEffect(() => {
    let active = true;
    api<Baseline[]>(`/projects/${projectId}/baselines`)
      .then(rows => {
        if (active) {
          setBaselines(rows);
          setRagBaseline(rows[0]?.id ?? "");
        }
      })
      .catch(reason => { if (active) setRagError(message(reason)); });
    return () => { active = false; };
  }, [projectId]);

  async function loadDetail(operationId: string) {
    setDetailLoading(true);
    setDetailError("");
    setDetailRun(null);
    try {
      const detail = await api<Run>(
        `/projects/${projectId}/ai-inspector/${operationId}`
      );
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
    setStandardRagResult(null);
    setAdaptiveRagResult(null);
    try {
      if (ragMode === "adaptive") {
        const result = await api<AdaptiveRagResult>(
          `/projects/${projectId}/ai-inspector/adaptive-rag-search`,
          {
            method: "POST",
            body: JSON.stringify({
              baseline_id: ragBaseline,
              query: ragQuery,
              top_k: 5,
              candidate_limit: 40,
              rrf_k: 60,
              enable_adaptive: true,
            }),
          },
          session.csrf_token,
        );
        setAdaptiveRagResult(result);
      } else {
        const result = await api<StandardRagResult>(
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
        setStandardRagResult(result);
      }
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
            Inspect saved model runs, retrieval configuration, claim-level
            verification, and provider failures. Secrets, raw prompts, and
            source text are redacted.
          </p>
        </div>
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* RAG Explorer — standard and adaptive modes                          */}
      {/* ------------------------------------------------------------------ */}
      <section className="panel" aria-labelledby="rag-explorer-title">
        <h2 id="rag-explorer-title">RAG Explorer</h2>
        <p className="subtle">
          Run an authorized live ranking against an approved published baseline.
          Scores are retrieval measurements, not confidence probabilities.
        </p>

        {ragError && <p role="alert" className="alert">{ragError}</p>}

        <form className="stack" onSubmit={runRag}>
          <label>
            Published baseline
            <select
              value={ragBaseline}
              onChange={event => setRagBaseline(event.target.value)}
              required
            >
              <option value="" disabled>Choose a baseline</option>
              {baselines.map(baseline => (
                <option key={baseline.id} value={baseline.id}>
                  Baseline {baseline.number}
                </option>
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

          {/* Retrieval mode toggle */}
          <fieldset>
            <legend>Retrieval mode</legend>
            <label className="checkbox-field">
              <input
                type="radio"
                name="rag-mode"
                value="standard"
                checked={ragMode === "standard"}
                onChange={() => setRagMode("standard")}
              />
              Standard hybrid (BM25 + embedding + RRF)
            </label>
            <label className="checkbox-field">
              <input
                type="radio"
                name="rag-mode"
                value="adaptive"
                checked={ragMode === "adaptive"}
                onChange={() => setRagMode("adaptive")}
              />
              Adaptive retrieval (classify query, select strategy)
            </label>
          </fieldset>

          {ragMode === "adaptive" && (
            <p className="workflow-notice">
              Adaptive retrieval classifies the query and may apply query rewriting or
              multi-hop strategies. Classification is deterministic for clearly typed
              queries; LLM classification runs only for ambiguous queries. Each
              retrieval hop is an independent search, not iterative reasoning.
            </p>
          )}

          <button className="primary" disabled={ragBusy || !ragBaseline}>
            {ragBusy ? "Retrieving…" : "Retrieve evidence"}
          </button>
        </form>

        {/* Standard RAG result */}
        {standardRagResult && (
          <div className="stack">
            <p>
              <strong>Trace:</strong> <code>{standardRagResult.trace_id}</code>
            </p>
            <p><strong>Normalized query:</strong> {standardRagResult.normalized_query}</p>
            <p>
              <strong>Retrieval latency:</strong>{" "}
              {standardRagResult.retrieval_latency_ms.toFixed(1)} ms
            </p>
            <details>
              <summary>Retrieval configuration</summary>
              <pre>{JSON.stringify(standardRagResult.retrieval_configuration, null, 2)}</pre>
            </details>
            <details open>
              <summary>Selected context ({standardRagResult.selected_context.length})</summary>
              {standardRagResult.selected_context.map(candidate => (
                <article
                  className="source-row"
                  key={candidate.requirement_version_id}
                >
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
                    <p>
                      {candidate.source_document_title} · {candidate.filename} ·{" "}
                      {candidate.locator}
                    </p>
                  )}
                </article>
              ))}
            </details>
            <details>
              <summary>
                Excluded evidence ({standardRagResult.excluded_evidence.length})
              </summary>
              {standardRagResult.excluded_evidence.map(candidate => (
                <article
                  className="source-row"
                  key={candidate.requirement_version_id}
                >
                  <strong>{candidate.requirement_code}: {candidate.title}</strong>
                  <small>
                    Hybrid rank {candidate.fused_rank ?? "—"} ·
                    RRF {candidate.rrf_score?.toFixed(6) ?? "—"}
                  </small>
                </article>
              ))}
            </details>
            <details>
              <summary>Retrieved source chunks ({standardRagResult.chunks.length})</summary>
              {standardRagResult.chunks.map(chunk => (
                <article className="source-row" key={chunk.chunk_id}>
                  <strong>{chunk.document_title} · {chunk.filename}</strong>
                  <small>
                    {chunk.locator} · characters [{chunk.char_start},{" "}
                    {chunk.char_end})
                  </small>
                  <blockquote>{chunk.text}</blockquote>
                </article>
              ))}
              {!standardRagResult.chunks.length && (
                <p>No document chunks were available for the retrieved spans.</p>
              )}
            </details>
          </div>
        )}

        {/* Adaptive RAG result */}
        {adaptiveRagResult && (
          <AdaptiveRagResult result={adaptiveRagResult} />
        )}
      </section>

      {/* ------------------------------------------------------------------ */}
      {/* Operation history                                                    */}
      {/* ------------------------------------------------------------------ */}
      {error && <div className="alert" role="alert">{error}</div>}
      {loading && <p role="status">Loading AI operation history…</p>}
      <section className="panel">
        <h2>Project AI operations</h2>
        <p className="subtle">
          Use this view to investigate processing and failures. Business
          decisions and approval controls remain in their source workflows.
        </p>
        {!loading && !runs.length && (
          <p>No AI operations recorded for this project yet.</p>
        )}
        {runs.map(run => {
          const p = run.provenance;
          return (
            <article className="source-row" key={run.id}>
              <div>
                <span className="badge">
                  {KIND_LABELS[run.kind] ?? run.kind} ·{" "}
                  {processingLabel(run.status)}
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
                <p>
                  <strong>Recorded:</strong>{" "}
                  {new Date(run.created_at).toLocaleString()}
                </p>
                {p.provider === "demo_fixture" && (
                  <p role="status" className="workflow-notice">
                    Simulated AI inference using synthetic fixtures only. This is
                    not a live model response.
                  </p>
                )}
                {run.error && (
                  <p role="alert" className="alert">{run.error}</p>
                )}
                {p.warning && <p className="workflow-notice">{p.warning}</p>}
                {p.failure && (
                  <p className="alert" role="alert">
                    Failure: {String(p.failure.category ?? "")} —{" "}
                    {String(
                      p.failure.message ?? JSON.stringify(p.failure)
                    )}
                  </p>
                )}
                <details>
                  <summary>Sanitized execution provenance</summary>
                  {p.provider && (
                    <p>
                      <strong>Provider:</strong> {p.provider} / {p.model}
                    </p>
                  )}
                  {p.prompt_version && (
                    <p><strong>Prompt:</strong> {p.prompt_version}</p>
                  )}
                  <p><strong>Attempts:</strong> {run.attempts}</p>
                  {p.processing_time_ms != null && (
                    <p>
                      <strong>Latency:</strong>{" "}
                      {p.processing_time_ms.toFixed(0)} ms
                    </p>
                  )}
                  {p.retrieval_parameters && (
                    <p>
                      <strong>Embedding:</strong>{" "}
                      {p.retrieval_parameters.embedding_model}
                      {" · "}Top {p.retrieval_parameters.top_k}
                      {" · "}RRF k={p.retrieval_parameters.rrf_k}
                    </p>
                  )}
                  {p.prompt_sha256 && (
                    <p><small>Prompt SHA-256: {p.prompt_sha256}</small></p>
                  )}
                  <ProviderAttempts attempts={p.provider_attempts} />
                  <StageTiming timings={p.stage_timings_ms} />
                  <Segments segments={p.request_segments} />
                  <RetrievalRankings rankings={p.retrieval_rankings} />
                  {p.human_review_state != null && (
                    <details>
                      <summary>Human review state</summary>
                      <pre>
                        {JSON.stringify(p.human_review_state, null, 2)}
                      </pre>
                    </details>
                  )}
                </details>
              </div>
            </article>
          );
        })}
        <nav aria-label="AI operation pages">
          <button
            disabled={page === 1 || loading}
            onClick={() => setPage(n => n - 1)}
          >
            Previous
          </button>
          {" "}Page {page}{" "}
          <button
            disabled={runs.length < 50 || loading}
            onClick={() => setPage(n => n + 1)}
          >
            Next
          </button>
        </nav>
      </section>

      {/* ------------------------------------------------------------------ */}
      {/* Operation detail with claim verification                             */}
      {/* ------------------------------------------------------------------ */}
      {detailError && (
        <div className="alert" role="alert">{detailError}</div>
      )}
      {detailLoading && (
        <p role="status">Loading detailed provenance…</p>
      )}
      {detailRun && !detailLoading && (
        <section className="panel" aria-label="Operation detail">
          <div className="section-heading">
            <h2>
              Operation detail ·{" "}
              {KIND_LABELS[detailRun.kind] ?? detailRun.kind}
            </h2>
            <button
              type="button"
              className="text-button"
              onClick={() => { setDetailRun(null); setClaimFindingId(null); }}
            >
              Close detail
            </button>
          </div>
          <p>
            <strong>ID:</strong> {detailRun.id} ·{" "}
            <strong>Status:</strong>{" "}
            {processingLabel(detailRun.status)} ·{" "}
            <strong>Attempts:</strong> {detailRun.attempts}
          </p>
          {detailRun.error && (
            <p role="alert" className="alert">{detailRun.error}</p>
          )}
          {(() => {
            const dp = detailRun.provenance;
            return (
              <div className="stack">
                <TraceSummary provenance={dp} />
                {dp.provider && (
                  <p>
                    <strong>Provider:</strong> {dp.provider} / {dp.model}
                  </p>
                )}
                {dp.provider === "demo_fixture" && (
                  <p role="status" className="workflow-notice">
                    Simulated AI inference using synthetic fixtures only.
                    This is not a live model response.
                  </p>
                )}
                {dp.prompt_version && (
                  <p>
                    <strong>Prompt version:</strong> {dp.prompt_version}
                  </p>
                )}
                {dp.prompt_sha256 && (
                  <p><small>Prompt SHA-256: {dp.prompt_sha256}</small></p>
                )}
                {dp.processing_time_ms != null && (
                  <p>
                    <strong>Latency:</strong>{" "}
                    {dp.processing_time_ms.toFixed(0)} ms
                  </p>
                )}
                {dp.warning && (
                  <p className="workflow-notice">{dp.warning}</p>
                )}
                {dp.failure && (
                  <p className="alert" role="alert">
                    Failure: {String(dp.failure.category ?? "")} —{" "}
                    {String(dp.failure.message ?? "")}
                  </p>
                )}
                <ProviderAttempts attempts={dp.provider_attempts} />
                <StageTiming timings={dp.stage_timings_ms} />
                <Segments segments={dp.request_segments} />

                {/* Human review state from analysis findings */}
                {dp.human_review_state != null && (
                  <details open>
                    <summary>
                      Human review state (full findings context)
                    </summary>
                    {/* Show each finding with a link to its claim verification */}
                    {Array.isArray(dp.human_review_state) &&
                    detailRun.kind === "analysis" ? (
                      <div>
                        {(
                          dp.human_review_state as Array<{
                            finding_id?: string;
                            classification?: string;
                            review_status?: string;
                            claim_verification_status?: string;
                            claim_policy_warning?: string;
                          }>
                        ).map((f, i) => (
                          <article key={f.finding_id ?? i} className="source-row">
                            <div>
                              <span className="badge">
                                {f.classification} · {f.review_status}
                              </span>
                              {f.claim_verification_status && (
                                <span className="subtle">
                                  {" "}· Claim verification:{" "}
                                  {f.claim_verification_status.replaceAll(
                                    "_",
                                    " "
                                  )}
                                </span>
                              )}
                              {f.claim_policy_warning && (
                                <p className="workflow-notice">
                                  {f.claim_policy_warning}
                                </p>
                              )}
                              {f.finding_id && (
                                <button
                                  type="button"
                                  className="text-button"
                                  onClick={() =>
                                    setClaimFindingId(
                                      claimFindingId === f.finding_id
                                        ? null
                                        : (f.finding_id ?? null)
                                    )
                                  }
                                >
                                  {claimFindingId === f.finding_id
                                    ? "Hide claim verification"
                                    : "View claim verification"}
                                </button>
                              )}
                              {claimFindingId === f.finding_id &&
                                f.finding_id && (
                                  <ClaimVerificationPanel
                                    projectId={projectId}
                                    findingId={f.finding_id}
                                    isLead={isLead}
                                  />
                                )}
                            </div>
                          </article>
                        ))}
                      </div>
                    ) : (
                      <pre>
                        {JSON.stringify(dp.human_review_state, null, 2)}
                      </pre>
                    )}
                  </details>
                )}

                {/* Claim verification summary at operation level */}
                {!!dp.claim_verifications?.length && (
                  <details>
                    <summary>
                      Claim verification summary (
                      {dp.claim_verifications.length} finding
                      {dp.claim_verifications.length !== 1 ? "s" : ""})
                    </summary>
                    {dp.claim_verifications.map((cv, i) => (
                      <article
                        key={cv.finding_id ?? i}
                        className="source-row"
                      >
                        <small>
                          {cv.status.replaceAll("_", " ")} ·{" "}
                          {cv.claim_count ?? 0} claims ·{" "}
                          {cv.supported_count ?? 0} supported ·{" "}
                          {cv.contradicted_count ?? 0} contradicted
                          {cv.has_contradiction && (
                            <strong> · ⚠ Contradiction detected</strong>
                          )}
                        </small>
                      </article>
                    ))}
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
