"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, message } from "@/lib/api";
import { useSession } from "@/components/shell";
import type { components } from "@/lib/api-types";

export function WorkspaceOverview({ mode = "dashboard", projectId }: { mode?: "dashboard" | "approvals" | "activity"; projectId?: string }) {
  const session = useSession();
  const [data, setData] = useState<components["schemas"]["WorkspaceOverview"] | null>(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [query, setQuery] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    api<components["schemas"]["WorkspaceOverview"]>(`/workspace/overview${projectId ? `?project_id=${projectId}` : ""}`, { signal: controller.signal }).then(setData).catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [projectId, refresh]);
  return <><div className="page-heading"><div><div className="eyebrow">YOUR WORKSPACE</div><h1>{mode === "dashboard" ? "Home" : mode === "approvals" ? "Reviews" : "Project activity"}</h1><p>{mode === "activity" ? "See what changed, who changed it, and when." : "Start with the work that needs a decision or follow-up."}</p></div><Link className="primary" href="/projects">Open projects</Link></div>
    {error && <div role="alert" className="alert">{error}<button onClick={() => { setError(""); setRefresh(n => n + 1); }}>Retry</button></div>}
    {!data && !error && <p role="status">Loading workspace records…</p>}
    {data && <>
      {mode === "dashboard" && data.project_count === 0 ? <section className="welcome-panel"><span className="eyebrow">START HERE</span><h2>{session.user.is_admin ? "No projects yet" : "No projects assigned to you"}</h2><p>{session.user.is_admin ? "Create a project to start organizing approved requirements, decisions, and delivery evidence." : "Your workspace has no projects assigned to your account yet. Ask an administrator for access."}</p><Link className="workflow-action" href="/projects">{session.user.is_admin ? "Create your first project" : "View available projects"}</Link></section> : <>
      {mode !== "activity" && <section className="panel"><div className="section-heading"><h2>Decisions and follow-ups</h2><label>Filter by project or topic<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search pending work" /></label></div><p className="subtle">Start with an item below. Open it to see the evidence and choose the next action.</p>
        {data.attention.filter(item => `${item.title} ${item.project_name} ${item.kind}`.toLowerCase().includes(query.toLowerCase())).map(item => <div className="source-row" key={item.id}><div><span className="badge">{item.kind}</span><h3>{item.title}</h3><p>{item.project_name} · {item.status}</p></div><Link href={item.href}>Review evidence →</Link></div>)}
        {query && data.attention.length > 0 && !data.attention.some(item => `${item.title} ${item.project_name} ${item.kind}`.toLowerCase().includes(query.toLowerCase())) && <p role="status">No actions match this filter. Try a project name or clear your search.</p>}
        {!data.attention.length && <div className="empty-state"><h3>No pending reviews</h3><p>Start with a project and upload an agreement, or return to an existing project to continue delivery.</p><Link href="/projects">Browse projects</Link></div>}
      </section>}
      {mode === "dashboard" && <section className="panel"><h2>Work with a deadline</h2>{data.upcoming_milestones.length ? data.upcoming_milestones.map(item => <div className="source-row" key={item.id}><Link href={`/projects/${item.project_id}/tasks`}>{item.title}</Link><span>{item.due_date} · {item.status.replaceAll("_", " ")}</span></div>) : <p>No upcoming or overdue delivery checkpoints are recorded.</p>}</section>}
      {mode !== "approvals" && <section className="panel"><h2>Recent activity</h2>{data.activity.length ? data.activity.map(item => <div className="source-row" key={item.id}><div><Link href={`/projects/${item.project_id}`}>{item.project_name}</Link><p>{item.event.replaceAll(".", " ").replaceAll("_", " ")}</p></div><small>{item.actor} · {new Date(item.created_at).toLocaleString()}</small></div>) : <p>No recorded project activity yet.</p>}</section>}
      </>}
    </>}
  </>;
}
