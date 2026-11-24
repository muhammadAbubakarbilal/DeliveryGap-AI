"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, message, type ProjectPage } from "@/lib/api";

export function ProjectDestination({kind}: {kind:"assistant" | "reports" | "settings"}) {
  const [result, setResult] = useState<{key: string; data: ProjectPage} | null>(null);
  const [failure, setFailure] = useState<{key: string; message: string} | null>(null);
  const [page, setPage] = useState(1); const [query, setQuery] = useState(""); const [refresh, setRefresh] = useState(0);
  const requestKey = JSON.stringify([page, query, refresh]);
  const data = result?.key === requestKey ? result.data : null;
  const error = failure?.key === requestKey ? failure.message : "";
  useEffect(() => {
    const abort = new AbortController();
    const timer = setTimeout(() => {
      api<ProjectPage>(`/projects?page=${page}&q=${encodeURIComponent(query)}`, {signal: abort.signal})
        .then(data => {if (!abort.signal.aborted) {setResult({key: requestKey, data}); setFailure(null);}})
        .catch(e => {if (!abort.signal.aborted) setFailure({key: requestKey, message: message(e)});});
    }, 180);
    return () => {clearTimeout(timer); abort.abort();};
  }, [page, query, requestKey]);
  const label = {assistant:"Project AI", reports:"Reports", settings:"Settings"}[kind];
  return <><div className="page-heading"><div><div className="eyebrow">PROJECT WORKSPACE</div><h1>{label}</h1><p>{kind === "assistant" ? "Choose a project to ask grounded questions about its scope and delivery. Each conversation is limited to that project; use Portfolio AI for cross-project questions." : kind === "reports" ? "Open a project to generate, inspect and export saved scope and delivery reports. Each report preserves the records as they were when generated." : "Choose a project to manage its settings, members and external AI consent."}</p></div></div><label>Search projects<input value={query} onChange={e => {setQuery(e.target.value); setPage(1);}} /></label>{error && <div className="alert" role="alert">{error}<button onClick={() => setRefresh(n => n + 1)}>Retry loading projects</button></div>}{!data && !error && <p role="status">Loading projects…</p>}<div className="project-grid">{data?.items.map(project => <Link className="project-card" key={project.id} href={`/projects/${project.id}${kind === "assistant" ? "/assistant" : kind === "reports" ? "/evidence#reports" : ""}`}><h2>{project.name}</h2><p>{project.description}</p><span>Open {label.toLowerCase()} →</span></Link>)}</div>{data?.items.length === 0 && <div className="empty-state"><h2>No matching projects</h2><Link href="/projects">Create or browse projects</Link></div>}{data && data.total > data.page_size && <div className="pagination"><button disabled={page === 1} onClick={() => setPage(n => n - 1)}>Previous projects</button><span>Page {page}</span><button disabled={!data || page * data.page_size >= data.total} onClick={() => setPage(n => n + 1)}>Next projects</button></div>}</>;
}
