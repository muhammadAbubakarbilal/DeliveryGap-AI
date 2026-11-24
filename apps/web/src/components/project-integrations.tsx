"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "./shell";

type Connection = components["schemas"]["ConnectionOut"];
type Source = components["schemas"]["RecordOut"];
type Operation = components["schemas"]["OperationOut"];
type Readiness = components["schemas"]["ProjectReadiness"];
type Provider = "jira" | "drive";
type RemoteItem = { id: string; name: string; url?: string; mimeType?: string };
type BrowseResult = { sites?: RemoteItem[]; values?: RemoteItem[]; files?: RemoteItem[]; nextPageToken?: string; startAt?: number; maxResults?: number; isLast?: boolean };

function reviewReferences(review: Operation): { url: string; label: string }[] {
  const rows = review.result?.jira_sources;
  if (!Array.isArray(rows)) return [];
  return rows.flatMap(row => {
    if (!row || typeof row !== "object" || typeof row.source_url !== "string" || typeof row.issue_key !== "string") return [];
    return [{ url: row.source_url, label: `Reviewed issue ${row.issue_key}${row.input_truncated ? " (input shortened)" : ""}` }];
  });
}

export function ProjectIntegrations({ projectId }: { projectId: string }) {
  const session = useSession();
  const root = `/projects/${projectId}`;
  const base = `${root}/integrations`;
  const [project, setProject] = useState<Project | null>(null);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [sources, setSources] = useState<Record<Provider, Source[]>>({ jira: [], drive: [] });
  const [operations, setOperations] = useState<Operation[]>([]);
  const [reviews, setReviews] = useState<Operation[]>([]);
  const [baselines, setBaselines] = useState<components["schemas"]["BaselineOut"][]>([]);
  const [baseline, setBaseline] = useState("");
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const pendingKeys = useRef(new Map<string, string>());
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [share, setShare] = useState(false);
  const [items, setItems] = useState<Record<Provider, RemoteItem[]>>({ jira: [], drive: [] });
  const [next, setNext] = useState<Record<Provider, string | null>>({ jira: null, drive: null });
  const [site, setSite] = useState("");
  const [folder, setFolder] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [sourcePages, setSourcePages] = useState<Record<Provider, number>>({ jira: 1, drive: 1 });
  const canManage = project?.status === "active" && session.user.is_admin;
  const canReview = project?.status === "active" && (
    session.user.is_admin || project.role === "lead"
  );
  const canContribute = project?.status === "active" && (
    session.user.is_admin || project.role === "lead" || project.role === "member"
  );
  const canSyncJira = canContribute;
  const canSyncDrive = canContribute && Boolean(
    readiness?.integrations.find(row => row.provider === "drive")?.selected_sources,
  );
  const [autoSyncDraft, setAutoSyncDraft] = useState<{ enabled: boolean; interval: number } | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const [current, rows, jobs, reviewJobs, approvedBaselines, progress] = await Promise.all([
          api<Project>(root, { signal: controller.signal }),
          api<Connection[]>(base, { signal: controller.signal }),
          api<Operation[]>(`${root}/operations?kind=integration_sync`, { signal: controller.signal }),
          api<Operation[]>(`${root}/operations?kind=integration_review`, { signal: controller.signal }),
          api<components["schemas"]["BaselineOut"][]>(`${root}/baselines`, { signal: controller.signal }),
          api<Readiness>(`${root}/readiness`, { signal: controller.signal }),
        ]);
        const recordSets = await Promise.all(rows.map(async row => ({ provider: row.provider, records: await api<Source[]>(`${base}/${row.provider}/records?page=${sourcePages[row.provider]}`, { signal: controller.signal }) })));
        if (controller.signal.aborted) return;
        setProject(current); setConnections(rows); setReadiness(progress); setOperations(jobs); setLoadError("");
        setReviews(reviewJobs); setBaselines(approvedBaselines);
        setSources({ jira: recordSets.find(row => row.provider === "jira")?.records ?? [], drive: recordSets.find(row => row.provider === "drive")?.records ?? [] });
      } catch (value) { if (!controller.signal.aborted) setLoadError(message(value)); }
    }
    void load();
    const timer = setInterval(() => void load(), 5000);
    return () => { controller.abort(); clearInterval(timer); };
  }, [root, base, reload, sourcePages]);
  const jiraConnection = connections.find(row => row.provider === "jira");
  const autoSyncEnabled = autoSyncDraft?.enabled ?? jiraConnection?.auto_sync_enabled ?? false;
  const syncInterval = autoSyncDraft?.interval ?? jiraConnection?.sync_interval_minutes ?? 60;
  const autoSyncDirty = Boolean(autoSyncDraft && (
    autoSyncDraft.enabled !== jiraConnection?.auto_sync_enabled
    || autoSyncDraft.interval !== jiraConnection?.sync_interval_minutes
  ));

  async function action(work: () => Promise<void>) {
    setBusy(true); setError(""); setNotice("");
    try { await work(); setReload(value => value + 1); }
    catch (value) { setError(message(value)); }
    finally { setBusy(false); }
  }
  async function command(path: string, body?: object) {
    const identity = path + JSON.stringify(body ?? {});
    const key = pendingKeys.current.get(identity) ?? crypto.randomUUID();
    pendingKeys.current.set(identity, key);
    await api(path, { method: "POST", body: body ? JSON.stringify(body) : undefined, headers: { "Idempotency-Key": key } }, session.csrf_token);
    pendingKeys.current.delete(identity);
  }
  async function browse(provider: Provider, page?: string, chosenSite = site, chosenFolder = folder) {
    await action(async () => {
      const query = new URLSearchParams();
      if (page) query.set("page", page);
      if (provider === "jira" && chosenSite) query.set("site", chosenSite);
      if (provider === "drive" && chosenFolder) query.set("folder", chosenFolder);
      const result = await api<BrowseResult>(`${base}/${provider}/browse?${query}`);
      setItems(value => ({ ...value, [provider]: result.files ?? result.values ?? result.sites ?? [] }));
      setNext(value => ({ ...value, [provider]: result.nextPageToken ?? (provider === "jira" && chosenSite && result.isLast === false ? String((result.startAt ?? 0) + (result.maxResults ?? 50)) : null) }));
    });
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">PROJECT SOURCES</div><h1>Integrations</h1><p>Choose the Jira work and Drive documents this project may use. External records are read only.</p></div></div>
    {canManage && <section className="showcase-onboarding source-onboarding" aria-labelledby="source-onboarding-heading">
      <div className="section-heading"><div><span className="eyebrow">SUPER ADMIN SOURCE SETUP</span><h2 id="source-onboarding-heading">Assign approved sources safely</h2></div><span className="badge">Project-scoped</span></div>
      <ol className="showcase-onboarding-steps compact">
        <li><span>1</span><div><strong>Confirm authorization</strong><p>Use only accounts and documents the client has approved.</p></div></li>
        <li><span>2</span><div><strong>Connect</strong><p>Connect Jira or Google Drive below.</p></div></li>
        <li><span>3</span><div><strong>Assign</strong><p>Map one Jira project or select specific Drive documents.</p></div></li>
        <li><span>4</span><div><strong>Verify and sync</strong><p>Check status, synchronize, and inspect the imported copies.</p></div></li>
      </ol>
    </section>}
    {!project && !error && !loadError && <p role="status">Loading integration access…</p>}
    {loadError && <div className="alert" role="alert">{loadError} <button onClick={() => setReload(value => value + 1)}>Reload integration status</button></div>}
    {error && <div className="alert" role="alert">{error} <button onClick={() => setReload(value => value + 1)}>Reload integration status</button></div>}
    {notice && <p role="status">{notice}</p>}
    {project && !canManage && <p className="workflow-notice">Only a workspace Super Admin can connect or disconnect accounts, map Jira, assign or remove Drive sources, or configure automatic sync. Project leads and members can manually synchronize assigned sources.</p>}
    <section className="panel"><h2>Source permissions and retained copies</h2><p>Selected source copies are shared with this project’s authorized members. They are retained for audit after disconnection. Disconnected external records are unavailable for new retrieval; approved baselines and saved decisions remain intact. Imports never approve requirements or verify delivery.</p>
      {canManage && <label><input type="checkbox" checked={share} onChange={event => setShare(event.target.checked)} /> I am authorized to share the selected source copies with this project.</label>}
      <p>Drive browsing requires read-only access to existing files and folders. Only documents you select are imported. Your operator must configure and verify the OAuth applications before connection.</p>
    </section>
    {(["jira", "drive"] as const).map(provider => {
      const connection = connections.find(row => row.provider === provider);
      const connected = connection?.status === "connected";
      const own = !connection || connection.actor_id === session.user.id;
      const canBrowse = canManage && (provider === "jira" || own);
      const canSync = provider === "jira" ? canSyncJira : canSyncDrive;
      return <section className="panel" key={provider} aria-label={provider === "jira" ? "Jira connection" : "Google Drive connection"}>
        <h2>{provider === "jira" ? "Jira Cloud" : "Google Drive"}</h2>
        <p>Status: {connection?.status ?? "not connected"}{connection?.last_sync_at && ` · Last synchronized ${new Date(connection.last_sync_at).toLocaleString()}`}</p>
        {connection?.last_error && <p>{connection.last_error}</p>}
        {canManage && <div className="workflow-actions">
          {!connected && <button disabled={busy || !share} onClick={() => void action(async () => {
            const result = await api<components["schemas"]["AuthorizationOut"]>(`${base}/${provider}/authorize`, { method: "POST", body: JSON.stringify({ share_selected_copies_with_project: true }) }, session.csrf_token);
            window.location.assign(result.url);
          })}>Connect {provider === "jira" ? "Jira" : "Google Drive"}</button>}
          {connected && canBrowse && <button disabled={busy} onClick={() => void browse(provider)}>Browse {provider === "jira" ? "Jira projects" : "Drive files"}</button>}
          {connection && connection.status !== "disconnected" && <button disabled={busy} onClick={() => void action(async () => {
            await api(`${base}/${provider}/disconnect`, { method: "POST" }, session.csrf_token);
            setItems(value => ({ ...value, [provider]: [] })); setNotice("Disconnected. Retained source snapshots remain audit records.");
          })}>Disconnect {provider === "jira" ? "Jira" : "Google Drive"}</button>}
        </div>}
        {connected && provider === "jira" && !connection.remote_project_id && <p>An account is connected, but no Jira project is assigned. A Super Admin must assign one before synchronization.</p>}
        {connected && canSync && <button disabled={busy || (provider === "jira" && !connection.remote_project_id) || operations.some(row => ["queued", "running"].includes(row.status))} onClick={() => void action(async () => {
          await command(`${base}/${provider}/sync`); setNotice("Synchronization queued. Status updates appear below.");
        })}>Sync {provider === "jira" ? "Jira" : "Drive"}</button>}
        {connected && sources[provider].some(record => record.status === "synced" && record.selected && (provider === "jira" ? record.artifact_id : record.document_id)) && <p role="status">{provider === "jira" ? "Synchronized issue copies are available for evidence review." : "Document copies are synchronized. Check their processing state before extracting requirements."} <Link href={`${root}/${provider === "jira" ? "evidence" : "documents"}`}>{provider === "jira" ? "Review delivery evidence" : "Review imported documents"}</Link></p>}
        {provider === "jira" && connection?.remote_project_id && <p>Mapped project: {connection.remote_project_name} · {connection.remote_project_key} · ID {connection.remote_project_id}</p>}
        {provider === "jira" && connection && canManage && connected && connection.remote_project_id && <div className="workflow-actions">
          <label><input type="checkbox" checked={autoSyncEnabled} onChange={event => setAutoSyncDraft({ enabled: event.target.checked, interval: syncInterval })} /> Enable automatic Jira synchronization</label>
          <label>Interval in minutes<input type="number" min={5} max={1440} step={1} value={syncInterval} onChange={event => setAutoSyncDraft({ enabled: autoSyncEnabled, interval: Number(event.target.value) })} /></label>
          <button disabled={busy || syncInterval < 5 || syncInterval > 1440 || !Number.isInteger(syncInterval) || !autoSyncDirty} onClick={() => void action(async () => {
            const saved = await api<Connection>(`${base}/jira/auto-sync`, { method: "PUT", body: JSON.stringify({ enabled: autoSyncEnabled, interval_minutes: syncInterval }) }, session.csrf_token);
            setConnections(rows => rows.map(row => row.id === saved.id ? saved : row));
            setAutoSyncDraft(null);
            setNotice(autoSyncEnabled ? `Automatic Jira synchronization enabled every ${syncInterval} minutes.` : "Automatic Jira synchronization disabled.");
          })}>Save automatic sync settings</button>
          <p>Automatic sync is {connection.auto_sync_enabled ? `on (every ${connection.sync_interval_minutes} minutes)` : "off"}{connection.next_auto_sync_at && ` · Next run ${new Date(connection.next_auto_sync_at).toLocaleString()}`}</p>
        </div>}
        {connected && canBrowse && <>
          {provider === "jira" && site && <button disabled={busy} onClick={() => { setSite(""); void browse("jira", undefined, ""); }}>Choose another Jira site</button>}
          {provider === "drive" && folder && <button disabled={busy} onClick={() => { setFolder(""); void browse("drive", undefined, site, ""); }}>Back to Drive root</button>}
          <ul>{items[provider].map(item => <li key={item.id}>
            {provider === "jira" ? <button disabled={busy} onClick={() => {
              if (!site) { setSite(item.id); void browse("jira", undefined, item.id); }
              else void action(async () => { await api(`${base}/jira/mapping`, { method: "POST", body: JSON.stringify({ site_id: site, project_id: item.id }) }, session.csrf_token); setNotice("Jira project mapping saved."); });
            }}>{site ? "Map project: " : "Open site: "}{item.name} ({item.id})</button>
              : item.mimeType === "application/vnd.google-apps.folder" ? <button disabled={busy} onClick={() => { setFolder(item.id); void browse("drive", undefined, site, item.id); }}>Open folder: {item.name}</button>
                : <label><input type="checkbox" checked={selected.includes(item.id)} disabled={busy} onChange={event => setSelected(value => event.target.checked ? [...value, item.id] : value.filter(id => id !== item.id))} />{item.name}</label>}
          </li>)}</ul>
          {next[provider] && <button disabled={busy} onClick={() => void browse(provider, next[provider]!)}>Next {provider === "jira" ? "projects" : "files"}</button>}
          {provider === "drive" && selected.length > 0 && <button disabled={busy || selected.length > 50} onClick={() => void action(async () => {
            await api(`${base}/drive/selection`, { method: "PUT", body: JSON.stringify({ file_ids: selected }) }, session.csrf_token); setNotice("Documents added to the selection. Earlier selections are retained. Sync Drive to import these sources.");
          })}>Save selected documents ({selected.length}/50)</button>}
        </>}
        <h3>Mapped source snapshots</h3>
        {!sources[provider].length && <p>No mapped sources on this page. Connect, select sources, then synchronize.</p>}
        <ul>{sources[provider].map(source => <li key={source.id}><a href={source.source_url} target="_blank" rel="noreferrer">{source.title}</a> · {source.status} · {source.external_id}{source.source_version && ` · source version ${source.source_version}`} {source.document_id && <Link href={`${root}/documents/${source.document_id}`}>Read imported document</Link>}{source.artifact_id && <Link href={`${root}/evidence#traceability`}>Review evidence link</Link>}
          {provider === "drive" && source.selected && canManage && own && <button disabled={busy} onClick={() => void action(async () => {
            await api<Source>(`${base}/drive/selection`, { method: "DELETE", body: JSON.stringify({ file_id: source.external_id }) }, session.csrf_token);
            setNotice("Source removed from new project assignments. Its imported copy and history remain available for audit.");
          })}>Remove from project</button>}
          {provider === "drive" && !source.selected && <small>Not assigned; retained for audit and excluded from new AI retrieval.</small>}
        </li>)}</ul>
        {connection && <div className="pagination"><button disabled={sourcePages[provider] === 1} onClick={() => setSourcePages(value => ({ ...value, [provider]: value[provider] - 1 }))}>Previous {provider} snapshots</button><span>Page {sourcePages[provider]}</span><button disabled={sources[provider].length < 50} onClick={() => setSourcePages(value => ({ ...value, [provider]: value[provider] + 1 }))}>Next {provider} snapshots</button></div>}
      </section>;
    })}
    <section className="panel"><h2>Synchronization history</h2>{!operations.length && <p>No synchronizations yet.</p>}<ul>{operations.map(operation => <li key={operation.id}>{operation.status} · {new Date(operation.created_at).toLocaleString()}{operation.error && <p role="alert">{operation.error}</p>}</li>)}</ul></section>
    <section className="panel"><h2>Review scope &amp; delivery evidence</h2><p>Review imported documents and publish an approved baseline first. This bounded review compares up to 25 Jira issues and 25 approved requirements using the existing analysis and evidence-discovery jobs. Missing evidence is not proof of missing implementation.</p>
      {!baselines.length ? <p>Publish approved requirements before comparing scope with recorded work.</p> : <label>Approved review baseline<select value={baseline} onChange={event => setBaseline(event.target.value)}><option value="">Select baseline</option>{baselines.map(row => <option key={row.id} value={row.id}>Baseline {row.number}</option>)}</select></label>}
      {canReview && <button disabled={busy || !baseline || reviews.some(row => ["queued", "running"].includes(row.status))} onClick={() => void action(async () => {
        await command(`${base}/review`, { baseline_id: baseline }); setNotice("Evidence review queued. Findings remain proposals for human review.");
      })}>Review Scope &amp; Delivery Evidence</button>}
      <ul>{reviews.map(review => <li key={review.id}>Evidence review · {review.status}{review.error && <p role="alert">{review.error}</p>}<Link href={`${root}/ai-inspector`}>Inspect review operations</Link><ul>{reviewReferences(review).map(source => <li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.label}</a></li>)}</ul></li>)}</ul>
      <div className="workflow-actions"><Link href={`${root}/requirements#baselines`}>Review requirements and baselines</Link><Link href={`${root}/delivery-intelligence`}>Review delivery findings</Link><Link href={`${root}/analysis`}>Review potential scope changes</Link><Link href={`${root}/assistant`}>Ask the project assistant</Link></div></section>
  </>;
}
