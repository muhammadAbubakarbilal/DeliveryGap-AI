"use client";

import { useEffect, useState } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

type Connection = components["schemas"]["GitHubConnectionOut"];
type SyncResult = components["schemas"]["GitHubSyncOut"];

export function GitHubEvidence({ projectId }: { projectId: string }) {
  const session = useSession();
  const [error, setError] = useState("");
  const [project, setProject] = useState<Project | null>(null);
  const canWrite = project?.status === "active" && (session.user.is_admin || ["lead", "member"].includes(project.role ?? ""));
  useEffect(() => { const controller = new AbortController(); api<Project>(`/projects/${projectId}`, {signal:controller.signal}).then(setProject).catch(value => {if (!controller.signal.aborted) setError(message(value));}); return () => controller.abort(); }, [projectId]);
  const base = `/projects/${projectId}/github`;
  const [connection, setConnection] = useState<Connection | null>(null);
  const [owner, setOwner] = useState("");
  const [repository, setRepository] = useState("");
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api<Connection | null>(base, { signal: controller.signal })
      .then(row => { setConnection(row); if (row) { setOwner(row.owner); setRepository(row.repository); } })
      .catch(value => { if (!controller.signal.aborted) setError(message(value)); });
    return () => controller.abort();
  }, [base]);

  async function configure(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const row = await api<Connection>(base, { method: "POST", body: JSON.stringify({ owner, repository, access_token: token }) }, session.csrf_token);
      setConnection(row); setToken(""); setNotice("Repository connection saved. Tokens are never displayed or persisted in plaintext.");
    } catch (value) { setError(message(value)); } finally { setBusy(false); }
  }

  async function sync() {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await api<SyncResult>(`${base}/sync`, { method: "POST", body: JSON.stringify({ access_token: token || null }) }, session.csrf_token);
      setConnection(result.connection); setToken(""); if (result.errors.length) setError(result.errors.join(" ")); setNotice(`${result.synced} evidence records synchronized${result.errors.length ? `; ${result.errors.length} record errors reported.` : "."}`);
    } catch (value) { setError(message(value)); } finally { setBusy(false); }
  }

  return <>{!project && !error && <p role="status">Loading project access?</p>}{project && !canWrite && <p className="workflow-notice">Read-only access. Ask your project lead to record changes.</p>}
    <div className="page-heading"><div><div className="eyebrow">DELIVERY EVIDENCE</div><h1>GitHub evidence</h1><p>Bring pull requests, issues and check results into this project for evidence review. Synchronization starts only when you choose Sync evidence.</p></div></div>
    {error && <div className="alert" role="alert">{error}</div>}
    {notice && <div className="success" role="status">{notice}</div>}
    <section className="panel"><h2>Repository connection</h2><p className="subtle">Optional: you can also add evidence manually or import a CSV. Use a token authorized for this repository; saving a connection does not accept evidence links.</p><form onSubmit={configure}><div className="form-grid"><label>Owner<input required value={owner} onChange={event => setOwner(event.target.value)} placeholder="acme" /></label><label>Repository<input required value={repository} onChange={event => setRepository(event.target.value)} placeholder="repository" /></label><label>Personal access token<input required={!connection} type="password" value={token} onChange={event => setToken(event.target.value)} placeholder={connection ? "Enter token to configure or sync" : "Token is used only for this request"} /></label></div><div className="button-row"><button className="primary" disabled={!canWrite || busy || !token}>{busy ? "Saving…" : connection ? "Update connection" : "Save connection"}</button>{connection && <button type="button" className="secondary" disabled={!canWrite || busy || !token} onClick={sync}>Sync evidence</button>}</div></form></section>
    <section className="panel"><h2>Sync status</h2>{connection?.last_error && <p role="alert">{connection.last_error}</p>}{connection ? <dl className="detail-list"><div><dt>Repository</dt><dd>{connection.owner}/{connection.repository}</dd></div><div><dt>Status</dt><dd><span className="badge">{connection.status}</span></dd></div><div><dt>Token</dt><dd>••••{connection.token_last4}</dd></div><div><dt>Last sync</dt><dd>{connection.last_sync_at ? new Date(connection.last_sync_at).toLocaleString() : "Not synchronized"}</dd></div></dl> : <p>No repository is connected yet.</p>}<p className="subtle">Sync reads up to 50 pull requests, 50 issues, and 50 checks on the default-branch HEAD per run. Link them from Delivery evidence. Live GitHub connectivity depends on valid credentials and network access. Synced pull requests remain reviewable evidence and are not proof of requirement completion by themselves.</p></section>
  </>;
}
