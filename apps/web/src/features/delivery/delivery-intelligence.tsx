"use client";

import { DecisionSection } from "@/components/shared/information-design";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, invalidateCache, message, type Project } from "@/lib/api";
import { useSession } from "@/components/layout/shell";
import { EvidenceDiscovery } from "@/features/evidence/evidence-discovery";

type Baseline = { id: string; number: number; items: { requirement_version_id: string; requirement_code: string }[] };
type Finding = { id: string; requirement_version_id: string; assessment: string; explanation: string; supporting_evidence_ids: string[]; contradictory_evidence_ids: string[]; missing_evidence: string; next_action: string; review_status: string; revision: number };
type Run = { id: string; baseline_id: string; provider: string; status: string; metadata: Record<string, unknown>; error: string | null; created_at: string; findings: Finding[] };
type Artifact = { id: string; title: string; kind: string; status: string };

// Investigation agent types
type InvestigationStep = {
  step: number;
  tool: string;
  query?: string;
  result_count?: number;
  result_summary?: string;
  latency_ms?: number;
  error?: string | null;
};
type InvestigationConclusion = {
  summary?: string;
  findings?: string[];
  gaps?: string[];
  contradictions?: string[];
  next_actions?: string[];
  confidence?: string;
};
type InvestigationResult = {
  question: string;
  project_id: string;
  status: string;
  plan?: { investigation_goal?: string; steps?: unknown[] };
  steps?: InvestigationStep[];
  conclusion?: InvestigationConclusion;
  model_calls?: number;
  total_latency_ms?: number;
  tool_call_count?: number;
  abstention_reason?: string | null;
  error?: string | null;
  note?: string;
};

const labels: Record<string, string> = {
  evidence_supports_delivery: "Evidence supports delivery",
  partial_evidence: "Partial evidence",
  contradictory_evidence: "Contradictory evidence",
  no_linked_evidence: "No linked evidence",
  insufficient_information: "Insufficient information",
};

const CONFIDENCE_LABELS: Record<string, string> = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
  insufficient_evidence: "Insufficient evidence to conclude",
};

export function DeliveryIntelligence({ projectId }: { projectId: string }) {
  const session = useSession();
  const base = `/projects/${projectId}`;
  const [project, setProject] = useState<Project | null>(null);
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [baselineId, setBaselineId] = useState("");
  const [runs, setRuns] = useState<Run[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [evidence, setEvidence] = useState({ kind: "manual", external_id: "", title: "", description: "", status: "recorded" });

  // Investigation agent state
  const [investigateQuestion, setInvestigateQuestion] = useState("");
  const [investigateBusy, setInvestigateBusy] = useState(false);
  const [investigateError, setInvestigateError] = useState("");
  const [investigateResult, setInvestigateResult] = useState<InvestigationResult | null>(null);

  const canWrite = project?.status === "active" && (session.user.is_admin || project.role === "lead" || project.role === "member");
  const canReview = canWrite && (session.user.is_admin || project?.role === "lead");
  const canInvestigate = project?.external_ai_consent === true && canReview;

  async function load() {
    try {
      const [p, b, a, r] = await Promise.all([
        api<Project>(base),
        api<Baseline[]>(`${base}/baselines?page=1`),
        api<Artifact[]>(`${base}/artifacts?page=1`),
        api<Run[]>(`${base}/delivery-intelligence`),
      ]);
      setProject(p); setBaselines(b); setArtifacts(a); setRuns(r);
      if (!baselineId && b[0]) setBaselineId(b[0].id);
    } catch (e) { setError(message(e)); }
  }
  // The API load intentionally updates the screen after the external request resolves.
  // eslint-disable-next-line react-hooks/exhaustive-deps, react-hooks/set-state-in-effect
  useEffect(() => { void load(); }, [base]);

  async function addEvidence(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await api(`${base}/artifacts`, { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify(evidence) }, session.csrf_token);
      setEvidence({ kind: "manual", external_id: "", title: "", description: "", status: "recorded" });
      invalidateCache(base);
      setNotice("Evidence saved."); await load();
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }

  async function analyze() {
    if (!baselineId) return; setBusy(true); setError("");
    try {
      await api(`${base}/delivery-intelligence/analyze`, { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ baseline_id: baselineId }) }, session.csrf_token);
      invalidateCache(base);
      setNotice("Delivery analysis completed with reviewable findings."); await load();
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }

  async function decide(finding: Finding, decision: string) {
    try {
      await api(`${base}/delivery-intelligence/findings/${finding.id}/decision`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ expected_revision: finding.revision, decision, notes: "Reviewed in Delivery Intelligence" }),
      }, session.csrf_token);
      invalidateCache(base);
      setNotice("Review decision saved."); await load();
    } catch (e) { setError(message(e)); }
  }

  async function runInvestigation(event: React.FormEvent) {
    event.preventDefault();
    if (!investigateQuestion.trim() || investigateQuestion.trim().length < 10) return;
    setInvestigateBusy(true);
    setInvestigateError("");
    setInvestigateResult(null);
    try {
      const result = await api<InvestigationResult>(
        `${base}/delivery-intelligence/investigate`,
        {
          method: "POST",
          body: JSON.stringify({
            question: investigateQuestion.trim(),
            max_steps: 6,
          }),
        },
        session.csrf_token,
      );
      setInvestigateResult(result);
    } catch (e) {
      setInvestigateError(message(e));
    } finally {
      setInvestigateBusy(false);
    }
  }

  const latest = runs[0];
  const baseline = baselines.find(x => x.id === (latest?.baseline_id ?? baselineId));
  const requirement = (id: string) => baseline?.items.find(x => x.requirement_version_id === id)?.requirement_code ?? "Approved requirement";
  const artifactTitle = (id: string) => artifacts.find(artifact => artifact.id === id)?.title ?? "Delivery evidence record";
  const counts = latest?.findings.reduce(
    (acc, f) => {
      acc.total++;
      if (f.supporting_evidence_ids.length || f.contradictory_evidence_ids.length) acc.linked++;
      if (f.assessment === "contradictory_evidence") acc.contradictory++;
      if (f.review_status === "pending") acc.pending++;
      return acc;
    },
    { total: 0, linked: 0, contradictory: 0, pending: 0 }
  );

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">EVIDENCE REVIEW</div>
          <h1>Evidence assessment</h1>
          <p>Compare saved delivery records with an approved scope and review what needs follow-up. For the overall status, scope timeline, and evidence freshness, see <Link href={`${base}/promise-vs-reality`}>Delivery status</Link>. Missing evidence is not proof of missing implementation.</p>
        </div>
      </div>
      {error && <p className="alert" role="alert">{error}</p>}
      {notice && <p className="success" role="status">{notice}</p>}

      {/* Analyze delivery */}
      <section className="panel">
        <h2>Compare evidence with approved scope</h2>
        <p>Choose a published baseline to assess each requirement. Results are labeled as evidence rules or AI-assisted drafts; findings remain proposals for human review.</p>
        {project && !baselines.length && <div className="workflow-notice">Publish an approved scope baseline before you can review requirement coverage. <Link href={`${base}/requirements#baselines`}>Review requirements →</Link></div>}
        {project && baselines.length > 0 && !canWrite && <p className="workflow-notice">You can review saved results, but only a project member, lead, or admin can run a new analysis.</p>}
        <label>Approved scope baseline
          <select value={baselineId} onChange={e => setBaselineId(e.target.value)}>
            <option value="">Select baseline</option>
            {baselines.map(b => <option key={b.id} value={b.id}>B{b.number} · {b.items.length} requirements</option>)}
          </select>
        </label>
        <button className="primary" onClick={() => void analyze()} disabled={busy || !baselineId || !canWrite}>Analyze Delivery</button>
        {latest && <p role="status">Last run: {latest.provider === "deterministic" ? "Evidence rules (AI unavailable or not used)" : "AI-assisted draft"} · {new Date(latest.created_at).toLocaleString()}</p>}
      </section>

      {/* Coverage overview */}
      {latest && (
        <section className="panel">
          <h2>Coverage overview</h2>
          <div className="metric-grid">
            <div><strong>{counts?.total ?? 0}</strong><span>Approved requirements</span></div>
            <div><strong>{counts?.linked ?? 0}</strong><span>With linked evidence</span></div>
            <div><strong>{counts?.contradictory ?? 0}</strong><span>Contradictions to review</span></div>
            <div><strong>{counts?.pending ?? 0}</strong><span>Awaiting review</span></div>
          </div>
        </section>
      )}

      {/* Add evidence */}
      {canWrite && (
        <details className="panel">
          <summary>Record evidence here (optional)</summary>
          <p>For routine evidence entry and link review, use <Link href={`${base}/evidence`}>Delivery</Link>. This shortcut is available when you need to add a record while assessing.</p>
          <form onSubmit={addEvidence}>
            <div className="form-grid">
              <label>Evidence type
                <select value={evidence.kind} onChange={e => setEvidence({ ...evidence, kind: e.target.value })}>
                  <option value="manual">Manual delivery artifact</option>
                  <option value="task">Task</option>
                  <option value="pull_request">GitHub pull request reference</option>
                  <option value="test">Test result</option>
                  <option value="deployment">Deployment record</option>
                </select>
              </label>
              <label>Task, pull request, or ticket reference
                <input required value={evidence.external_id} onChange={e => setEvidence({ ...evidence, external_id: e.target.value })} placeholder="For example, TASK-42" />
              </label>
              <label>Title
                <input required value={evidence.title} onChange={e => setEvidence({ ...evidence, title: e.target.value })} />
              </label>
              <label>Status or test result
                <input value={evidence.status} onChange={e => setEvidence({ ...evidence, status: e.target.value })} placeholder="For example, passed or complete" />
              </label>
            </div>
            <label>Description
              <textarea value={evidence.description} onChange={e => setEvidence({ ...evidence, description: e.target.value })} />
            </label>
            <button className="primary" disabled={busy}>Save evidence</button>
          </form>
        </details>
      )}

      {/* Requirement coverage */}
      {latest && (
        <section className="panel">
          <h2>Requirement coverage</h2>
          {latest.findings.map(f => (
            <article className="source-row decision-card" key={f.id}>
              <div>
                <h3>{requirement(f.requirement_version_id)} · {labels[f.assessment] ?? f.assessment}</h3>
                <DecisionSection title="What the evidence tells us"><p>{f.explanation}</p></DecisionSection>
                {f.supporting_evidence_ids.length > 0 && (
                  <DecisionSection title="Supporting records">
                    <ul>{f.supporting_evidence_ids.map(id => <li key={id}><Link href={`${base}/evidence`}>{artifactTitle(id)}</Link></li>)}</ul>
                  </DecisionSection>
                )}
                {f.contradictory_evidence_ids.length > 0 && (
                  <DecisionSection title="Contradictory records">
                    <ul>{f.contradictory_evidence_ids.map(id => <li key={id}><Link href={`${base}/evidence`}>{artifactTitle(id)}</Link></li>)}</ul>
                  </DecisionSection>
                )}
                {f.missing_evidence && <DecisionSection title="What remains unknown"><p>{f.missing_evidence}</p></DecisionSection>}
                <DecisionSection title="Suggested next step"><p>{f.next_action}</p></DecisionSection>
                <small>Review status: {f.review_status.replaceAll("_", " ")}</small>
              </div>
              <div className="project-step-links">
                {canReview && f.review_status === "pending" && (
                  <div role="group" aria-label="Review this delivery finding">
                    <button onClick={() => void decide(f, "confirmed")}>Confirm finding</button>
                    <button onClick={() => void decide(f, "rejected")}>Reject finding</button>
                    <button onClick={() => void decide(f, "request_more_evidence")}>Request more evidence</button>
                  </div>
                )}
                <Link href={`${base}/evidence#traceability`} className="text-button">View evidence in Traceability →</Link>
                <Link href={`${base}/risks`} className="text-button">Review related risks →</Link>
              </div>
            </article>
          ))}
        </section>
      )}

      {project && !error && !latest && (
        <div className="empty-state">
          <h2>No delivery analysis yet</h2>
          <p>Record evidence, select a published baseline, and choose Analyze Delivery.</p>
          <Link href={`${base}/evidence`}>Open existing evidence records</Link>
        </div>
      )}

      <EvidenceDiscovery projectId={projectId} baselineId={baselineId} requirements={baselines.find(b => b.id === baselineId)?.items ?? []} canWrite={!!canWrite} />

      {/* ------------------------------------------------------------------ */}
      {/* Investigation Agent panel                                            */}
      {/* ------------------------------------------------------------------ */}
      <section className="panel" aria-labelledby="investigation-heading">
        <h2 id="investigation-heading">Optional AI investigation</h2>
        <p>
          Ask a natural-language question about this project&rsquo;s delivery status.
          The agent searches approved requirements, findings, and delivery evidence using
          read-only tools and returns an advisory conclusion.
        </p>
        <p className="workflow-notice">
          This is an AI-generated advisory. No project records are modified.
          Results require human review before informing decisions.
        </p>

        {!project && !error && <p role="status">Loading project…</p>}

        {error && (
          <p className="workflow-notice">
            Project not found or access is not permitted.
          </p>
        )}

        {project && !project.external_ai_consent && (
          <p className="workflow-notice">
            A project lead must enable external AI processing in project settings before
            the investigation agent can run.
          </p>
        )}

        {project && project.external_ai_consent && !canReview && (
          <p className="workflow-notice">
            Project lead access is required to run an investigation.
          </p>
        )}

        {canInvestigate && (
          <form className="stack" onSubmit={runInvestigation}>
            <label>
              Delivery question
              <textarea
                value={investigateQuestion}
                onChange={e => setInvestigateQuestion(e.target.value)}
                placeholder="For example: Why is the checkout requirement not verified? Which critical requirements have no implementation evidence?"
                rows={3}
                minLength={10}
                maxLength={2000}
                required
              />
              <small>{investigateQuestion.length}/2000 characters · minimum 10</small>
            </label>
            {investigateError && (
              <p role="alert" className="alert">{investigateError}</p>
            )}
            <button
              className="primary"
              type="submit"
              disabled={investigateBusy || investigateQuestion.trim().length < 10}
            >
              {investigateBusy ? "Investigating…" : "Run investigation"}
            </button>
          </form>
        )}

        {investigateBusy && (
          <p role="status">
            Running investigation — querying requirements, findings, and evidence…
          </p>
        )}

        {investigateResult && (
          <div className="stack">
            {/* Status and advisory note */}
            <p>
              <span className={`badge ${investigateResult.status === "completed" ? "green" : ""}`}>
                {investigateResult.status.replaceAll("_", " ")}
              </span>
              {" "}
              {investigateResult.total_latency_ms != null && (
                <small>
                  {investigateResult.total_latency_ms.toFixed(0)} ms ·{" "}
                  {investigateResult.tool_call_count ?? 0} tool call
                  {investigateResult.tool_call_count !== 1 ? "s" : ""} ·{" "}
                  {investigateResult.model_calls ?? 0} model call
                  {investigateResult.model_calls !== 1 ? "s" : ""}
                </small>
              )}
            </p>

            {investigateResult.note && (
              <p className="workflow-notice">{investigateResult.note}</p>
            )}

            {investigateResult.error && (
              <p role="alert" className="alert">{investigateResult.error}</p>
            )}

            {investigateResult.abstention_reason && (
              <p className="workflow-notice">
                <strong>Abstention:</strong> {investigateResult.abstention_reason}
              </p>
            )}

            {/* Conclusion */}
            {investigateResult.conclusion?.summary && (
              <section aria-labelledby="conclusion-heading">
                <h3 id="conclusion-heading">Investigation conclusion</h3>
                {investigateResult.conclusion.confidence && (
                  <p>
                    <span className="badge">
                      {CONFIDENCE_LABELS[investigateResult.conclusion.confidence] ??
                        investigateResult.conclusion.confidence}
                    </span>
                  </p>
                )}
                <p>{investigateResult.conclusion.summary}</p>

                {!!investigateResult.conclusion.findings?.length && (
                  <div>
                    <strong>Findings:</strong>
                    <ul>
                      {investigateResult.conclusion.findings.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {!!investigateResult.conclusion.gaps?.length && (
                  <div>
                    <strong>Evidence gaps:</strong>
                    <ul>
                      {investigateResult.conclusion.gaps.map((g, i) => (
                        <li key={i}>{g}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {!!investigateResult.conclusion.contradictions?.length && (
                  <div>
                    <strong>Contradictions identified:</strong>
                    <ul>
                      {investigateResult.conclusion.contradictions.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {!!investigateResult.conclusion.next_actions?.length && (
                  <div>
                    <strong>Suggested next actions:</strong>
                    <ul>
                      {investigateResult.conclusion.next_actions.map((a, i) => (
                        <li key={i}>{a}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>
            )}

            {/* Investigation plan */}
            {investigateResult.plan?.investigation_goal && (
              <details>
                <summary>Investigation plan</summary>
                <p>{investigateResult.plan.investigation_goal}</p>
              </details>
            )}

            {/* Tool trace */}
            {!!investigateResult.steps?.length && (
              <details>
                <summary>
                  Tool trace ({investigateResult.steps.length} step
                  {investigateResult.steps.length !== 1 ? "s" : ""})
                </summary>
                <p className="subtle">
                  All tool calls are read-only and scoped to this project.
                  No records were modified.
                </p>
                {investigateResult.steps.map((step, i) => (
                  <article key={i} className="source-row">
                    <div>
                      <span className="badge">
                        {step.tool.replaceAll("_", " ")}
                      </span>
                      {step.query && (
                        <p>
                          <strong>Query:</strong> {step.query}
                        </p>
                      )}
                      <p>{step.result_summary}</p>
                      {step.error && (
                        <p className="alert" role="alert">{step.error}</p>
                      )}
                      <small>
                        {step.result_count ?? 0} items retrieved
                        {step.latency_ms != null &&
                          ` · ${step.latency_ms.toFixed(0)} ms`}
                      </small>
                    </div>
                  </article>
                ))}
              </details>
            )}
          </div>
        )}

        {!investigateResult && !investigateBusy && canInvestigate && (
          <p className="subtle">
            Enter a delivery question above to begin the investigation.
          </p>
        )}
      </section>
    </>
  );
}
