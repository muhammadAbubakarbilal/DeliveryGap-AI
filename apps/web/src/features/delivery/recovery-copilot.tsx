"use client";

import { EmptyState } from "@/components/shared/information-design";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

type Risk = components["schemas"]["RiskOut"];
type Plan = components["schemas"]["RecoveryPlanOut"];
type Execution = components["schemas"]["RecoveryExecutionOut"];

export function RecoveryCopilot({ projectId }: { projectId: string }) {
  const session = useSession();
  const base = `/projects/${projectId}`;
  const [project, setProject] = useState<Project | null>(null);
  const [risks, setRisks] = useState<Risk[]>([]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [riskId, setRiskId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const canWrite =
    project?.status === "active" && (session.user.is_admin || project.role === "lead");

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
      api<Risk[]>(`${base}/risks`, { signal: controller.signal }),
      api<Plan[]>(`${base}/recovery`, { signal: controller.signal }),
    ])
      .then(([riskRows, planRows]) => {
        setRisks(riskRows.filter((row) => row.status === "open"));
        setPlans(planRows);
        setLoaded(true);
        setRiskId(riskRows.find((row) => row.status === "open")?.id ?? "");
      })
      .catch((value) => {
        if (!controller.signal.aborted) setError(message(value));
      });
    return () => controller.abort();
  }, [base]);

  useEffect(() => {
    if (!plans.some((plan) => ["queued", "running"].includes(plan.generation_status))) return;
    const timer = window.setInterval(() => {
      api<Plan[]>(`${base}/recovery`)
        .then(setPlans)
        .catch((value) => setError(message(value)));
    }, 1500);
    return () => window.clearInterval(timer);
  }, [base, plans]);

  async function createPlan() {
    setBusy(true);
    setError("");
    try {
      const row = await api<Plan>(
        `${base}/recovery`,
        {
          method: "POST",
          body: JSON.stringify({ risk_id: riskId }),
          headers: { "Idempotency-Key": crypto.randomUUID() },
        },
        session.csrf_token,
      );
      setPlans((current) => [row, ...current.filter((plan) => plan.id !== row.id)]);
      setNotice(
        row.generation_status === "queued"
          ? "AI recovery recommendation queued for background processing."
          : "Deterministic recovery draft saved.",
      );
    } catch (value) {
      setError(message(value));
    } finally {
      setBusy(false);
    }
  }

  async function decide(plan: Plan, decision: "approve" | "reject") {
    setBusy(true);
    setError("");
    try {
      const row = await api<Plan>(
        `${base}/recovery/${plan.id}/decision`,
        { method: "POST", body: JSON.stringify({ decision }) },
        session.csrf_token,
      );
      setPlans((current) => current.map((item) => (item.id === row.id ? row : item)));
    } catch (value) {
      setError(message(value));
    } finally {
      setBusy(false);
    }
  }

  async function execute(plan: Plan) {
    setBusy(true);
    setError("");
    try {
      const rows = await api<Execution[]>(
        `${base}/recovery/${plan.id}/execute`,
        { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() } },
        session.csrf_token,
      );
      setPlans(await api<Plan[]>(`${base}/recovery`));
      setNotice(rows.length ? "Approved recovery task created in project records." : "No action was executed.");
    } catch (value) {
      setError(message(value));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {!project && !error && <p role="status">Loading project access...</p>}
      {project && !canWrite && (
        <p className="workflow-notice">Read-only access. Ask your project lead to record changes.</p>
      )}
      <div className="page-heading">
        <div>
          <div className="eyebrow">APPROVAL-CONTROLLED RECOVERY</div>
          <h1>Recovery Copilot</h1>
          <p>
            Turn an open risk into a recovery proposal. AI uses project records only with consent;
            otherwise, recommendations follow set rules. Client updates stay drafts, and a project
            lead must approve internal tasks.
          </p>
        </div>
      </div>
      {error && <div className="alert" role="alert">{error}</div>}
      {notice && <p className="success" role="status">{notice}</p>}

      <section className="panel">
        <h2>Create a recovery plan</h2>
        {!loaded && !error && <p role="status">Loading recovery records…</p>}
        {loaded && !error && !risks.length && <EmptyState title="Start with a risk to address" href={`${base}/risks`} action="Review project risks">Refresh Risks &amp; attention to find recorded issues that need a recovery plan.</EmptyState>}
        {risks.length > 0 && (
          <>
            <label>
              Open risk
              <select value={riskId} onChange={(event) => setRiskId(event.target.value)}>
                {risks.map((risk) => <option key={risk.id} value={risk.id}>{risk.title}</option>)}
              </select>
            </label>
            <button className="primary" onClick={createPlan} disabled={!canWrite || busy || !riskId}>
              {busy ? "Creating..." : "Draft recovery plan"}
            </button>
          </>
        )}
      </section>

      <section className="panel">
        <h2>Plans and approvals</h2>
        {loaded && !error && !plans.length && <EmptyState title="No recovery plans yet">Choose an open risk above to draft a proposal. Review the recommendations before approving any internal task.</EmptyState>}
        {plans.map((plan) => (
          <article className="source-row decision-card" key={plan.id}>
            <div>
              <span className="badge">{plan.status}</span>
              <h3>{plan.title}</h3>
              <p>{plan.rationale}</p>
              <p role={["queued", "running"].includes(plan.generation_status) ? "status" : undefined}>
                Recommendation: {plan.generation_status} · Provenance: {plan.provenance}
              </p>
              {plan.generation_warning && (
                <p className="workflow-notice" role="status">{plan.generation_warning}</p>
              )}
              <p><Link href={`${base}/risks`} className="text-button">Source risk: {risks.find(r => r.id === plan.risk_id)?.title ?? plan.risk_id} →</Link></p>
              <small>Proposed actions: {plan.actions.map((action) => String(action.title ?? action.type)).join(", ")}</small>
              {(() => {
                const rec = plan.recommendations as Record<string, unknown>;
                if (!rec || typeof rec !== "object") return null;
                return (
                  <details open>
                    <summary>Recommendations, questions, and missing information</summary>
                    <div className="stack">
                      {Array.isArray(rec.corrective_actions) && rec.corrective_actions.length > 0 && (
                        <div><h4>Corrective actions</h4><ul>{(rec.corrective_actions as string[]).map((action, i) => <li key={i}>{action}</li>)}</ul></div>
                      )}
                      {Array.isArray(rec.clarification_questions) && rec.clarification_questions.length > 0 && (
                        <div><h4>Clarification questions</h4><ul>{(rec.clarification_questions as string[]).map((q, i) => <li key={i}>{q}</li>)}</ul></div>
                      )}
                      {Array.isArray(rec.missing_information) && rec.missing_information.length > 0 && (
                        <div><h4>Missing information</h4><ul>{(rec.missing_information as string[]).map((info, i) => <li key={i}>{info}</li>)}</ul></div>
                      )}
                      {typeof rec.draft_client_update === "string" && rec.draft_client_update && (
                        <div><h4>Draft client update (do not send)</h4><blockquote>{rec.draft_client_update}</blockquote><p className="subtle">This is draft text for internal review. It is not sent to the client automatically.</p></div>
                      )}
                    </div>
                  </details>
                );
              })()}
            </div>
            <div className="project-step-links decision-actions"><p>{plan.status === "approved" ? "Approved for execution. Creating the task is a separate action." : plan.status === "executed" ? "The approved internal task has been created." : "Review the proposal before approving. Approval alone does not create a task."}</p>
              {plan.status === "draft" && plan.generation_status !== "queued" && plan.generation_status !== "running" && (
                <>
                  <button disabled={!canWrite || busy} onClick={() => decide(plan, "approve")}>Approve</button>
                  <button disabled={!canWrite || busy} onClick={() => decide(plan, "reject")}>Reject</button>
                </>
              )}
              {plan.status === "approved" && (
                <button className="primary" disabled={!canWrite || busy} onClick={() => execute(plan)}>
                  Execute approved task
                </button>
              )}
            </div>
          </article>
        ))}
      </section>
    </>
  );
}
