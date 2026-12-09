"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, invalidateCache, message } from "@/lib/api";
import { useSession } from "@/components/layout/shell";
import type { components } from "@/lib/api-types";
import { reviewStatusLabel } from "@/lib/utils/workflow-language";

export function WorkspaceOverview({ mode = "dashboard", projectId }: { mode?: "dashboard" | "approvals" | "activity"; projectId?: string }) {
  const session = useSession();
  const isLead = session.project_roles.includes("lead");
  const [data, setData] = useState<components["schemas"]["WorkspaceOverview"] | null>(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [query, setQuery] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams();
    if (mode !== "dashboard") params.set("view", mode);
    if (projectId) params.set("project_id", projectId);
    const queryString = params.toString();
    const endpoint = queryString ? `/workspace/overview?${queryString}` : "/workspace/overview";
    api<components["schemas"]["WorkspaceOverview"]>(endpoint, { signal: controller.signal }).then(setData).catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [mode, projectId, refresh]);
  return <><div className="page-heading"><div><div className="eyebrow">{mode === "dashboard" ? isLead ? "PROJECT LEAD WORKSPACE" : "YOUR WORKSPACE" : "PROJECT WORKSPACE"}</div><h1>{mode === "dashboard" ? isLead ? "Delivery overview" : "My workspace" : mode === "approvals" ? "Review queue" : "Project activity"}</h1><p>{mode === "activity" ? "See what changed, who changed it, and when." : mode === "dashboard" && isLead ? "Start with decisions and follow-ups that need your attention." : mode === "dashboard" ? "Your assigned projects, delivery actions, and recent project updates." : "Items needing an authorized decision or follow-up appear here by default."}</p></div><Link className="primary" href={mode === "dashboard" && isLead ? "/approvals" : "/projects"}>{mode === "dashboard" && isLead ? "Open review queue" : "Open projects"}</Link></div>
    {error && <div role="alert" className="alert">{error}<button onClick={() => { setError(""); invalidateCache("/workspace/overview"); setRefresh(n => n + 1); }}>Retry</button></div>}
    {!data && !error && <p role="status">Loading workspace records…</p>}
    {data && <>
      {mode === "dashboard" && data.project_count === 0 ? <section className="welcome-panel"><span className="eyebrow">START HERE</span><h2>No projects assigned to you</h2><p>Your workspace has no projects assigned to your account yet. Ask an administrator for access.</p><Link className="workflow-action" href="/projects">View my projects</Link></section> : <>
      {(mode !== "dashboard" || isLead) && mode !== "activity" && <section className="panel"><div className="section-heading"><h2>Decisions and follow-ups</h2><label>Filter by project or topic<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search pending work" /></label></div><p className="subtle">Open an item to review its evidence and record an authorized next action.</p>
        {data.attention.filter(item => `${item.title} ${item.project_name} ${item.kind}`.toLowerCase().includes(query.toLowerCase())).map(item => <div className="source-row" key={item.id}><div><span className="badge">{item.kind}</span><h3>{item.title}</h3><p>{item.project_name} · {item.status === "draft" || item.status === "proposed" ? "Awaiting review" : reviewStatusLabel(item.status)}</p></div><Link href={item.href}>Open review →</Link></div>)}
        {query && data.attention.length > 0 && !data.attention.some(item => `${item.title} ${item.project_name} ${item.kind}`.toLowerCase().includes(query.toLowerCase())) && <p role="status">No actions match this filter. Try a project name or clear your search.</p>}
        {!data.attention.length && <div className="empty-state"><h3>No pending decisions</h3><p>There are no review actions waiting for you.</p><Link href="/projects">Browse projects</Link></div>}
      </section>}
      {mode === "dashboard" && <details className={isLead ? "workspace-secondary workspace-project-list" : undefined} open={!isLead || undefined}>
        <summary>{isLead ? `Projects and access (${data.project_count})` : "My projects"}</summary>
        <section className="panel"><div className="section-heading"><div><h2>{isLead ? "Projects you lead or belong to" : "My projects"}</h2><p className="subtle">Showing up to 10 of {data.project_count} authorized projects.</p></div><Link href="/projects">View all projects</Link></div>
          {data.projects.map(project => <div className="source-row" key={project.id}><div><h3><Link href={`/projects/${project.id}`}>{project.name}</Link></h3><p>{project.status.replaceAll("_", " ")} · {project.role === "lead" ? "Project lead" : project.role === "reviewer" ? "Reviewer" : project.role === "admin" ? "Workspace admin" : "Member"}</p></div><Link href={`/projects/${project.id}`}>Open project →</Link></div>)}
        </section>
      </details>}
      {mode === "dashboard" && !isLead && <section className="panel"><h2>Actions assigned to me</h2><p className="subtle">Active delivery tasks assigned to your account.</p>{data.assigned_tasks.length ? data.assigned_tasks.map(task => <div className="source-row" key={task.task_id}><div><h3><Link href={task.href}>{task.title}</Link></h3><p>{task.project_name} · {task.status.replaceAll("_", " ")} · {task.priority}{task.due_date ? ` · Due ${task.due_date}` : ""}</p></div><Link href={task.href}>Open task →</Link></div>) : <p role="status">No active tasks are assigned to you yet.</p>}</section>}
      {mode === "dashboard" && <section className="panel"><h2>{isLead ? "Upcoming delivery checkpoints" : "Delivery signals in my projects"}</h2>
        {isLead ? data.upcoming_milestones.length ? data.upcoming_milestones.map(item => <div className="source-row" key={item.id}><Link href={`/projects/${item.project_id}/tasks`}>{item.title}</Link><span>{item.due_date} · {item.status.replaceAll("_", " ")}</span></div>) : <p>No upcoming delivery checkpoints are recorded.</p>
          : <><div className="source-row"><span>Requirements awaiting review</span><strong>{data.pending_requirements}</strong></div><div className="source-row"><span>Open change findings</span><strong>{data.pending_findings}</strong></div><div className="source-row"><span>Evidence links awaiting review</span><strong>{data.pending_evidence}</strong></div><p className="subtle">These counts cover only your assigned projects. Ask a project lead about decisions requiring approval.</p></>}
      </section>}
      {mode !== "approvals" && mode === "dashboard" && isLead && (
        <details className="workspace-secondary">
          <summary>Recent project activity</summary>
          <section className="panel">
            {data.activity.length ? data.activity.map(item => (
              <div className="source-row" key={item.id}>
                <div><Link href={`/projects/${item.project_id}`}>{item.project_name}</Link><p>{item.event.replaceAll(".", " ").replaceAll("_", " ")}</p></div>
                <small>{item.actor} · {new Date(item.created_at).toLocaleString()}</small>
              </div>
            )) : <p>No recorded project activity yet.</p>}
          </section>
        </details>
      )}
      {mode !== "approvals" && mode !== "dashboard" && (
        <section className="panel">
          <h2>Recent activity</h2>
          {data.activity.length ? data.activity.map(item => (
            <div className="source-row" key={item.id}>
              <div><Link href={`/projects/${item.project_id}`}>{item.project_name}</Link><p>{item.event.replaceAll(".", " ").replaceAll("_", " ")}</p></div>
              <small>{item.actor} · {new Date(item.created_at).toLocaleString()}</small>
            </div>
          )) : <p>No recorded project activity yet.</p>}
        </section>
      )}
      </>}
    </>}
  </>;
}
