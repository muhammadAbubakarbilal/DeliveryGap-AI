"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";
type Client = components["schemas"]["ClientOut"];

export default function Clients() {
  const session = useSession();
  const [rows, setRows] = useState<Client[] | null>(null);
  const [editing, setEditing] = useState<Client | "new" | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<"active" | "archived">("active");
  const [refresh, setRefresh] = useState(0);
  const keys = useRef(new Map<string, string>());
  useEffect(() => { const abort = new AbortController(); api<Client[]>(`/clients?page=${page}&status=${status}`, {signal: abort.signal}).then(setRows).catch(e => {if (!abort.signal.aborted) setError(message(e));}); return () => abort.abort(); }, [page, status, refresh]);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    const form = new FormData(event.currentTarget);
    const body = JSON.stringify({name: form.get("name"), contact_email: form.get("email"), notes: form.get("notes"), ...(editing && editing !== "new" ? {revision: editing.revision} : {})});
    const key = keys.current.get(body) ?? crypto.randomUUID(); keys.current.set(body, key);
    try { await api(`/clients${editing && editing !== "new" ? `/${editing.id}` : ""}`, {method: editing === "new" ? "POST" : "PATCH", body, headers:{"Idempotency-Key": key}}, session.csrf_token); setEditing(null); setNotice("Client saved."); setRefresh(n => n + 1); keys.current.clear(); }
    catch (e) {setError(message(e));} finally {setBusy(false);}
  }
  async function setArchived(row: Client) {
    const archived = !row.archived;
    if (archived && !window.confirm(`Move ${row.name} to previous clients? Its project associations will be retained.`)) return;
    setBusy(true); setError(""); setNotice("");
    const body = JSON.stringify({archived, revision:row.revision});
    const key = keys.current.get(body) ?? crypto.randomUUID(); keys.current.set(body, key);
    try {
      await api(`/clients/${row.id}/archive`, {method:"POST", body, headers:{"Idempotency-Key":key}}, session.csrf_token);
      setNotice(archived ? `${row.name} moved to previous clients.` : `${row.name} restored.`);
      setRefresh(n => n + 1);
      keys.current.delete(body);
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  return <><div className="page-heading"><div><div className="eyebrow">AGENCY RELATIONSHIPS</div><h1>Clients</h1><p>Keep client contacts connected to their projects. Administrators manage client details.</p></div>{session.user.is_admin && <button className="primary" onClick={() => setEditing("new")}>New client</button>}</div>
    {session.user.is_admin && <nav className="tabs" aria-label="Client lifecycle views"><button aria-pressed={status === "active"} className={status === "active" ? "selected" : ""} onClick={() => {setStatus("active"); setPage(1); setRows(null);}}>Current clients</button><button aria-pressed={status === "archived"} className={status === "archived" ? "selected" : ""} onClick={() => {setStatus("archived"); setPage(1); setRows(null);}}>Previous clients</button></nav>}
    {error && <div className="alert" role="alert">{error}<button onClick={() => {setError(""); setRefresh(n => n + 1);}}>Refresh</button></div>}{notice && <p role="status">{notice}</p>}
    {editing && <section className="panel"><h2>{editing === "new" ? "Create client" : "Edit client"}</h2><form key={editing === "new" ? "new" : editing.id} onSubmit={save}><div className="form-grid"><label>Client name<input name="name" required maxLength={120} defaultValue={editing === "new" ? "" : editing.name} /></label><label>Contact email<input name="email" type="email" maxLength={254} defaultValue={editing === "new" ? "" : editing.contact_email} /></label><label>Notes<textarea name="notes" maxLength={4000} defaultValue={editing === "new" ? "" : editing.notes} /></label></div><button className="primary" disabled={busy}>{busy ? "Saving…" : "Save client"}</button><button type="button" disabled={busy} onClick={() => setEditing(null)}>Cancel</button></form></section>}
    {!rows && !error && <p role="status">Loading clients…</p>}<div className="project-grid">{rows?.map(row => <section className="panel" key={row.id}><h2>{row.name}</h2>{row.archived && <span className="badge">Previous client</span>}<p>{row.contact_email || "No contact email"}</p><p>{row.notes}</p>{session.user.is_admin && <div className="page-actions"><button onClick={() => setEditing(row)}>Edit {row.name}</button><button disabled={busy} onClick={() => void setArchived(row)}>{row.archived ? "Restore client" : "Move to previous clients"}</button></div>}</section>)}</div>
    {rows?.length === 0 && <div className="empty-state"><h2>{status === "archived" ? "No previous clients" : "No clients yet"}</h2><p>{status === "archived" ? "Archived clients will stay here with their project associations intact." : session.user.is_admin ? "Create a client, then associate it from the project’s delivery plan." : "Clients appear here when linked to projects you can access."}</p></div>}
    <div className="pagination"><button disabled={page === 1} onClick={() => setPage(n => n - 1)}>Previous clients</button><span>Page {page}</span><button disabled={!rows || rows.length < 50} onClick={() => setPage(n => n + 1)}>Next clients</button></div>
  </>;
}
