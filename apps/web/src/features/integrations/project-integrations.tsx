"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";
import { WorkflowGuide } from "@/components/shared/workflow-guide";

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

function sourceStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    synced: "Imported",
    failed: "Import failed",
    queued: "Waiting to import",
    processing: "Importing",
  };
  return labels[status] ?? status.replaceAll("_", " ");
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
    let timer: ReturnType<typeof setTimeout> | undefined;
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
        if ([...jobs, ...reviewJobs].some(operation => operation.status === "queued" || operation.status === "running")) {
          timer = setTimeout(() => void load(), 2500);
        }
      } catch (value) { if (!controller.signal.aborted) setLoadError(message(value)); }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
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
    <div className="page-heading"><div><div className="eyebrow">PROJECT SOURCES</div><h1>Integrations</h1><p>Connect authorized accounts, assign approved Jira or Drive sources to this project, then synchronize and inspect imported records.</p></div></div>
    {canManage && <section className="showcase-onboarding source-onboarding" aria-labelledby="source-onboarding-heading">
      <div className="section-heading"><div><span className="eyebrow">SUPER ADMIN SOURCE SETUP</span><h2 id="source-onboarding-heading">Assign approved sources safely</h2></div><span className="badge">Project-scoped</span></div>
      <ol className="showcase-onboarding-steps compact">
        <li><span>1</span><div><strong>Connect an authorized account</strong><p>Authorize Jira or Google Drive using the sharing consent below.</p></div></li>
        <li><span>2</span><div><strong>Assign project sources</strong><p>Assign one Jira project or browse Drive folders and select specific documents.</p></div></li>
        <li><span>3</span><div><strong>Synchronize assigned sources</strong><p>Only sources assigned to this project are synchronized.</p></div></li>
        <li><span>4</span><div><strong>Inspect imported records</strong><p>Review source records and synchronization results below.</p></div></li>
      </ol>
    </section>}
    {!project && !error && !loadError && <p role="status">Loading integration access…</p>}
    {loadError && <div className="alert" role="alert">{loadError} <button onClick={() => setReload(value => value + 1)}>Reload integration status</button></div>}
    {error && <div className="alert" role="alert">{error} <button onClick={() => setReload(value => value + 1)}>Reload integration status</button></div>}
    {notice && <p role="status">{notice}</p>}
    {project && !canManage && <p className="workflow-notice">Only a workspace Super Admin can connect or disconnect accounts, assign Jira or Drive sources, or configure automatic sync. Project leads and members can manually synchronize assigned sources.</p>}
    <section className="panel"><h2>Source sharing</h2><p>Selected copies are shared with this project’s authorized members. Importing a source does not approve requirements or verify delivery.</p>
      {canManage && <label><input type="checkbox" checked={share} onChange={event => setShare(event.target.checked)} /> I am authorized to share the selected source copies with this project.</label>}
      <details><summary>Access and retention details</summary>
        <p>Drive browsing requires read-only access to existing files and folders. Only documents you select are imported. An operator must configure and verify the OAuth applications before connection.</p>
        <p>Imported copies are retained for audit after disconnection. Disconnected external records are unavailable for new retrieval; approved baselines and saved decisions remain intact.</p>
      </details>
    </section>
    {(["jira", "drive"] as const).map(provider => {
      const connection = connections.find(row => row.provider === provider);
      const connected = connection?.status === "connected";
      const own = !connection || connection.actor_id === session.user.id;
      const canBrowse = canManage && (provider === "jira" || own);
      const canSync = provider === "jira" ? canSyncJira : canSyncDrive;
      const providerReadiness = readiness?.integrations.find(row => row.provider === provider);
      const sourceDescription = provider === "jira" ? "Jira project" : "Drive documents";
      const needsSync = providerReadiness
        ? provider === "jira"
          ? providerReadiness.synced_sources === 0
          : providerReadiness.synced_sources < providerReadiness.selected_sources
        : false;
      const syncInProgress = operations.some(row => ["queued", "running"].includes(row.status));
      const nextStep = !readiness
        ? loadError ? "Source status could not be loaded. Reload integration status to try again." : "Loading source status…"
        : !providerReadiness
          ? "Source status is unavailable. Reload integration status to try again."
          : !connected
            ? canManage
              ? `Next: connect an authorized ${provider === "jira" ? "Jira" : "Google Drive"} account.`
              : `Waiting for a Super Admin to connect an authorized ${provider === "jira" ? "Jira" : "Google Drive"} account.`
            : !providerReadiness.assigned
              ? canManage
                ? `Next: assign ${provider === "jira" ? "one Jira project" : "specific Drive documents"}.`
                : `Waiting for a Super Admin to assign ${provider === "jira" ? "a Jira project" : "Drive documents"}.`
              : syncInProgress
                ? "A project source synchronization is in progress. Results will appear below when it finishes."
                : providerReadiness.failed_sources > 0
                ? `${providerReadiness.failed_sources} assigned source${providerReadiness.failed_sources === 1 ? "" : "s"} failed to import. Review the source records below before synchronizing again.`
                : needsSync
                  ? `Next: synchronize the assigned ${sourceDescription}.`
                  : `${providerReadiness.synced_sources} assigned source${providerReadiness.synced_sources === 1 ? "" : "s"} synchronized. Inspect the source records below.`;
      const hasSyncedCopy = sources[provider].some(record =>
        record.status === "synced" && record.selected && (provider === "jira" ? record.artifact_id : record.document_id),
      );
      return <section className="panel" key={provider} aria-label={provider === "jira" ? "Jira connection" : "Google Drive connection"}>
        <h2>{provider === "jira" ? "Jira Cloud" : "Google Drive"}</h2>
        <p>Status: {connection?.status ?? "not connected"}{connection?.last_sync_at && ` · Last synchronized ${new Date(connection.last_sync_at).toLocaleString()}`}</p>
        <p role="status">{nextStep}</p>
        {connection?.last_error && <p>{connection.last_error}</p>}
        {canManage && <div className="workflow-actions">
          {!connected && <button disabled={busy || !share} onClick={() => void action(async () => {
            const result = await api<components["schemas"]["AuthorizationOut"]>(`${base}/${provider}/authorize`, { method: "POST", body: JSON.stringify({ share_selected_copies_with_project: true }) }, session.csrf_token);
            window.location.assign(result.url);
          })}>Connect {provider === "jira" ? "Jira" : "Google Drive"}</button>}
          {connected && canBrowse && <button disabled={busy} onClick={() => void browse(provider)}>Browse {provider === "jira" ? "Jira projects" : "Drive folders and documents"}</button>}
          {connection && connection.status !== "disconnected" && <button disabled={busy} onClick={() => void action(async () => {
            await api(`${base}/${provider}/disconnect`, { method: "POST" }, session.csrf_token);
            setItems(value => ({ ...value, [provider]: [] })); setNotice("Disconnected. Retained source snapshots remain audit records.");
          })}>Disconnect {provider === "jira" ? "Jira" : "Google Drive"}</button>}
        </div>}
        {connected && canSync && <button disabled={busy || (provider === "jira" && !connection.remote_project_id) || operations.some(row => ["queued", "running"].includes(row.status))} onClick={() => void action(async () => {
          await command(`${base}/${provider}/sync`); setNotice("Synchronization queued. Status updates appear below.");
        })}>Sync {provider === "jira" ? "Jira" : "Drive"}</button>}
        {connected && hasSyncedCopy && (provider === "drive"
            ? <WorkflowGuide title="Next after Drive sync" href={`${root}/documents`} action="Review imported documents" prerequisite="Imports are source material, not approved scope. A lead reviews requirement drafts and publishes the agreed scope.">
              Open each imported document and confirm its text is readable. {canContribute ? "Then create source-backed requirement drafts; AI extraction is optional and requires project consent." : "Then ask a project member to create source-backed requirement drafts; AI extraction requires project consent."}
          </WorkflowGuide>
            : <WorkflowGuide title="Next after Jira sync" href={baselines.length ? `${root}/integrations#integration-review` : `${root}/requirements`} action={baselines.length ? canReview ? "Review delivery evidence" : "View review steps" : canContribute ? "Agree project scope" : "View requirements"} prerequisite="Jira issues are read-only delivery evidence; they do not define or approve the project scope.">
              {baselines.length
                ? canReview ? "A published baseline is available. Select it in the review section below to compare Jira issues with the agreed requirements." : "A published baseline is available. Ask a project lead or Super Admin to select it and run the delivery evidence review."
                : canContribute ? "First create and review requirements, then publish the agreed scope. After that, compare Jira issues with the published baseline." : "Ask a project member to draft requirements and a project lead to review and publish the agreed scope. The team can then compare Jira issues with that baseline."}
          </WorkflowGuide>)}
        {provider === "jira" && connection?.remote_project_id && <p>Assigned Jira project: {connection.remote_project_name} ({connection.remote_project_key})</p>}
        {provider === "jira" && connection && canManage && connected && connection.remote_project_id && <div className="workflow-actions">
          <details>
            <summary>Automatic synchronization settings · {connection.auto_sync_enabled ? "On" : "Off"}</summary>
            <div className="workflow-actions">
              <label><input type="checkbox" checked={autoSyncEnabled} onChange={event => setAutoSyncDraft({ enabled: event.target.checked, interval: syncInterval })} /> Enable automatic Jira synchronization</label>
              <label>Interval in minutes<input type="number" min={5} max={1440} step={1} value={syncInterval} onChange={event => setAutoSyncDraft({ enabled: autoSyncEnabled, interval: Number(event.target.value) })} /></label>
              <button disabled={busy || syncInterval < 5 || syncInterval > 1440 || !Number.isInteger(syncInterval) || !autoSyncDirty} onClick={() => void action(async () => {
                const saved = await api<Connection>(`${base}/jira/auto-sync`, { method: "PUT", body: JSON.stringify({ enabled: autoSyncEnabled, interval_minutes: syncInterval }) }, session.csrf_token);
                setConnections(rows => rows.map(row => row.id === saved.id ? saved : row));
                setAutoSyncDraft(null);
                setNotice(autoSyncEnabled ? `Automatic Jira synchronization enabled every ${syncInterval} minutes.` : "Automatic Jira synchronization disabled.");
              })}>Save automatic sync settings</button>
              <p>Automatic sync is {connection.auto_sync_enabled ? `on (every ${connection.sync_interval_minutes} minutes)` : "off"}{connection.next_auto_sync_at && ` · Next run ${new Date(connection.next_auto_sync_at).toLocaleString()}`}</p>
            </div>
          </details>
        </div>}
        {connected && canBrowse && <>
          {provider === "jira" && site && <button disabled={busy} onClick={() => { setSite(""); void browse("jira", undefined, ""); }}>Choose another Jira site</button>}
          {provider === "drive" && folder && <button disabled={busy} onClick={() => { setFolder(""); void browse("drive", undefined, site, ""); }}>Back to Drive root</button>}
          <ul>{items[provider].map(item => <li key={item.id}>
            {provider === "jira" ? <button disabled={busy} onClick={() => {
              if (!site) { setSite(item.id); void browse("jira", undefined, item.id); }
              else void action(async () => { await api(`${base}/jira/mapping`, { method: "POST", body: JSON.stringify({ site_id: site, project_id: item.id }) }, session.csrf_token); setNotice("Jira project assigned."); });
            }}>{site ? "Assign Jira project: " : "Open site: "}{item.name}</button>
              : item.mimeType === "application/vnd.google-apps.folder" ? <button disabled={busy} onClick={() => { setFolder(item.id); void browse("drive", undefined, site, item.id); }}>Open folder: {item.name}</button>
                : <label><input type="checkbox" checked={selected.includes(item.id)} disabled={busy} onChange={event => setSelected(value => event.target.checked ? [...value, item.id] : value.filter(id => id !== item.id))} />{item.name}</label>}
          </li>)}</ul>
          {next[provider] && <button disabled={busy} onClick={() => void browse(provider, next[provider]!)}>Next {provider === "jira" ? "projects" : "files"}</button>}
          {provider === "drive" && selected.length > 0 && <button disabled={busy || selected.length > 50} onClick={() => void action(async () => {
            await api(`${base}/drive/selection`, { method: "PUT", body: JSON.stringify({ file_ids: selected }) }, session.csrf_token); setNotice("Documents assigned to this project. Earlier assignments are retained. Sync Drive to import these sources.");
          })}>Assign selected documents ({selected.length}/50)</button>}
        </>}
        <h3>Source records</h3>
        {!sources[provider].length && <p>No source records on this page. Assigned sources appear here after synchronization.</p>}
        <ul>{sources[provider].map(source => <li key={source.id}><a href={source.source_url} target="_blank" rel="noreferrer">{source.title}</a> · {sourceStatusLabel(source.status)} · {source.external_id}{source.source_version && ` · source version ${source.source_version}`} {source.document_id && <Link href={`${root}/documents/${source.document_id}`}>Read imported document</Link>}{source.artifact_id && <Link href={`${root}/evidence#traceability`}>Review evidence link</Link>}
          {provider === "drive" && source.selected && canManage && own && <button disabled={busy} onClick={() => void action(async () => {
            await api<Source>(`${base}/drive/selection`, { method: "DELETE", body: JSON.stringify({ file_id: source.external_id }) }, session.csrf_token);
            setNotice("Source removed from new project assignments. Its imported copy and history remain available for audit.");
          })}>Remove from project</button>}
          {provider === "drive" && !source.selected && <small>Not assigned; retained for audit and excluded from new AI retrieval.</small>}
        </li>)}</ul>
        {connection && <div className="pagination"><button disabled={sourcePages[provider] === 1} onClick={() => setSourcePages(value => ({ ...value, [provider]: value[provider] - 1 }))}>Previous {provider} snapshots</button><span>Page {sourcePages[provider]}</span><button disabled={sources[provider].length < 50} onClick={() => setSourcePages(value => ({ ...value, [provider]: value[provider] + 1 }))}>Next {provider} snapshots</button></div>}
      </section>;
    })}
    <details className="panel">
      <summary>Synchronization history ({operations.length})</summary>
      {!operations.length && <p>No synchronizations yet.</p>}
      <ul>{operations.map(operation => <li key={operation.id}>{operation.status.replaceAll("_", " ")} · {new Date(operation.created_at).toLocaleString()}{operation.error && <p role="alert">{operation.error}</p>}</li>)}</ul>
    </details>
    <section className="panel" id="integration-review"><h2>Review scope &amp; delivery evidence</h2><p>Review imported documents and publish an approved baseline first. This bounded review compares up to 25 Jira issues and 25 approved requirements using the existing analysis and evidence-discovery jobs. Missing evidence is not proof of missing implementation.</p>
      {!baselines.length ? <p>Publish approved requirements before comparing scope with recorded work.</p> : <label>Approved review baseline<select value={baseline} onChange={event => setBaseline(event.target.value)}><option value="">Select baseline</option>{baselines.map(row => <option key={row.id} value={row.id}>Baseline {row.number}</option>)}</select></label>}
      {canReview && <button disabled={busy || !baseline || reviews.some(row => ["queued", "running"].includes(row.status))} onClick={() => void action(async () => {
        await command(`${base}/review`, { baseline_id: baseline }); setNotice("Evidence review queued. Findings remain proposals for human review.");
      })}>Review Scope &amp; Delivery Evidence</button>}
      <ul>{reviews.map(review => <li key={review.id}>Evidence review · {review.status}{review.error && <p role="alert">{review.error}</p>}<Link href={`${root}/ai-inspector`}>Inspect review operations</Link><ul>{reviewReferences(review).map(source => <li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.label}</a></li>)}</ul></li>)}</ul>
      <div className="workflow-actions"><Link href={`${root}/requirements#baselines`}>Review requirements and baselines</Link><Link href={`${root}/delivery-intelligence`}>Review evidence assessment</Link><Link href={`${root}/analysis`}>Review potential scope changes</Link><Link href={`${root}/assistant`}>Ask the project assistant</Link></div></section>
  </>;
}
