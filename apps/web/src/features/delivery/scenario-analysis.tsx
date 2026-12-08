"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { processingLabel } from "@/lib/utils/workflow-language";
import { useSession } from "@/components/layout/shell";

type Task = components["schemas"]["TaskOut"];
type Scenario = components["schemas"]["ScenarioOut"];

export function ScenarioAnalysis({ projectId }: { projectId: string }) {
  const session = useSession();
  const [error, setError] = useState("");
  const [project, setProject] = useState<Project | null>(null);
  const canWrite = project?.status === "active" && (session.user.is_admin || ["lead", "member"].includes(project.role ?? ""));
  const scenarioLabels: Record<string, string> = { delay_task: "Delay a task", resolve_blocker: "Resolve a blocker", remove_task: "Remove a deliverable", add_capacity: "Add team capacity" };
  useEffect(() => { const controller = new AbortController(); api<Project>(`/projects/${projectId}`, {signal:controller.signal}).then(setProject).catch(value => {if (!controller.signal.aborted) setError(message(value));}); return () => controller.abort(); }, [projectId]);
  const base = `/projects/${projectId}`;
  const [tasks, setTasks] = useState<Task[]>([]);
  const [runs, setRuns] = useState<Scenario[]>([]);
  const [type, setType] = useState("delay_task");
  const [taskId, setTaskId] = useState("");
  const [days, setDays] = useState("1");
  const [busy, setBusy] = useState(false);
  const [explainingId, setExplainingId] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([api<Task[]>(`${base}/tasks`, { signal: controller.signal }), api<Scenario[]>(`${base}/scenarios`, { signal: controller.signal })])
      .then(([taskRows, scenarioRows]) => { setTasks(taskRows); setRuns(scenarioRows); if (taskRows[0]) setTaskId(taskRows[0].id); })
      .catch(errorValue => { if (!controller.signal.aborted) setError(message(errorValue)); });
    return () => controller.abort();
  }, [base]);
  async function simulate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const row = await api<Scenario>(`${base}/scenarios`, { method: "POST", body: JSON.stringify({ scenario_type: type, task_id: type === "add_capacity" ? null : taskId || null, days: Number(days) }) }, session.csrf_token);
      setRuns(current => [row, ...current]);
    } catch (errorValue) { setError(message(errorValue)); } finally { setBusy(false); }
  }
  async function explain(run: Scenario) {
    setExplainingId(run.id);
    setError("");
    try {
      await api(
        `${base}/scenarios/${run.id}/explanation`,
        { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() } },
        session.csrf_token,
      );
      for (let attempt = 0; attempt < 30; attempt += 1) {
        await new Promise(resolve => window.setTimeout(resolve, 2000));
        const latest = await api<Scenario[]>(`${base}/scenarios`);
        setRuns(latest);
        const updated = latest.find(item => item.id === run.id);
        if (updated && !["queued", "running"].includes(updated.ai_explanation_status)) {
          if (updated.ai_explanation_status !== "completed") {
            throw new Error(updated.ai_generation_warning ?? "AI explanation could not be generated.");
          }
          return;
        }
      }
      throw new Error("AI explanation is still processing. Refresh the scenario history shortly.");
    } catch (errorValue) {
      setError(message(errorValue));
    } finally {
      setExplainingId("");
    }
  }
  return <>{!project && !error && <p role="status">Loading project access…</p>}{project && !canWrite && <p className="workflow-notice">Read-only access. Ask your project lead to record changes.</p>}<div className="page-heading"><div><div className="eyebrow">DELIVERY SCENARIOS</div><h1>Scenario analysis</h1><p>Explore how a delay or change in capacity could affect the delivery plan. This uses recorded durations and dependencies; it does not change your tasks or predict the future.</p></div></div>{error && <div className="alert" role="alert">{error}</div>}<section className="panel"><h2>Run a scenario</h2>{!tasks.length && <p className="workflow-notice">To explore a task delay or blocker, first add tasks with estimated durations in Tasks & delivery. You can still model added capacity without selecting a task. <Link href={`${base}/tasks`}>Open task planning →</Link></p>}<form onSubmit={simulate}><div className="form-grid"><label>Scenario<select value={type} onChange={event => setType(event.target.value)}><option value="delay_task">Delay a task</option><option value="resolve_blocker">Resolve a blocker</option><option value="remove_task">Remove a deliverable</option><option value="add_capacity">Add capacity</option></select></label><label>Task<select value={taskId} onChange={event => setTaskId(event.target.value)} disabled={type === "add_capacity"}><option value="">Select task</option>{tasks.map(task => <option key={task.id} value={task.id}>{task.title} ({task.estimated_days} days)</option>)}</select></label><label>Scenario change (days)<input type="number" min="1" max="365" value={days} onChange={event => setDays(event.target.value)} /></label></div><button className="primary" disabled={!canWrite || busy || (type !== "add_capacity" && !taskId)}>{busy ? "Simulating…" : "Run scenario"}</button></form></section><section className="panel"><h2>Scenario history</h2>{!runs.length && <div className="guided-empty"><h3>No scenario simulations yet</h3><p>Run a scenario to compare its projected duration with the current plan. Add task estimates first to explore task delays.</p></div>}{runs.map(run => {const result = run.result as {base_duration_days?: number; scenario_duration_days?: number; delta_days?: number; base_critical_path?: Array<{id:string; title:string}>; scenario_critical_path?: Array<{id:string; title:string}>}; return <article className="source-row" key={run.id}><div><span className="badge">{scenarioLabels[run.scenario_type] ?? run.scenario_type.replaceAll("_", " ")}</span><h3>{result.scenario_duration_days ?? "Unknown"} days projected scenario duration</h3><dl className="scenario-comparison"><div><dt>Current plan</dt><dd>{result.base_duration_days ?? "Unknown"} days</dd></div><div><dt>Change in this scenario</dt><dd>{result.delta_days ?? "Unknown"} days</dd></div></dl><p>{run.explanation}</p><p><strong>Tasks on the changed critical path:</strong> {(result.scenario_critical_path ?? []).map(item => item.title).join(" → ") || "No tasks"}</p><details><summary>How this scenario was calculated</summary><p>{run.provenance}</p></details><p>AI explanation: {processingLabel(run.ai_explanation_status)}</p>{run.ai_explanation && <p>{run.ai_explanation}</p>}{run.ai_generation_warning && <p role="status">{run.ai_generation_warning}</p>}{canWrite && run.ai_explanation_status !== "queued" && run.ai_explanation_status !== "running" && <button type="button" disabled={explainingId !== ""} onClick={() => void explain(run)}>{explainingId === run.id ? "Generating AI explanation…" : "Generate AI explanation"}</button>}{explainingId === run.id && <p role="status">The deterministic simulation is unchanged; AI is preparing a separate explanation.</p>}</div></article>})}</section></>;
}
