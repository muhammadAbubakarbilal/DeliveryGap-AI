"use client";
import { DecisionSection } from "@/components/information-design";
import { ChangeImpact } from "./change-impact";
import { findingLabels, findingExplanations } from "@/lib/workflow-language";
import Link from "next/link";
import { WorkflowGuide } from "./workflow-guide";
import { QuotedPassage } from "./quoted-passage";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "./shell";
import { GroundedAnalysis } from "./grounded-analysis";
import { ExperimentComparison } from "./experiment-comparison";
import { ManualChange } from "./manual-change";

type Run = components["schemas"]["AnalysisOut"];
type Baseline = components["schemas"]["BaselineOut"];
type Finding = components["schemas"]["FindingOut"];

export function AnalysisWorkspace({ projectId }: { projectId: string }) {
  const session = useSession();
  const base = `/projects/${projectId}`;
  const [evaluationOpen, setEvaluationOpen] = useState(false);
  const [fixtureOpen, setFixtureOpen] = useState(false);
  const [project, setProject] = useState<Project | null>(null);
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [page, setPage] = useState(1);
  const [baselinePage, setBaselinePage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const command = useRef<{ payload: string; key: string } | null>(null);
  const canWrite = project?.status === "active" && (session.user.is_admin || project.role === "lead" || project.role === "member");
  const canReview = canWrite && (session.user.is_admin || project?.role === "lead");
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      api<Project>(base, { signal: controller.signal }),
      api<Baseline[]>(`${base}/baselines?page=${baselinePage}`, { signal: controller.signal }),
      api<Run[]>(`${base}/analysis?page=${page}`, { signal: controller.signal }),
    ]).then(([p, b, r]) => { setProject(p); setBaselines(b); setRuns(r); })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [base, page, baselinePage, refresh]);
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const payload = JSON.stringify({ baseline_id: data.get("baseline"), input_text: "Add EUR and GBP checkout.", provider: "fixture" });
    if (command.current?.payload !== payload) command.current = { payload, key: crypto.randomUUID() };
    setBusy(true); setError(""); setNotice("");
    try {
      await api(base + "/analysis", { method: "POST", body: payload, headers: { "Idempotency-Key": command.current.key } }, session.csrf_token);
      command.current = null; setRefresh(n => n + 1); setNotice("Synthetic fixture replay saved.");
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  async function decide(finding: Finding, decision: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      await api(`${base}/findings/${finding.id}/decision`, { method: "POST", body: JSON.stringify({ decision, expected_status: finding.review_status, expected_revision: finding.revision }) }, session.csrf_token);
      setRefresh(n => n + 1); setNotice("Reviewer decision recorded.");
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">CHANGE REVIEW</div><h1>How did the request change the agreement?</h1><p>Add a new client request and compare it with the agreed scope. The suggested impact is a proposal; your team decides what it means.</p></div></div>
    <WorkflowGuide title="Is this already agreed, or a change to scope?" prerequisite="Before you begin: publish a baseline. Members propose; leads make the final review decision." href={`${base}/requirements#baselines`} action="View agreed scope">Choose the baseline that applies to the request. Use a manual comparison or optional AI assistance. Saved proposals appear in Findings below, where a lead reviews the evidence.</WorkflowGuide>
    <details className="panel"><summary>Advanced: end-to-end AI engineering walkthrough</summary><section aria-labelledby="ai-walkthrough-title">
      <div><h2 id="ai-walkthrough-title">End-to-end AI engineering walkthrough</h2>
        <ol>
          <li><Link href={`${base}/documents`}>Ingest and parse a synthetic scope source</Link>; verify the persisted source passages.</li>
          <li><Link href={`${base}/requirements`}>Extract cited requirement drafts</Link>, inspect exact source quotes, then have a lead approve and publish the baseline.</li>
          <li>Submit a new synthetic client request below. The worker decomposes it into atomic spans, ranks approved evidence with BM25 and vector similarity, and fuses the rankings.</li>
          <li>Open the completed job’s AI run inspector for rankings, citations, prompt/config hashes, model metadata, and measured stage time.</li>
          <li><Link href="#findings">Review the evidence-grounded proposal</Link> and record a human decision; AI never approves scope or makes that decision.</li>
        </ol>
      </div>
      <p>Use only synthetic data for this walkthrough. Provider-backed extraction and analysis require project consent; the experiment form separately confirms synthetic-fixture transmission.</p>
    </section></details>
    {project && !baselines.length && <p className="workflow-notice">No baseline on this page. <Link href={`${base}/requirements#baselines`}>Publish approved requirements</Link> before comparing requests, or use baseline pagination to return to an earlier page.</p>}
    {project && !canWrite && <p className="workflow-notice">You can view this project. Changes require an active project and a member or lead role. Ask your lead to record a proposal or decision.</p>}
    <nav aria-label="Available baseline pages"><button disabled={baselinePage === 1} onClick={() => setBaselinePage(p => p - 1)}>Previous baselines</button> Baseline page {baselinePage} <button disabled={baselines.length < 25} onClick={() => setBaselinePage(p => p + 1)}>Next baselines</button></nav>
    <ManualChange projectId={projectId} baselines={baselines} canWrite={canWrite} onSaved={() => {setPage(1); setRefresh(n => n + 1);}} />
    <GroundedAnalysis projectId={projectId} baselines={baselines} canWrite={canWrite} canCancel={canReview} externalAiConsent={project?.external_ai_consent === true} onComplete={() => {setPage(1); setRefresh(n => n + 1);}} />
    <section className="panel"><button type="button" disabled={!project} aria-expanded={evaluationOpen} onClick={() => setEvaluationOpen(value => !value)}>Advanced: AI Evaluation Lab</button>{evaluationOpen && <ExperimentComparison
      projectId={projectId}
      canRun={canReview === true}
      externalAiConsent={project?.external_ai_consent === true}
    />}</section>
    <section className="panel"><button type="button" disabled={!project} aria-expanded={fixtureOpen} onClick={() => setFixtureOpen(value => !value)}>Advanced: synthetic demonstration</button>{fixtureOpen && <><h2>Synthetic demonstration only</h2><p>This fixture replays one known currency conflict; it does not classify arbitrary requests or measure AI quality.</p>
      <p>Use a baseline containing only “Checkout accepts USD payments only.” with that exact source quote. The synthetic request is “Add EUR and GBP checkout.”</p>
      {canWrite && <form className="stack" onSubmit={create}><label>Baseline<select name="baseline" required><option value="">Choose a baseline</option>{baselines.map(b => <option key={b.id} value={b.id}>B{b.number}</option>)}</select></label>
        <button className="primary" disabled={busy}>Replay synthetic fixture</button>
      </form>}
    </>}</section>
    <section id="findings" className="workflow-guide"><div><h2>Findings to review</h2><p>Read each request, its scope evidence, and the proposed classification. Confirm means you agree with the assessment; dismiss means you disagree; request clarification keeps the question open. None of these actions approves extra scope.</p><small>Pending = awaiting a lead. Confirmed = assessment accepted. Dismissed = assessment not accepted. Clarification requested = more information needed.</small></div><div className="workflow-actions"><Link className="workflow-action" href={`${base}/evidence#traceability`}>Next: check delivery evidence</Link><Link className="workflow-action" href={`${base}/risks`}>Review risks</Link><Link className="workflow-action" href={`${base}/delivery-intelligence`}>Delivery Intelligence</Link></div></section>
    {error && <div role="alert" className="alert">{error} <button onClick={() => { setError(""); setRefresh(n => n + 1); }}>Refresh</button></div>}
    {notice && <p role="status" className="success">{notice}</p>}
    {!project && !error && <p role="status">Loading findings…</p>}
    {project && !runs.length && <p>No saved analysis runs on this page. Compare a request above to create proposals for review. If there are no new requests, continue to delivery evidence.</p>}
    {runs.map(run => <section className="panel" key={run.id}><h2>{run.provider === "fixture" ? "Synthetic demonstration" : run.provider === "manual" ? "Manual comparison" : "AI-assisted comparison"} · {new Date(run.created_at).toLocaleString()}</h2><p>{run.warning}</p><p>Compared with {baselines.find(b => b.id === run.baseline_id) ? `B${baselines.find(b => b.id === run.baseline_id)!.number}` : "a saved baseline"}. <Link href={`${base}/requirements#baselines`}>View the agreed baselines</Link></p><details><summary>Analysis reference details</summary><p>Method: {run.provider}. Baseline reference: {run.baseline_id}.</p></details>
      {run.input_text && <><h3>Submitted change request</h3><QuotedPassage text={run.input_text} /></>}
      {run.outcome === "no_actionable_requests" && <p role="status">Analysis completed successfully. No actionable software changes were identified.</p>}
      {run.outcome === "partial" && <p role="status">Analysis completed with partial results. Check the analysis job for request-level failures before retrying.</p>}
      {run.findings.map(f => <article className="decision-card" key={f.id}><span className="eyebrow">PROPOSED ASSESSMENT</span><h3>{findingLabels[f.classification] ?? f.classification}</h3><p className="finding-explanation">{findingExplanations[f.classification]}</p><DecisionSection title="Why this assessment"><p>{f.summary}</p></DecisionSection>{f.evidence_quote && <DecisionSection title="Supporting requirement"><QuotedPassage text={f.evidence_quote} /></DecisionSection>}<p>Review: {f.review_status.replaceAll("_", " ")}</p>
        {run.provider !== "fixture" && run.provider !== "manual" && <p><Link href={`${base}/ai-inspector`}>View AI execution trace in Inspector →</Link></p>}
        <ChangeImpact projectId={projectId} findingId={f.id} canReview={canReview} />
        {f.input_quote && <><h4>Change request evidence{f.request_index !== null && f.request_index !== undefined ? ` · request ${f.request_index + 1}` : ""}</h4>
          {f.input_span_start !== null && f.input_span_start !== undefined && f.input_span_end !== null && f.input_span_end !== undefined
            && <details><summary>Source location details</summary><p>Source characters {f.input_span_start}–{f.input_span_end} (zero-based Unicode code-point offsets; end is exclusive).</p></details>}
          <QuotedPassage text={f.input_quote} /></>}
        {canReview && <div className="decision-actions"><p>Record your assessment. This does not approve additional scope.</p><button disabled={busy} onClick={() => void decide(f, "confirmed")}>Confirm proposal</button>{" "}<button disabled={busy} onClick={() => void decide(f, "dismissed")}>Dismiss proposal</button>{" "}<button disabled={busy} onClick={() => void decide(f, "clarification_requested")}>Request clarification</button></div>}
      </article>)}
    </section>)}
    <nav aria-label="Analysis pages"><button disabled={page === 1} onClick={() => setPage(p => p - 1)}>Previous runs</button> Page {page} <button disabled={runs.length < 25} onClick={() => setPage(p => p + 1)}>Next runs</button></nav>
  </>;
}
