"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, FolderKanban, Plus, Search, Users, X } from "lucide-react";
import { api, message, type ProjectPage } from "@/lib/api";
import { useSession } from "@/components/layout/shell";

export default function Projects() {
  const session = useSession();
  const [result, setResult] = useState<{ key: string; data: ProjectPage } | null>(null);
  const [listError, setListError] = useState<{ key: string; message: string } | null>(null);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<"active" | "completed" | "archived">("active");
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [busy, setBusy] = useState(false);
  const creationKeys = useRef(new Map<string, string>());
  const creating = useRef(false);
  const requestKey = JSON.stringify([page, status, query, reload]);
  const data = result?.key === requestKey ? result.data : null;
  const loadError = listError?.key === requestKey ? listError.message : "";
  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => {
      api<ProjectPage>(`/projects?page=${page}&status=${status}&q=${encodeURIComponent(query)}`, { signal: controller.signal })
        .then(data => { if (!controller.signal.aborted) { setResult({ key: requestKey, data }); setListError(null); } })
        .catch(e => { if (!controller.signal.aborted) setListError({ key: requestKey, message: message(e) }); });
    }, 180);
    return () => { clearTimeout(timeout); controller.abort(); };
  }, [page, query, requestKey, status]);
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (creating.current) return;
    creating.current = true;
    setBusy(true); setError("");
    const form = new FormData(event.currentTarget);
    const body = JSON.stringify({ name: String(form.get("name") ?? "").trim(), description: String(form.get("description") ?? "").trim() });
    try {
      const key = creationKeys.current.get(body) ?? crypto.randomUUID();
      creationKeys.current.set(body, key);
      await api("/projects", { method: "POST", body, headers: { "Idempotency-Key": key } }, session.csrf_token);
      creationKeys.current.clear();
      setShowForm(false); setQuery(""); setPage(1); setStatus("active"); setReload(x => x + 1);
    }
    catch (e) { setError(`${message(e)} Submit the form again to retry.`); }
    finally { creating.current = false; setBusy(false); }
  }
  return <><div className="page-heading"><div><div className="eyebrow">YOUR WORKSPACE</div><h1>Projects</h1><p>Choose a project to add scope, review changes, and check delivery evidence.</p></div>{session.user.is_admin && <button className="primary" onClick={() => setShowForm(true)}><Plus size={17} /> New project</button>}</div>
    <section className="intro-banner saas-project-intro"><div className="banner-icon"><FolderKanban size={26} /></div><div><h2>One place to agree what is promised and verify what was delivered.</h2><p>Open a project for a short status check and one recommended next step.</p><ol className="project-start-steps"><li>Add approved sources</li><li>Confirm the agreed scope</li><li>Review changes and evidence</li></ol></div></section>
    {showForm && <section className="panel create-panel"><div className="section-heading"><h2>Create a project</h2><button className="icon-button" aria-label="Close create project form" disabled={busy} onClick={() => { setShowForm(false); setError(""); }}><X size={18} /></button></div><p className="subtle">Start with a name. Documents, team members and delivery details can be added later.</p><form onSubmit={create}><div className="form-grid"><label>Project name<input name="name" autoFocus required maxLength={120} placeholder="e.g. Client delivery project" /></label><label>Description <span className="optional-label">Optional</span><textarea name="description" maxLength={4000} placeholder="What is this project building?" /></label></div><button className="primary" disabled={busy}>{busy ? "Creating…" : "Create project"}<ArrowRight size={16} /></button></form></section>}
    {error && <div role="alert" className="alert">{error}</div>}
    {loadError && <div role="alert" className="alert">{loadError} <button className="text-button" onClick={() => setReload(x => x + 1)}>Retry loading projects</button></div>}
    <nav className="tabs" aria-label="Project lifecycle views">{([{value:"active", label:"Active"}, {value:"completed", label:"Completed"}, {value:"archived", label:"Archived"}] as const).map(item => <button key={item.value} aria-pressed={status === item.value} className={status === item.value ? "selected" : ""} onClick={() => {setStatus(item.value); setPage(1);}}>{item.label}</button>)}</nav>
    <div className="list-toolbar"><h2>{status === "active" ? "Active projects" : status === "completed" ? "Completed projects" : "Archived projects"} <span className="count">{data?.total ?? "—"}</span></h2><label className="search"><Search size={17} /><input aria-label="Search projects" placeholder="Search projects…" value={query} onChange={e => { setQuery(e.target.value); setPage(1); }} /></label></div>
    {!data && !loadError ? <div role="status" className="loading">Loading projects…</div> : data?.items.length ? <div className="project-grid">{data.items.map(project => {
      const isSyntheticDemo = /synthetic|demo fixture|fictional/i.test(`${project.name} ${project.description ?? ""}`);
      return <Link className="project-card" key={project.id} href={`/projects/${project.id}`}><div className="card-top"><span className="project-icon"><FolderKanban size={22} /></span><span className="badge-group">{isSyntheticDemo && <span className="badge demo">Synthetic demo</span>}<span className={`badge ${project.status === "active" ? "green" : ""}`}>{project.status}</span></span></div><h3>{project.name}</h3><p>{project.description || "No description added yet."}</p>{isSyntheticDemo && <p className="synthetic-demo-note">Demonstration records only. Not a live Jira, Drive, AI, or delivery claim.</p>}<div className="card-meta"><span><Users size={14} /> {project.member_count} {project.member_count === 1 ? "member" : "members"}</span><span className="role-label">{project.role}</span></div><div className="card-bottom"><span>Created {new Date(project.created_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}</span><ArrowRight size={16} /></div></Link>;
    })}</div> : data && <div className="empty-state"><FolderKanban size={36} /><h2>{query ? "No matching projects" : status === "active" ? "No active projects" : status === "completed" ? "No completed projects" : "No archived projects"}</h2><p>{query ? "Try a different project name." : status === "active" ? session.user.is_admin ? "Create a project to begin tracking delivery." : "Your administrator will add you to an active project." : "Projects in this lifecycle view will appear here. Existing records and history are retained."}</p>{!query && status === "active" && session.user.is_admin && <button className="primary" onClick={() => setShowForm(true)}><Plus size={16} /> Create project</button>}</div>}
    {data && data.total > data.page_size && <div className="pagination"><button disabled={page === 1} onClick={() => setPage(p => p - 1)}>Previous</button><span>Page {page} of {Math.ceil(data.total / data.page_size)}</span><button disabled={page * data.page_size >= data.total} onClick={() => setPage(p => p + 1)}>Next</button></div>}
  </>;
}
