"use client";

import { DecisionSection } from "@/components/shared/information-design";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

type Baseline = components["schemas"]["BaselineOut"];
type Risk = components["schemas"]["RiskOut"];

export function ProjectRisks({ projectId }: { projectId: string }) {
  const session = useSession();
  const [error, setError] = useState("");
  const [project, setProject] = useState<Project | null>(null);
  const canWrite = project?.status === "active" && (session.user.is_admin || ["lead", "member"].includes(project.role ?? ""));
  useEffect(() => { const controller = new AbortController(); api<Project>(`/projects/${projectId}`, {signal:controller.signal}).then(setProject).catch(value => {if (!controller.signal.aborted) setError(message(value));}); return () => controller.abort(); }, [projectId]);
  const base = `/projects/${projectId}`;
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [baseline, setBaseline] = useState("");
  const [risks, setRisks] = useState<Risk[]>([]);
  const [busy, setBusy] = useState(false);
  const [explainingId, setExplainingId] = useState("");

  async function load(selected = baseline) {
    const query = selected ? `?baseline_id=${encodeURIComponent(selected)}` : "";
    const rows = await api<Risk[]>(`${base}/risks${query}`);
    setRisks(rows);
  }

  useEffect(() => {
    const controller = new AbortController();
    api<Baseline[]>(`${base}/baselines`, { signal: controller.signal })
      .then(rows => { setBaselines(rows); if (rows[0]) setBaseline(rows[0].id); })
      .catch(errorValue => { if (!controller.signal.aborted) setError(message(errorValue)); });
    return () => controller.abort();
  }, [base]);

  useEffect(() => {
    if (!baseline) return;
    // The selected baseline drives an external API request and its response updates the screen.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load(baseline).catch(errorValue => setError(message(errorValue)));
    // load is stable for this screen and intentionally uses the selected baseline.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [baseline]);

  async function refresh() {
    if (!baseline) return;
    setBusy(true); setError("");
    try {
      const rows = await api<Risk[]>(`${base}/risks/refresh`, {
        method: "POST",
        body: JSON.stringify({ baseline_id: baseline }),
        headers: { "Idempotency-Key": crypto.randomUUID() },
      }, session.csrf_token);
      setRisks(rows);
    } catch (errorValue) { setError(message(errorValue)); } finally { setBusy(false); }
  }

  async function decide(risk: Risk, decision: "acknowledged" | "resolved" | "dismissed" | "reopen") {
    setBusy(true); setError("");
    try {
      const row = await api<Risk>(`${base}/risks/${risk.id}/decision`, {
        method: "POST", body: JSON.stringify({ expected_revision: risk.revision, decision }),
      }, session.csrf_token);
      setRisks(rows => rows.map(current => current.id === row.id ? row : current));
    } catch (errorValue) { setError(message(errorValue)); } finally { setBusy(false); }
  }

  async function explain(risk: Risk) {
    setExplainingId(risk.id);
    setError("");
    const controller = new AbortController();
    try {
      await api(
        `${base}/risks/${risk.id}/explanation`,
        { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() } },
        session.csrf_token,
      );
      for (let attempt = 0; attempt < 30; attempt += 1) {
        await new Promise(resolve => window.setTimeout(resolve, 2000));
        const rows = await api<Risk[]>(`${base}/risks?baseline_id=${encodeURIComponent(baseline)}`, {signal: controller.signal});
        setRisks(rows);
        const latest = rows.find(row => row.id === risk.id);
        if (latest?.ai_explanation_status === "completed") return;
        if (latest?.ai_explanation_status === "failed") {
          throw new Error(latest.ai_generation_warning ?? "AI risk interpretation failed.");
        }
      }
      throw new Error("AI risk interpretation is still processing. Refresh the risks shortly.");
    } catch (errorValue) {
      setError(message(errorValue));
    } finally {
      controller.abort();
      setExplainingId("");
    }
  }

  const open = risks.filter(row => row.status === "open").length;
  const high = risks.filter(row => row.severity === "high" && row.status === "open").length;
  const acknowledged = risks.filter(row => row.status === "acknowledged").length;
  const resolved = risks.filter(row => row.status === "resolved").length;
  const dismissed = risks.filter(row => row.status === "dismissed").length;
  const severityCounts = ["critical", "high", "medium", "low"].map(severity => ({
    severity,
    count: risks.filter(row => row.status === "open" && row.severity === severity).length,
  }));
  const severityOther = risks.filter(row => row.status === "open" && !["critical", "high", "medium", "low"].includes(row.severity)).length;
  const statusTotal = open + acknowledged + resolved + dismissed;

  return <>{!project && !error && <p role="status">Loading project access?</p>}{project && !canWrite && <p className="workflow-notice">Read-only access. Ask your project lead to record changes.</p>}
    <div className="page-heading"><div><div className="eyebrow">PROJECT RISK INTELLIGENCE</div><h1>Risks & attention</h1><p>See where delivery needs attention, review the supporting records, and decide what to do next.</p></div><button className="primary" onClick={refresh} disabled={!canWrite || busy || !baseline}>{busy ? "Refreshing…" : "Refresh risks"}</button></div>
    {error && <div className="alert" role="alert">{error}<button onClick={() => setError("")}>Dismiss</button></div>}
    <section className="panel">
      <div className="section-heading">
        <div><h2>Risk overview</h2><p>Risk signals are prompts for review, not proof that work is missing. Check the supporting records before deciding what to do next.</p></div>
        <label>Approved baseline<select value={baseline} onChange={event => setBaseline(event.target.value)}><option value="">Select baseline</option>{baselines.map(row => <option key={row.id} value={row.id}>Baseline {row.number}</option>)}</select></label>
      </div>
      <div className="progress-metrics">
        <div><strong>{open}</strong><span>Open risks</span></div>
        <div><strong>{high}</strong><span>High severity</span></div>
        <div><strong>{risks.filter(row => row.status === "open" && row.kind === "failed_acceptance_test").length}</strong><span>Open failed tests</span></div>
        <div><strong>{risks.filter(row => row.status === "open" && row.kind === "unverified_requirement").length}</strong><span>Open evidence gaps</span></div>
      </div>
      {statusTotal > 0 && <div className="risk-visual-grid">
        <section aria-labelledby="open-risk-status-heading">
          <h3 id="open-risk-status-heading">Recorded risk status</h3>
          <div className="risk-status-bar" aria-label={`${open} open, ${acknowledged} acknowledged, ${resolved} resolved, ${dismissed} dismissed`}>
            {([
              ["open", open, "risk-status-open"],
              ["acknowledged", acknowledged, "risk-status-acknowledged"],
              ["resolved", resolved, "risk-status-resolved"],
              ["dismissed", dismissed, "risk-status-dismissed"],
            ] as const).map(([label, count, className]) => count > 0
              ? <span key={label} className={className} style={{ width: `${(count / statusTotal) * 100}%` }} title={`${label}: ${count}`} />
              : null)}
          </div>
          <div className="risk-status-legend">
            <span>Open <strong>{open}</strong></span><span>Acknowledged <strong>{acknowledged}</strong></span><span>Resolved <strong>{resolved}</strong></span><span>Dismissed <strong>{dismissed}</strong></span>
          </div>
        </section>
        <section aria-labelledby="risk-severity-heading">
          <h3 id="risk-severity-heading">Open risks by severity</h3>
          <div className="risk-severity-list">
            {[...severityCounts, ...(severityOther > 0 ? [{ severity: "other", count: severityOther }] : [])].map(({ severity, count }) =>
              <div key={severity}><span>{severity === "low" ? "Low" : severity === "other" ? "Other" : severity[0].toUpperCase() + severity.slice(1)}</span><div className="risk-severity-track"><span className={`risk-severity-${severity}`} style={{ width: `${open > 0 ? (count / open) * 100 : 0}%` }} /></div><strong>{count}</strong></div>
            )}
          </div>
        </section>
      </div>}
    </section>
    <section className="panel"><div className="section-heading"><div><h2>Detected risks</h2><p>Each risk links to the records behind it and a suggested next step. AI explanations are optional; they do not change a risk’s severity or status.</p></div></div>{!risks.length && <><p>No risks have been recorded for this baseline yet. Add evidence or run an evidence assessment, then refresh risks.</p><p><Link className="workflow-action" href={`${base}/delivery-intelligence`}>Open evidence assessment →</Link></p></>}{risks.map(risk => <article key={risk.id} className="source-row decision-card"><div><span className={`badge ${risk.severity === "high" ? "danger" : ""}`}>{risk.severity} · {risk.status}</span><h3>{risk.title}</h3><DecisionSection title="Why this matters"><p>{risk.explanation}</p></DecisionSection><DecisionSection title="Suggested next action"><p>{risk.suggested_action}</p></DecisionSection><details><summary>Detection method and source records</summary><p>Provenance: {risk.provenance} · Detected {new Date(risk.detected_at).toLocaleString()}</p><p>Records: {risk.record_ids.join(", ")}</p></details>{risk.ai_explanation && <p><strong>AI interpretation:</strong> {risk.ai_explanation}</p>}{risk.ai_explanation_status !== "not_requested" && <p>AI interpretation status: {risk.ai_explanation_status}</p>}{risk.ai_generation_warning && <p role="status">{risk.ai_generation_warning}</p>}</div><div className="project-step-links"><button disabled={!canWrite || busy || risk.status === "acknowledged"} onClick={() => decide(risk, "acknowledged")}>Acknowledge</button><button disabled={!canWrite || busy || risk.status === "resolved"} onClick={() => decide(risk, "resolved")}>Resolve</button><button disabled={!canWrite || busy || risk.status === "dismissed"} onClick={() => decide(risk, "dismissed")}>Dismiss</button>{risk.status !== "open" && <button disabled={!canWrite || busy} onClick={() => decide(risk, "reopen")}>Reopen</button>}{canWrite && risk.ai_explanation_status !== "queued" && risk.ai_explanation_status !== "running" && <button disabled={busy || explainingId !== ""} onClick={() => void explain(risk)}>{explainingId === risk.id ? "Generating AI interpretation…" : "Generate AI interpretation"}</button>}{canWrite && risk.status === "open" && <Link href={`${base}/recovery`} className="text-button">Create recovery plan →</Link>}{explainingId === risk.id && <p role="status">AI is interpreting this deterministic risk signal; the risk result remains unchanged.</p>}</div></article>)}</section>
  </>;
}
