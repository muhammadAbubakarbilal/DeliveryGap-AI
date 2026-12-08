"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, invalidateCache, message, type Project, type Member } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";
type Task = components["schemas"]["TaskOut"];
type TaskName = components["schemas"]["TaskNameOut"];
type Milestone = components["schemas"]["MilestoneOut"];
type Plan = components["schemas"]["ProjectPlanOut"];
type Client = components["schemas"]["ClientOut"];

type CoreData = {
  project: Project;
  tasks: Task[];
  milestones: Milestone[];
  members: Member[];
  plan: Plan;
  clients: Client[];
};

export function DeliveryPlanning({projectId}: {projectId: string}) {
  const session = useSession();
  const [data, setData] = useState<CoreData | null>(null);
  // taskNames is loaded lazily — only when the dependency <select> is first opened.
  const [taskNames, setTaskNames] = useState<TaskName[]>([]);
  const [taskNamesLoaded, setTaskNamesLoaded] = useState(false);
  const [editing, setEditing] = useState<Task | "new" | null>(null);
  const [milestone, setMilestone] = useState<Milestone | "new" | null>(null);
  const [error, setError] = useState(""); const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false); const [refresh, setRefresh] = useState(0);
  const [page, setPage] = useState(1); const [filter, setFilter] = useState("");
  const [taskView, setTaskView] = useState<"active" | "completed" | "archived">("active");
  const [milestoneView, setMilestoneView] = useState<"active" | "completed" | "archived">("active");
  const keys = useRef(new Map<string, string>());
  const tasksSectionRef = useRef<HTMLElement>(null);
  const base = `/projects/${projectId}`;
  const clientStatus = session.user.is_admin ? "all" : "active";

  // Core data: project, paged tasks, milestones, members, plan, clients.
  // allTasks (view=all) is intentionally excluded — fetched lazily below.
  useEffect(() => {
    const abort = new AbortController();
    const options = {signal: abort.signal};
    Promise.all([
      api<Project>(base, options),
      api<Task[]>(`${base}/tasks?page=${page}&view=${taskView}`, options),
      api<Milestone[]>(`${base}/milestones?view=all`, options),
      api<Member[]>(`${base}/members`, options),
      api<Plan>(`${base}/plan`, options),
      api<Client[]>(`/clients?status=${clientStatus}`, options),
    ]).then(([project, tasks, milestones, members, plan, clients]) => {
      if (!abort.signal.aborted) {
        setData({project, tasks, milestones, members, plan, clients});
        setBusy(false);
      }
    }).catch(e => {
      if (!abort.signal.aborted) {setError(message(e)); setBusy(false);}
    });
    return () => abort.abort();
  }, [base, page, refresh, taskView, clientStatus]);

  // After a mutation that could affect taskNames, reload only if already loaded.
  useEffect(() => {
    if (!taskNamesLoaded || refresh === 0) return;
    const abort = new AbortController();
    api<TaskName[]>(`${base}/tasks/names`, {signal: abort.signal})
      .then(names => { if (!abort.signal.aborted) setTaskNames(names); })
      .catch(() => {}); // best-effort; core tasks list is the authoritative display
    return () => abort.abort();
  }, [base, refresh, taskNamesLoaded]);

  /** Load task names on demand when the dependency selector is first opened. */
  function ensureTaskNames() {
    if (taskNamesLoaded) return;
    setTaskNamesLoaded(true);
    api<TaskName[]>(`${base}/tasks/names`)
      .then(names => setTaskNames(names))
      .catch(error => {
        setTaskNamesLoaded(false);
        setError(message(error));
      });
  }

  const canWrite = data?.project.status === "active" && (session.user.is_admin || ["lead", "member"].includes(data?.project.role ?? ""));
  const canLead = data?.project.status === "active" && (session.user.is_admin || data?.project.role === "lead");

  async function persist(path: string, payload: object, method: string) {
    const body = JSON.stringify(payload);
    const key = keys.current.get(path + body) ?? crypto.randomUUID();
    keys.current.set(path + body, key);
    setBusy(true); setError(""); setNotice("");
    try {
      await api(path, {method, body, headers:{"Idempotency-Key": key}}, session.csrf_token);
      // Invalidate cache entries for this project so the next read is fresh.
      invalidateCache(base);
      setNotice("Saved to project records.");
      setRefresh(n => n + 1);
      keys.current.delete(path + body);
      return true;
    }
    catch (e) {setError(message(e)); setBusy(false); return false;}
  }

  async function saveTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = new FormData(event.currentTarget);
    const payload = {estimated_days: Number(form.get("estimated_days")), title: form.get("title"), description: form.get("description"), status: form.get("status"), priority: form.get("priority"), assigned_to: form.get("assigned_to") || null, milestone_id: form.get("milestone_id") || null, depends_on_id: form.get("depends_on_id") || null, due_date: form.get("due_date") || null, acceptance_criteria: form.get("acceptance_criteria"), revision: editing && editing !== "new" ? editing.revision : 0};
    if (await persist(`${base}/tasks${editing && editing !== "new" ? `/${editing.id}` : ""}`, payload, editing === "new" ? "POST" : "PUT")) setEditing(null);
  }

  async function saveMilestone(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = new FormData(event.currentTarget);
    if (await persist(`${base}/milestones${milestone && milestone !== "new" ? `/${milestone.id}` : ""}`, {title: form.get("title"), due_date: form.get("due_date") || null, status: form.get("status"), revision: milestone && milestone !== "new" ? milestone.revision : 0}, milestone === "new" ? "POST" : "PUT")) setMilestone(null);
  }

  const task = editing && editing !== "new" ? editing : null;
  const mark = milestone && milestone !== "new" ? milestone : null;
  const visibleMilestones = data?.milestones.filter(row => milestoneView === "archived" ? row.archived : !row.archived && (milestoneView === "completed" ? row.status === "completed" : row.status !== "completed")) ?? [];
  const dependencyOptions = new Map<string, TaskName>();
  for (const row of data?.tasks ?? []) dependencyOptions.set(row.id, {id: row.id, title: row.title, archived: row.archived, depends_on_id: row.depends_on_id});
  for (const row of taskNames) dependencyOptions.set(row.id, row);

  return <><div className="page-heading"><div><div className="eyebrow">PLAN TO DELIVERY</div><h1>Tasks & delivery</h1><p>Plan work, record progress, and link delivery evidence to approved requirements.</p></div><div className="page-actions">{data && canWrite && <button className="primary" onClick={() => {setEditing("new"); tasksSectionRef.current?.scrollIntoView({block:"start"});}}>Create task</button>}<Link href={`${base}/evidence`}>Evidence & traceability →</Link></div></div>
    {error && <div className="alert" role="alert">{error}<button onClick={() => {setError(""); setRefresh(n => n + 1);}}>Refresh records</button></div>}{notice && <p role="status">{notice}</p>}{!data && !error && <p role="status">Loading delivery plan…</p>}
    {data && <>
      <section className="panel"><h2>Client & project dates</h2><p className="subtle">Add dates and financial assumptions when known. These are optional planning inputs, not prerequisites for reviewing requirements.</p><form key={data.plan.revision} onSubmit={async event => {event.preventDefault(); const form = new FormData(event.currentTarget); await persist(`${base}/plan`, {client_id: session.user.is_admin ? form.get("client_id") || null : data.plan.client_id, start_date: form.get("start_date") || null, target_date: form.get("target_date") || null, budget_amount: form.get("budget_amount") || null, internal_hourly_cost: form.get("internal_hourly_cost") || null, billing_hourly_rate: form.get("billing_hourly_rate") || null, approved_change_fees: form.get("approved_change_fees") || null, revision: data.plan.revision}, "PUT");}}><fieldset className="planning-group"><legend>Client and schedule</legend><div className="form-grid"><label>Client<select name="client_id" disabled={!session.user.is_admin || !canLead} defaultValue={data.plan.client_id ?? ""}><option value="">Unassigned</option>{data.clients.filter(client => !client.archived || client.id === data.plan.client_id).map(client => <option value={client.id} key={client.id}>{client.name}{client.archived ? " · previous client (current association)" : ""}</option>)}{data.plan.client_id && !data.clients.some(client => client.id === data.plan.client_id) && <option value={data.plan.client_id}>Previous client · existing association</option>}</select></label><label>Start date<input name="start_date" type="date" disabled={!canLead} defaultValue={data.plan.start_date ?? ""} /></label><label>Target date<input name="target_date" type="date" disabled={!canLead} defaultValue={data.plan.target_date ?? ""} /></label></div></fieldset><details className="planning-group"><summary>Financial assumptions <span className="optional-label">Optional</span></summary><div className="form-grid">{([ ["budget_amount", "Project budget"], ["internal_hourly_cost", "Internal hourly cost"], ["billing_hourly_rate", "Billing hourly rate"], ["approved_change_fees", "Approved change fees"] ] as const).map(([name, label]) => <label key={name}>{label}<input name={name} type="number" min="0" step="0.01" disabled={!canLead} defaultValue={data.plan[name] ?? ""} /></label>)}</div><p className="subtle">Use one consistent project currency. Leave unknown financial inputs blank; no rates or fees are inferred.</p></details>{canLead && <button disabled={busy}>Save project plan</button>}</form></section>
      <section className="panel"><div className="section-heading"><h2>Milestones</h2>{canLead && <button onClick={() => setMilestone("new")}>Add milestone</button>}</div><p className="subtle">Milestone completion is recorded by a project lead; task statuses do not automatically approve delivery.</p><nav className="tabs" aria-label="Milestone lifecycle views">{([{value:"active", label:"Active"}, {value:"completed", label:"Completed"}, {value:"archived", label:"Archived"}] as const).map(item => <button key={item.value} aria-pressed={milestoneView === item.value} className={milestoneView === item.value ? "selected" : ""} onClick={() => setMilestoneView(item.value)}>{item.label}</button>)}</nav>{visibleMilestones.map(row => <div className="source-row" key={row.id}><div><h3>{row.title}</h3><p>{row.archived ? "Archived" : row.status.replaceAll("_", " ")} · {row.due_date || "No due date"} · {row.done_tasks ?? "Unknown"}/{row.total_tasks ?? "Unknown"} tasks done</p></div><div>{canLead && !row.archived && <button disabled={busy} onClick={() => setMilestone(row)}>Edit milestone</button>}{canLead && <button disabled={busy} onClick={() => void persist(`${base}/milestones/${row.id}/archive`, {archived: !row.archived, revision: row.revision}, "POST")}>{row.archived ? "Restore milestone" : "Archive milestone"}</button>}</div></div>)}{!visibleMilestones.length && <p>{milestoneView === "active" ? "No active milestones. Add a delivery checkpoint to organize tasks." : milestoneView === "completed" ? "No completed milestones yet." : "No archived milestones."}</p>}
      {milestone && <form key={mark?.id ?? "new"} onSubmit={saveMilestone}><div className="form-grid"><label>Milestone title<input name="title" required maxLength={200} defaultValue={mark?.title ?? ""} /></label><label>Milestone due date<input type="date" name="due_date" defaultValue={mark?.due_date ?? ""} /></label><label>Milestone status<select name="status" defaultValue={mark?.status ?? "planned"}>{["planned", "in_progress", "completed"].map(value => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></label></div><button className="primary" disabled={busy}>Save milestone</button><button type="button" onClick={() => setMilestone(null)}>Cancel</button></form>}</section>
      <section className="panel" id="project-tasks" ref={tasksSectionRef}><div className="section-heading"><h2>Project tasks</h2></div><nav className="tabs" aria-label="Task lifecycle views">{([{value:"active", label:"Active"}, {value:"completed", label:"Completed"}, {value:"archived", label:"Archived"}] as const).map(item => <button key={item.value} aria-pressed={taskView === item.value} className={taskView === item.value ? "selected" : ""} onClick={() => {setTaskView(item.value); setPage(1); setEditing(null);}}>{item.label}</button>)}</nav><label>Filter tasks on this page<input value={filter} onChange={e => setFilter(e.target.value)} placeholder="Title, status or priority" /></label>
      {editing && <form key={task?.id ?? "new"} onSubmit={saveTask}><h3>{task ? "Edit task" : "Create task"}</h3><div className="form-grid"><label>Task title<input name="title" required maxLength={300} defaultValue={task?.title ?? ""} /></label><label>Description<textarea name="description" maxLength={10000} defaultValue={task?.description ?? ""} /></label><label>Status<select name="status" defaultValue={task?.status ?? "todo"}>{[...new Set(["todo", "in_progress", "blocked", "in_review", "done", ...(task ? [task.status] : [])])].map(value => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></label><label>Priority<select name="priority" defaultValue={task?.priority ?? "medium"}>{["low", "medium", "high", "urgent"].map(value => <option key={value}>{value}</option>)}</select></label><label>Assignee<select name="assigned_to" defaultValue={task?.assigned_to ?? ""}><option value="">Unassigned</option>{data.members.filter(member => member.is_active && member.role !== "reviewer").map(member => <option key={member.user_id} value={member.user_id}>{member.display_name}</option>)}</select></label><label>Milestone<select name="milestone_id" defaultValue={task?.milestone_id ?? ""}><option value="">No milestone</option>{data.milestones.filter(row => !row.archived || row.id === task?.milestone_id).map(row => <option value={row.id} key={row.id}>{row.title}{row.archived ? " · archived (existing assignment)" : ""}</option>)}</select></label>
        <label>Depends on
          {/* taskNames is loaded on first open of this select to avoid an eager fetch on mount */}
          <select
            name="depends_on_id"
            defaultValue={task?.depends_on_id ?? ""}
            onFocus={ensureTaskNames}
          >
            <option value="">No dependency</option>
            {[...dependencyOptions.values()].filter(row => row.id !== task?.id && (!row.archived || row.id === task?.depends_on_id)).map(row => <option value={row.id} key={row.id}>{row.title}{row.archived ? " · archived (existing dependency)" : ""}</option>)}
          </select>
        </label>
        <label>Estimated duration (days)<input name="estimated_days" type="number" required min="1" max="365" defaultValue={task?.estimated_days ?? 1} /></label><label>Due date<input type="date" name="due_date" defaultValue={task?.due_date ?? ""} /></label><label>Acceptance criteria<textarea name="acceptance_criteria" maxLength={4000} defaultValue={task?.acceptance_criteria ?? ""} /></label></div><button className="primary" disabled={busy}>{busy ? "Saving…" : "Save task"}</button><button type="button" onClick={() => setEditing(null)}>Cancel</button></form>}
      {data.tasks.filter(row => `${row.title} ${row.status} ${row.priority}`.toLowerCase().includes(filter.toLowerCase())).map(row => <div className="source-row" key={row.id}><div><h3>{row.title}</h3><p>{row.archived ? "Archived" : row.status.replaceAll("_", " ")} · {row.priority} · {row.due_date || "No due date"}</p><p>{row.acceptance_criteria}</p><small>{data.members.find(member => member.user_id === row.assigned_to)?.display_name ?? "Unassigned"} · Revision {row.revision}</small></div><div>{canWrite && !row.archived && <button disabled={busy} onClick={() => setEditing(row)}>Edit task</button>}{canWrite && <button disabled={busy} onClick={() => void persist(`${base}/tasks/${row.id}/archive`, {archived: !row.archived, revision: row.revision}, "POST")}>{row.archived ? "Restore task" : "Archive task"}</button>}<Link href={`${base}/evidence#traceability`}>Link requirements / review evidence</Link></div></div>)}
      {!data.tasks.length && <div className="empty-state"><h3>{taskView === "active" ? "No active tasks" : taskView === "completed" ? "No completed tasks" : "No archived tasks"}</h3><p>{taskView === "active" ? "Create a task with acceptance criteria, then link it to an approved requirement in evidence & traceability." : taskView === "completed" ? "Tasks marked done will appear here." : "Archived tasks stay available here and can be restored."}</p></div>}
      <div className="pagination"><button disabled={page === 1} onClick={() => setPage(n => n - 1)}>Previous tasks</button><span>Page {page}</span><button disabled={data.tasks.length < 50} onClick={() => setPage(n => n + 1)}>Next tasks</button></div></section>
    </>}
  </>;
}
