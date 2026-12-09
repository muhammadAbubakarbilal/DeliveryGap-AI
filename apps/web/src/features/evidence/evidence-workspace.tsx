"use client";
import Link from "next/link";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";
import { ImportsReports } from "./imports-reports";

type Artifact = components["schemas"]["ArtifactOut"];
type Baseline = components["schemas"]["BaselineOut"];
type Trace = components["schemas"]["TraceabilityOut"];
type Overview = components["schemas"]["OverviewOut"];

function localDateTime(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export function EvidenceWorkspace({ projectId }: { projectId: string }) {
  const session = useSession();
  const base = `/projects/${projectId}`;
  const [project, setProject] = useState<Project | null>(null);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [baselineId, setBaselineId] = useState("");
  const [coverage, setCoverage] = useState("all");
  const [matrix, setMatrix] = useState<Trace[]>([]);
  const [matrixScope, setMatrixScope] = useState("");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [selectedLinks, setSelectedLinks] = useState<Record<string, boolean>>({});
  const [page, setPage] = useState(1);
  const [baselinePage, setBaselinePage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [editing, setEditing] = useState<Artifact | null>(null);
  const [kind, setKind] = useState<Artifact["kind"]>("task");
  const [history, setHistory] = useState<Artifact[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const command = useRef<{ signature: string; key: string } | null>(null);
  const canWrite = project?.status === "active" && (session.user.is_admin || project.role === "lead" || project.role === "member");
  const canReview = canWrite && (session.user.is_admin || project?.role === "lead");
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      api<Project>(base, { signal: controller.signal }),
      api<Artifact[]>(`${base}/artifacts?page=${page}`, { signal: controller.signal }),
      api<Baseline[]>(`${base}/baselines?page=${baselinePage}`, { signal: controller.signal }),
    ]).then(([p, a, b]) => { setProject(p); setArtifacts(a); setBaselines(b); })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [base, page, baselinePage, refresh]);
  useEffect(() => {
    if (!baselineId) return;
    const controller = new AbortController();
    Promise.all([
      api<Trace[]>(`${base}/traceability?baseline_id=${baselineId}&coverage=${coverage}`, { signal: controller.signal }),
      api<Overview>(`${base}/overview?baseline_id=${baselineId}`, { signal: controller.signal }),
    ]).then(([rows, summary]) => {
      if (!controller.signal.aborted) { setMatrix(rows); setMatrixScope(`${baselineId}:${coverage}`); setOverview(summary); }
    }).catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [base, baselineId, refresh, coverage]);
  async function mutate(path: string, body: object) {
    const payload = JSON.stringify(body);
    const signature = path + payload;
    if (command.current?.signature !== signature) command.current = { signature, key: crypto.randomUUID() };
    setBusy(true); setError(""); setNotice("");
    try {
      await api(base + path, { method: "POST", body: payload, headers: { "Idempotency-Key": command.current.key } }, session.csrf_token);
      command.current = null; setRefresh(n => n + 1); setNotice("Saved."); return true;
    } catch (e) { setError(message(e)); return false; } finally { setBusy(false); }
  }
  async function saveArtifact(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const executionTime = String(form.get("executed_at") ?? "");
    const body = {
      kind,
      external_id: editing?.external_id ?? form.get("external_id"),
      title: form.get("title"),
      description: form.get("description"),
      status: form.get("status"),
      url: form.get("url") || null,
      executed_at: kind === "test" && executionTime ? new Date(executionTime).toISOString() : null,
      environment: kind === "test" ? String(form.get("environment") || "") || null : null,
      expected_revision: editing?.revision ?? null,
    };
    if (await mutate("/artifacts", body)) {
      setEditing(null);
      setKind("task");
    }
  }
  async function linkArtifact(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = new FormData(event.currentTarget);
    await mutate("/traceability/links", { requirement_version_id: form.get("requirement"), artifact_id: form.get("artifact"), accept: form.get("accept") === "on", expected_artifact_revision: artifacts.find(a => a.id === form.get("artifact"))?.revision });
  }
  const baseline = baselines.find(b => b.id === baselineId);
  const visibleMatrix = matrixScope === `${baselineId}:${coverage}` ? matrix : [];
  const nextAction = !baseline
    ? { title: "Choose the agreed baseline", text: "Select the published scope to see which requirements have supporting delivery evidence.", href: "#delivery-baseline", label: "Choose baseline" }
    : overview?.stale_links
      ? { title: "Review evidence that changed", text: `${overview.stale_links} linked ${overview.stale_links === 1 ? "record has" : "records have"} changed since the link was reviewed.`, href: "#traceability", label: "Review changed evidence" }
      : overview?.missing_current_evidence
        ? { title: "Connect or record missing evidence", text: `${overview.missing_current_evidence} ${overview.missing_current_evidence === 1 ? "requirement has" : "requirements have"} no accepted, unchanged evidence link.`, href: "#traceability", label: "View missing evidence" }
        : overview
          ? { title: "Delivery coverage is complete", text: "Every requirement has accepted evidence that is unchanged. Continue only if scope or delivery records change.", href: "#traceability", label: "View traceability" }
          : { title: "Check delivery coverage", text: "Loading the evidence status for the selected baseline.", href: "#traceability", label: "View traceability" };
  return <>
    <div className="page-heading"><div><div className="eyebrow">DELIVERY REVIEW</div><h1>Delivery evidence</h1><p>Record delivery work and confirm which agreed requirements it supports.</p></div></div>
    {project && <>
      <section className="delivery-status-grid" aria-label="Delivery status">
        <div><span>Approved scope version</span><strong>{baseline ? `Version ${baseline.number}` : "Not selected"}</strong></div>
        <div><span>Accepted current evidence</span><strong>{overview?.accepted_current_evidence ?? "—"}</strong></div>
        <div><span>Missing evidence</span><strong>{overview?.missing_current_evidence ?? "—"}</strong></div>
        <div><span>Changed evidence</span><strong>{overview?.stale_links ?? "—"}</strong></div>
      </section>
      <div id="delivery-baseline" className="delivery-baseline-select">
        <label htmlFor="traceability-baseline">Approved scope version</label>
        <select id="traceability-baseline" value={baselineId} onChange={e => { if (e.target.value !== baselineId) { setOverview(null); setBaselineId(e.target.value); setMatrixScope(""); setSelectedLinks({}); } }}>
          <option value="">Select an approved scope version</option>{baselines.map(b => <option key={b.id} value={b.id}>Version {b.number}</option>)}
        </select>
      </div>
      <section className="delivery-next-action" aria-label="Recommended next action">
        <div><span className="eyebrow">NEXT ACTION</span><h2>{nextAction.title}</h2><p>{nextAction.text}</p></div>
        <a className="workflow-action" href={nextAction.href}>{nextAction.label} →</a>
      </section>
    </>}
    {project && !canWrite && <p className="workflow-notice">You can inspect evidence and download existing reports. Adding evidence requires an active project and contributor access; a lead reviews links.</p>}
    {error && <p role="alert" className="alert">{error} <button onClick={() => { setError(""); setRefresh(n => n + 1); }}>Refresh</button></p>}
    {notice && <p role="status" className="success">{notice}</p>}
    {!project && !error && <p role="status">Loading evidence…</p>}
    <section className="panel" id="traceability"><h2>Requirement traceability</h2><p className="subtle">Follow each approved requirement to its delivery records. Proposed links need lead review; only accepted links with unchanged evidence count as current support. Missing evidence is not proof of missing implementation.</p><p><Link href={`/projects/${projectId}/delivery-intelligence`} className="text-button">Open evidence assessment →</Link> <Link href={`/projects/${projectId}/risks`} className="text-button">Review risks →</Link></p>{!baselineId && <p className="workflow-notice">Select a published baseline above to see its requirements and link evidence. <Link href={`${base}/requirements#baselines`}>No baseline yet? Prepare approved scope.</Link></p>}<label>Evidence coverage<select value={coverage} onChange={e => { setCoverage(e.target.value); setSelectedLinks({}); }}><option value="all">All requirements</option><option value="current">Supported requirements</option><option value="missing">Requirements needing evidence</option><option value="stale">Evidence needing re-review</option></select></label>
      <nav aria-label="Baseline pages"><button disabled={baselinePage === 1} onClick={() => { setBaselinePage(p => p - 1); setOverview(null); setBaselineId(""); setMatrix([]); }}>Previous baselines</button> Page {baselinePage} <button disabled={baselines.length < 25} onClick={() => { setBaselinePage(p => p + 1); setOverview(null); setBaselineId(""); setMatrix([]); }}>Next baselines</button></nav>
      {canWrite && baseline && <form onSubmit={linkArtifact} className="stack">
        <label>Requirement<select name="requirement" required>{baseline.items.map(i => <option key={i.requirement_version_id} value={i.requirement_version_id}>{i.requirement_code}</option>)}</select></label>
        <label>Artifact on current page<select name="artifact" required><option value="">Select artifact</option>{artifacts.map(a => <option key={a.id} value={a.id}>{a.external_id} · {a.title}</option>)}</select></label>
        {canReview && <label className="source-toggle"><input type="checkbox" name="accept" /> Accept this link when saving</label>}
        <button className="primary" disabled={busy}>Link evidence</button>
      </form>}
      {baseline && matrixScope !== `${baselineId}:${coverage}` && !error && <p role="status">Loading evidence for scope version {baseline.number}…</p>}
      {baseline && matrixScope === `${baselineId}:${coverage}` && !matrix.length && <p>No requirements match this coverage filter. Choose All requirements to inspect the full agreement.</p>}
      {baseline && visibleMatrix.map(row => <section key={row.requirement_version_id}><h3>{baseline.items.find(i => i.requirement_version_id === row.requirement_version_id)?.requirement_code}</h3>
        {!row.links.length && <p>No linked evidence recorded.</p>}
        {row.links.map(link => <div key={link.id}><p>{link.artifact_title ?? "Unknown artifact"} · {link.review_status} · inspected revision {link.artifact_revision ?? "unknown"}{link.stale && " · Evidence changed — review again"}</p>
          {canReview && <label><input type="checkbox" checked={selectedLinks[link.id] ?? false} onChange={event => setSelectedLinks(previous => ({ ...previous, [link.id]: event.target.checked }))} /> Select for bulk review</label>}
          {canReview && <div><button disabled={busy} onClick={() => void mutate(`/traceability/links/${link.id}/review`, { review_status: "accepted", expected_revision: link.revision, expected_artifact_revision: link.current_artifact_revision })}>Accept</button> <button disabled={busy} onClick={() => void mutate(`/traceability/links/${link.id}/review`, { review_status: "rejected", expected_revision: link.revision })}>Reject</button></div>}
        </div>)}
      </section>)}
      {canReview && Object.values(selectedLinks).filter(Boolean).length > 0 && <div className="panel">
        <p>{Object.values(selectedLinks).filter(Boolean).length} links selected. Bulk review is limited to 100 links and rejects the entire command if any selected revision has changed.</p>
        <button disabled={busy || Object.values(selectedLinks).filter(Boolean).length > 100} onClick={async () => {
          const chosen = matrix.flatMap(row => row.links).filter(link => selectedLinks[link.id]);
          if (chosen.some(link => typeof link.current_artifact_revision !== "number")) {
            setError("A selected artifact revision is unknown. Refresh the traceability matrix before reviewing.");
            return;
          }
          if (await mutate("/traceability/links/bulk-review", {
            decisions: chosen.map(link => ({
              link_id: link.id,
              expected_revision: link.revision,
              expected_artifact_revision: link.current_artifact_revision,
              review_status: "accepted",
            })),
          })) setSelectedLinks({});
        }}>Accept selected links</button>{" "}
        <button disabled={busy || Object.values(selectedLinks).filter(Boolean).length > 100} onClick={async () => {
          const chosen = matrix.flatMap(row => row.links).filter(link => selectedLinks[link.id]);
          if (chosen.some(link => typeof link.current_artifact_revision !== "number")) {
            setError("A selected artifact revision is unknown. Refresh the traceability matrix before reviewing.");
            return;
          }
          if (await mutate("/traceability/links/bulk-review", {
            decisions: chosen.map(link => ({
              link_id: link.id,
              expected_revision: link.revision,
              expected_artifact_revision: link.current_artifact_revision,
              review_status: "rejected",
            })),
          })) setSelectedLinks({});
        }}>Reject selected links</button>{" "}
        <button disabled={busy} onClick={() => setSelectedLinks({})}>Clear selection</button>
      </div>}
    </section>
    <details className="delivery-tool-disclosure"><summary>Saved evidence library ({artifacts.length} on this page)</summary>
    <section className="panel"><h2>Saved delivery evidence</h2>{artifacts.length ? artifacts.map(a => <details key={a.id}><summary>{a.external_id} · {a.title} · {a.status}</summary><p>{a.description}</p><p>Revision {a.revision}</p>{a.executed_at && <p>Executed {new Date(a.executed_at).toLocaleString()}{a.environment ? ` · ${a.environment}` : ""}</p>}{a.url && <a href={a.url} target="_blank" rel="noopener noreferrer">Open evidence</a>}
      {canWrite && a.provider === "manual" && <button disabled={busy} onClick={() => { setEditing(a); setKind(a.kind); }}>Revise</button>}{a.provider === "csv" && <p>Revise this artifact by previewing and importing an updated CSV.</p>}
      <button onClick={async () => { try { setHistory(await api<Artifact[]>(`${base}/artifacts/${a.id}/history`)); } catch (e) { setError(message(e)); } }}>View recent history</button>
    </details>) : <p>No evidence records on this page. Record a task, test result, or pull request below, or import a CSV in Import delivery evidence. Then link it to a requirement.</p>}
      <nav aria-label="Artifact pages"><button disabled={page === 1} onClick={() => setPage(p => p - 1)}>Previous</button> Page {page} <button disabled={artifacts.length < 25} onClick={() => setPage(p => p + 1)}>Next</button></nav>
      {history.length > 0 && <div><h3>Recent artifact revisions</h3>{history.map(a => <p key={a.revision}>v{a.revision}: {a.title} · {a.status} · {a.description}{a.executed_at && ` · Executed ${new Date(a.executed_at).toLocaleString()}`}{a.environment && ` · ${a.environment}`}</p>)}</div>}
    </section>
    </details>
    {canWrite && <details className="delivery-tool-disclosure"><summary>{editing ? "Revise delivery evidence" : "Record delivery evidence"}</summary>
      <section className="panel"><h2>{editing ? "Revise delivery evidence" : "Record delivery evidence"}</h2><p>An evidence record is a task, test result, or pull request that helps a reviewer assess a requirement. Saving a record does not link or accept it automatically.</p>
      <form key={editing?.id ?? "new"} onSubmit={saveArtifact} className="stack">
        <label>Kind<select name="kind" value={kind} onChange={event => setKind(event.target.value as Artifact["kind"])} disabled={busy || !!editing}><option value="task">Task</option><option value="test">Test</option><option value="pull_request">Pull request</option></select></label>
        <label>External identifier<input placeholder="e.g. TASK-42 or TEST-CHECKOUT" name="external_id" required maxLength={120} defaultValue={editing?.external_id} readOnly={!!editing} /></label>
        <label>Title<input name="title" required maxLength={300} defaultValue={editing?.title} /></label>
        <label>Description<textarea name="description" maxLength={20000} defaultValue={editing?.description} /></label>
        <label>Status or test result<input name="status" required maxLength={32} defaultValue={editing?.status ?? "recorded"} /></label>
        {kind === "test" && <>
          <label>Execution time<input name="executed_at" type="datetime-local" defaultValue={localDateTime(editing?.executed_at)} /></label>
          <label>Test environment<input name="environment" maxLength={200} defaultValue={editing?.environment ?? ""} placeholder="e.g. staging · Chrome 130 · Windows" /></label>
          <p>Execution time is recorded with your local timezone offset.</p>
        </>}
        <label>Evidence URL<input name="url" type="url" defaultValue={editing?.url ?? ""} /></label>
        <div><button className="primary" disabled={busy}>Save artifact</button>{editing && <button type="button" onClick={() => { setEditing(null); setKind("task"); }}>Cancel revision</button>}</div>
      </form></section>
    </details>}
    {project && <ImportsReports projectId={projectId} baselineId={baselineId} baselines={baselines} canWrite={canWrite} externalAiConsent={project.external_ai_consent === true} refreshVersion={refresh} onImported={() => setRefresh(n => n + 1)} />}
  </>;
}
