"use client";
import { DecisionSection } from "@/components/shared/information-design";
import { ChangeImpact } from "./change-impact";
import { findingLabels, findingExplanations } from "@/lib/utils/workflow-language";
import Link from "next/link";
import { QuotedPassage } from "@/components/shared/quoted-passage";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";
import { GroundedAnalysis } from "./grounded-analysis";
import { ExperimentComparison } from "@/features/evaluation/experiment-comparison";
import { ManualChange } from "./manual-change";

type Run = components["schemas"]["AnalysisOut"];
type Baseline = components["schemas"]["BaselineOut"];
type Finding = components["schemas"]["FindingOut"];
type Citation = components["schemas"]["BaselineCitation"];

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
  const [projectPendingFindings, setProjectPendingFindings] = useState<number | null>(null);
  const [pendingCountError, setPendingCountError] = useState(false);
  const [citationsByBaseline, setCitationsByBaseline] = useState<Record<string, Citation[]>>({});
  const [citationErrors, setCitationErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [proposalOpen, setProposalOpen] = useState(true);
  const command = useRef<{ payload: string; key: string } | null>(null);
  const canWrite = project?.status === "active" && (session.user.is_admin || project.role === "lead" || project.role === "member");
  const canReview = canWrite && (session.user.is_admin || project?.role === "lead");
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      api<Project>(base, { signal: controller.signal }),
      api<Baseline[]>(`${base}/baselines?page=${baselinePage}`, { signal: controller.signal }),
      api<Run[]>(`${base}/analysis?page=${page}`, { signal: controller.signal }),
    ]).then(async ([p, b, r]) => {
      setProject(p);
      setBaselines(b);
      setRuns(r);
      setPendingCountError(false);
      if (b[0]) {
        try {
          const overview = await api<components["schemas"]["OverviewOut"]>(`${base}/overview?baseline_id=${b[0].id}`, { signal: controller.signal });
          if (!controller.signal.aborted) setProjectPendingFindings(overview.pending_findings);
        } catch {
          if (!controller.signal.aborted) {
            setProjectPendingFindings(null);
            setPendingCountError(true);
          }
        }
      } else if (!controller.signal.aborted) {
        setProjectPendingFindings(0);
      }
    })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [base, page, baselinePage, refresh]);
  useEffect(() => {
    const baselineIds = [...new Set(runs.map(run => run.baseline_id))];
    if (!baselineIds.length) return;
    const controller = new AbortController();
    void Promise.all(baselineIds.map(async baselineId => {
      try {
        const citations = await api<Citation[]>(`${base}/baselines/${baselineId}/citations`, { signal: controller.signal });
        return { baselineId, ok: true as const, citations };
      } catch (error) {
        return { baselineId, ok: false as const, error: message(error) };
      }
    })).then(results => {
      if (controller.signal.aborted) return;
      const citations: Record<string, Citation[]> = {};
      const errors: Record<string, string> = {};
      for (const result of results) {
        if (result.ok) citations[result.baselineId] = result.citations;
        else errors[result.baselineId] = result.error;
      }
      setCitationsByBaseline(citations);
      setCitationErrors(errors);
    });
    return () => controller.abort();
  }, [base, runs]);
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
  const pendingItems = runs.flatMap(run =>
    run.findings.filter(finding => finding.review_status === "pending").map(finding => ({ run, finding })),
  );
  const historyItems = runs.flatMap(run =>
    run.findings.filter(finding => finding.review_status !== "pending").map(finding => ({ run, finding })),
  );
  const historyRunsWithoutFindings = runs.filter(run => run.findings.length === 0);
  const historyCount = historyItems.length + historyRunsWithoutFindings.length;
  const reviewDistribution = {
    pending: runs.reduce((total, run) => total + run.findings.filter(finding => finding.review_status === "pending").length, 0),
    confirmed: runs.reduce((total, run) => total + run.findings.filter(finding => finding.review_status === "confirmed").length, 0),
    dismissed: runs.reduce((total, run) => total + run.findings.filter(finding => finding.review_status === "dismissed").length, 0),
    clarification: runs.reduce((total, run) => total + run.findings.filter(finding => finding.review_status === "clarification_requested").length, 0),
  };
  const reviewDistributionTotal = reviewDistribution.pending + reviewDistribution.confirmed + reviewDistribution.dismissed + reviewDistribution.clarification;
  const latestBaseline = baselines[0];
  const displayedPendingFindings = projectPendingFindings;
  const nextAction = !baselines.length
    ? { title: "Publish an agreed baseline first", text: "Change requests must be compared with an approved scope.", href: `${base}/requirements#baselines`, label: "View agreed scope" }
    : displayedPendingFindings !== null && displayedPendingFindings > 0
      ? { title: `Review ${displayedPendingFindings} pending ${displayedPendingFindings === 1 ? "proposal" : "proposals"}`, text: "Check the request, approved evidence, and proposed assessment before deciding.", href: "#findings", label: "Review proposals" }
      : { title: "Record or analyze a change request", text: "Compare a new request with the currently published baseline.", href: "#create-change-review", label: "Create change review" };
  function renderFinding(run: Run, finding: Finding) {
    const citation = finding.requirement_version_id
      ? citationsByBaseline[run.baseline_id]?.find(row => row.requirement_version_id === finding.requirement_version_id)
      : undefined;
    return <article className="decision-card" key={finding.id}>
      <div className="finding-heading"><span className="eyebrow">{finding.review_status === "pending" ? "DECISION NEEDED" : "DECISION HISTORY"}</span><span className={`badge ${finding.review_status === "confirmed" ? "green" : ""}`}>Decision: {finding.review_status.replaceAll("_", " ")}</span></div>
      <p className="subtle">{run.provider === "fixture" ? "Demonstration proposal" : run.provider === "manual" ? "Team proposal" : "Suggested change"} · {new Date(run.created_at).toLocaleString()}</p>
      {run.input_text && <DecisionSection title="What was requested"><QuotedPassage text={run.input_text} /></DecisionSection>}
      <h3>{findingLabels[finding.classification] ?? finding.classification}</h3>
      <p className="finding-explanation">{findingExplanations[finding.classification]}</p>
      <DecisionSection title="Why it was flagged"><p>{finding.summary}</p></DecisionSection>
      <DecisionSection title="Agreed requirement affected">
        {!finding.requirement_version_id
          ? <p>No specific agreed requirement is linked to this proposal. Compare it with the published baseline before deciding.</p>
          : citation
            ? <><p><strong>{citation.requirement_code} · {citation.title}</strong></p><p>{citation.content}</p>
              <p><Link href={`${base}/requirements#baselines`}>View agreed scope</Link></p>
              {citation.source_quote
                ? <><h4>Original source excerpt</h4><QuotedPassage text={citation.source_quote} /><p className="subtle">A direct source link is unavailable because this finding does not include verified source-location details.</p></>
                : <p className="subtle">No original source excerpt was recorded for this requirement.</p>}
            </>
            : citationErrors[run.baseline_id]
              ? <p role="status">Requirement details could not be loaded: {citationErrors[run.baseline_id]} <button className="text-button" onClick={() => setRefresh(value => value + 1)}>Retry requirement details</button> <Link href={`${base}/requirements#baselines`}>Open agreed scope</Link></p>
              : <p role="status">Loading the approved requirement and its source details…</p>}
      </DecisionSection>
      {finding.evidence_quote && <DecisionSection title="Evidence cited by the proposal"><QuotedPassage text={finding.evidence_quote} /></DecisionSection>}
      {finding.input_quote && <DecisionSection title={`Request evidence${finding.request_index !== null && finding.request_index !== undefined ? ` · request ${finding.request_index + 1}` : ""}`}>
        {finding.input_span_start !== null && finding.input_span_start !== undefined && finding.input_span_end !== null && finding.input_span_end !== undefined
          && <details><summary>Source location details</summary><p>Source characters {finding.input_span_start}–{finding.input_span_end} (zero-based Unicode code-point offsets; end is exclusive).</p></details>}
        <QuotedPassage text={finding.input_quote} />
      </DecisionSection>}
      <p>Review: {finding.review_status.replaceAll("_", " ")}</p>
      {finding.review_status === "pending" && (canReview
        ? <div className="decision-actions"><p>Record your assessment. This does not approve additional scope.</p><button disabled={busy} onClick={() => void decide(finding, "confirmed")}>Confirm proposal</button>{" "}<button disabled={busy} onClick={() => void decide(finding, "dismissed")}>Dismiss proposal</button>{" "}<button disabled={busy} onClick={() => void decide(finding, "clarification_requested")}>Request clarification</button></div>
        : <p className="workflow-notice">A project lead or Super Admin must record this decision. {canWrite ? "You can contribute proposals, but only a lead can confirm, dismiss, or request clarification." : "Your role is view-only; you can review the evidence and decision history."}</p>)}
      <ChangeImpact projectId={projectId} findingId={finding.id} canReview={canReview} />
      {run.provider !== "fixture" && run.provider !== "manual" && <details><summary>Technical analysis details</summary>
        <p><Link href={`${base}/ai-inspector`}>View technical analysis details in Inspector →</Link></p>
        <p>Analysis source: {run.provider}. Baseline reference: {run.baseline_id}.</p>
      </details>}
    </article>;
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">CHANGE REVIEW</div><h1>Change reviews</h1><p>Compare a client request with agreed scope and record a human decision.</p></div></div>
    <section className="change-review-status" aria-label="Change review status">
      <div><span>Published baseline</span><strong>{latestBaseline ? `B${latestBaseline.number}` : "Not published"}</strong></div>
      <div><span>Pending decisions</span><strong>{pendingCountError ? "Unavailable" : projectPendingFindings === null ? "Loading" : projectPendingFindings}</strong></div>
      <div><span>Saved proposals</span><strong>{runs.reduce((total, run) => total + run.findings.length, 0)}</strong></div>
    </section>
    {reviewDistributionTotal > 0 && <section className="review-distribution" aria-label="Review decision distribution">
      <div className="section-heading"><div><h2>Decision distribution</h2><p className="subtle">Findings in the runs loaded on this page.</p></div></div>
      <div className="review-distribution-bar" aria-label={`${reviewDistribution.pending} pending, ${reviewDistribution.confirmed} confirmed, ${reviewDistribution.dismissed} dismissed, ${reviewDistribution.clarification} awaiting clarification`}>
        {(["pending", "confirmed", "dismissed", "clarification"] as const).map(key => {
          const value = reviewDistribution[key];
          const percent = reviewDistributionTotal > 0 ? (value / reviewDistributionTotal) * 100 : 0;
          return value > 0 ? <span key={key} className={`review-distribution-${key}`} style={{ width: `${percent}%` }} title={`${key}: ${value}`} /> : null;
        })}
      </div>
      <div className="review-distribution-legend">
        <span><i className="review-dot-pending" />Pending <strong>{reviewDistribution.pending}</strong></span>
        <span><i className="review-dot-confirmed" />Confirmed <strong>{reviewDistribution.confirmed}</strong></span>
        <span><i className="review-dot-dismissed" />Dismissed <strong>{reviewDistribution.dismissed}</strong></span>
        <span><i className="review-dot-clarification" />Clarification <strong>{reviewDistribution.clarification}</strong></span>
      </div>
    </section>}
    <section className="change-review-next-action" aria-label="Recommended next action">
      <div><span className="eyebrow">NEXT ACTION</span><h2>{nextAction.title}</h2><p>{nextAction.text}</p></div>
      {nextAction.href.startsWith("/") ? <Link className="workflow-action" href={nextAction.href}>{nextAction.label} →</Link>
        : nextAction.href === "#create-change-review"
          ? <button className="workflow-action" onClick={() => {
            setProposalOpen(true);
            requestAnimationFrame(() => document.getElementById("create-change-review")?.scrollIntoView());
          }}>{nextAction.label} →</button>
          : <a className="workflow-action" href={nextAction.href}>{nextAction.label} →</a>}
    </section>
    {project && !baselines.length && <p className="workflow-notice">No baseline on this page. <Link href={`${base}/requirements#baselines`}>Publish approved requirements</Link> before comparing requests, or use baseline pagination to return to an earlier page.</p>}
    {project && !canWrite && <p className="workflow-notice">You can view this project. Changes require an active project and a member or lead role. Ask your lead to record a proposal or decision.</p>}
    <section id="findings" className="change-review-findings">
      <div className="section-heading"><div><h2>Decisions needing review</h2><p className="subtle">A proposal does not change the agreed scope. Only an authorized project lead records the decision.</p></div><span className="count">{pendingCountError ? "Unavailable" : projectPendingFindings === null ? "…" : projectPendingFindings}</span></div>
      {pendingItems.length
        ? pendingItems.map(({ run, finding }) => renderFinding(run, finding))
        : projectPendingFindings !== null && projectPendingFindings > 0
          ? <p role="status">Pending decisions exist outside the runs loaded on this page. Use the analysis pages to open them.</p>
        : <p role="status">No pending decisions. New change proposals will appear here for review.</p>}
    </section>
    {error && <div role="alert" className="alert">{error} <button onClick={() => { setError(""); setRefresh(n => n + 1); }}>Refresh</button></div>}
    {notice && <p role="status" className="success">{notice}</p>}
    {!project && !error && <p role="status">Loading findings…</p>}
    <section className="change-review-history">
      <div className="section-heading"><div><h2>Decision and analysis history</h2><p className="subtle">Previously recorded decisions and completed review records.</p></div><span className="count">{historyCount}</span></div>
      {historyItems.map(({ run, finding }) => renderFinding(run, finding))}
      {historyRunsWithoutFindings.map(run => <section className="panel change-review-run" key={run.id}>
        <h3>{run.outcome === "no_actionable_requests" ? "No actionable changes found" : "Analysis record"}</h3>
        <p>{run.warning}</p><p>Recorded {new Date(run.created_at).toLocaleString()} · compared with the published baseline.</p>
        {run.input_text && <DecisionSection title="Submitted change request"><QuotedPassage text={run.input_text} /></DecisionSection>}
        {run.outcome === "no_actionable_requests" && <p role="status">Analysis completed successfully. No actionable software changes were identified.</p>}
        {run.outcome === "partial" && <p role="status">Analysis completed with partial results. Check the analysis job for request-level failures before retrying.</p>}
      </section>)}
      {!historyCount && <p>No past decisions or analysis records yet.</p>}
    </section>
    <nav aria-label="Analysis pages"><button disabled={page === 1} onClick={() => setPage(p => p - 1)}>Previous runs</button> Page {page} <button disabled={runs.length < 25} onClick={() => setPage(p => p + 1)}>Next runs</button></nav>
    {baselines.length > 0 && <nav className="baseline-pagination" aria-label="Available baseline pages"><button disabled={baselinePage === 1} onClick={() => setBaselinePage(p => p - 1)}>Previous baselines</button><span>Baseline page {baselinePage}</span><button disabled={baselines.length < 25} onClick={() => setBaselinePage(p => p + 1)}>Next baselines</button></nav>}
    <details className="change-review-create" id="create-change-review" open={proposalOpen} onToggle={event => setProposalOpen(event.currentTarget.open)}>
      <summary>Create or record a change proposal</summary>
      <div>
        <ManualChange projectId={projectId} baselines={baselines} canWrite={canWrite} onSaved={() => {setPage(1); setRefresh(n => n + 1);}} />
        <GroundedAnalysis projectId={projectId} baselines={baselines} canWrite={canWrite} canCancel={canReview} externalAiConsent={project?.external_ai_consent === true} onComplete={() => {setPage(1); setRefresh(n => n + 1);}} />
      </div>
    </details>
    <details className="change-review-advanced">
      <summary>Specialist tools</summary>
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
    </details>
  </>;
}
