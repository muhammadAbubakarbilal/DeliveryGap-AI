"use client";
import { ReportContent } from "@/components/shared/information-design";
import { findingLabels, processingLabel, reviewStatusLabel } from "@/lib/utils/workflow-language";

import { useEffect, useRef, useState } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

type Operation = components["schemas"]["OperationOut"];
type Preview = components["schemas"]["PreviewOut"];
type Overview = components["schemas"]["OverviewOut"];
type Run = components["schemas"]["AnalysisOut"];
type ReportHistory = components["schemas"]["ReportHistoryOut"];

export function ImportsReports({ projectId, baselineId, baselines, canWrite, externalAiConsent, onImported, refreshVersion }: {
  projectId: string; baselineId: string; baselines: components["schemas"]["BaselineOut"][]; canWrite: boolean; externalAiConsent: boolean; onImported: () => void; refreshVersion: number;
}) {
  const session = useSession();
  const base = `/projects/${projectId}`;
  const [kind, setKind] = useState<"task" | "test">("task");
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<Preview | null>(null);
  const [partial, setPartial] = useState(false);
  const [operations, setOperations] = useState<Operation[]>([]);
  const [reportHistory, setReportHistory] = useState<ReportHistory[]>([]);
  const [counts, setCounts] = useState<Overview | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [runPages, setRunPages] = useState<Record<string, number>>({});
  const [selectedRunIdsByBaseline, setSelectedRunIdsByBaseline] = useState<Record<string, string[]>>({});
  const [classifications, setClassifications] = useState<string[]>([]);
  const [reviewStatuses, setReviewStatuses] = useState<string[]>([]);
  const runPage = runPages[baselineId] ?? 1;
  const selectedRunIds = selectedRunIdsByBaseline[baselineId] ?? [];
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [activityExpanded, setActivityExpanded] = useState<boolean | null>(null);
  const [importExpanded, setImportExpanded] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState<string | null>(null);
  const command = useRef<{ signature: string; key: string } | null>(null);
  const completed = useRef(new Set<string>());
  const imported = useRef(onImported);
  const activityNeedsAttention = operations.some(operation => ["queued", "running", "failed"].includes(operation.status));
  useEffect(() => { imported.current = onImported; }, [onImported]);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const [rows, reports] = await Promise.all([
          api<Operation[]>(`${base}/operations?page=${page}`, { signal: controller.signal }),
          api<ReportHistory[]>(`${base}/reports?page=1`, { signal: controller.signal }),
        ]);
        setOperations(rows);
        setReportHistory(reports);
        for (const row of rows) {
          if (row.status === "succeeded" && !completed.current.has(row.id)) {
            completed.current.add(row.id);
            if (row.kind === "import") imported.current();
          }
        }
        if (rows.some(r => ["queued", "running"].includes(r.status))) timer = setTimeout(load, 3000);
      } catch (e) { if (!controller.signal.aborted) setError(message(e)); }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [base, page, refresh]);
  useEffect(() => {
    if (!baselineId) return;
    const controller = new AbortController();
    Promise.all([
      api<Overview>(`${base}/overview?baseline_id=${baselineId}`, { signal: controller.signal }),
      api<Run[]>(`${base}/analysis?baseline_id=${baselineId}&page=${runPage}`, { signal: controller.signal }),
    ]).then(([overview, analysisRuns]) => { setCounts(overview); setRuns(analysisRuns); })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [base, baselineId, refresh, operations, refreshVersion, runPage]);
  async function send<T>(path: string, body: object): Promise<T> {
    const signature = path + JSON.stringify(body);
    if (command.current?.signature !== signature) command.current = { signature, key: crypto.randomUUID() };
    const result = await api<T>(base + path, { method: "POST", body: JSON.stringify(body),
      headers: { "Idempotency-Key": command.current.key } }, session.csrf_token);
    command.current = null;
    setRefresh(n => n + 1);
    return result;
  }
  async function action(work: () => Promise<void>) {
    setBusy(true); setError("");
    try { await work(); } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  useEffect(() => { if (window.location.hash === "#reports") document.getElementById("reports")?.scrollIntoView({ block: "start" }); }, []);
  const selectedBaseline = baselines.find(baseline => baseline.id === baselineId);
  return <>
    <details className="delivery-tool-disclosure" id="imports" open={importExpanded} onToggle={event => setImportExpanded(event.currentTarget.open)}><summary>Import delivery evidence (optional)</summary><section className="panel"><h2>Import delivery evidence</h2><p>Bring in task or test records from a CSV. Preview first, fix invalid rows, then confirm the import. Imported links remain proposals until reviewed.</p>
    {error && <p role="alert" className="alert">{error} <button onClick={() => { setError(""); setRefresh(n => n + 1); }}>Retry</button></p>}
    {canWrite && <form className="stack" onSubmit={event => { event.preventDefault(); void action(async () => {
      if (!file || file.size > 1_000_000) throw new Error("Choose a CSV up to 1 MB.");
      const csvText = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      setPreview(await send<Preview>("/imports/preview", { kind, csv_text: csvText, baseline_id: baselineId || null,
        column_mapping: Object.fromEntries(Object.entries(mapping).filter(([, value]) => value.trim()).map(([key, value]) => [key, value.trim()])) }));
      setPartial(false);
    }); }}>
      <label>CSV kind<select value={kind} onChange={e => { setKind(e.target.value as "task" | "test"); setMapping({}); setPreview(null); }}><option value="task">Tasks</option><option value="test">Tests</option></select></label>
      <p>Task headers: external_id,title,description,status. Test headers: test_id,name,result,executed_at. Optional: environment,url,requirement_id. Use timezone-aware timestamps and at most 500 rows. Select an approved scope version above to resolve requirement codes.</p>
      <label>CSV file<input type="file" accept=".csv,text/csv" required onChange={e => { setFile(e.target.files?.[0] ?? null); setPreview(null); }} /></label>
      <p><a href={`/templates/${kind === "task" ? "tasks" : "tests"}.csv`} download>Download {kind} CSV template</a>. Replace sample values with your evidence; clear requirement_id if you are not linking a published requirement.</p>
      <details><summary>Map custom CSV headers</summary><p>Enter the exact header from your file for each field you want to rename. Leave blank to use the standard header. Unsupported extra columns must be removed from the file.</p>
        {(kind === "task" ? ["external_id", "title", "description", "status", "url", "updated_at", "requirement_id", "related_requirement_id"] : ["test_id", "name", "result", "executed_at", "environment", "url", "updated_at", "requirement_id", "related_requirement_id"]).map(field => <label key={field}>CSV header for {field}<input value={mapping[field] ?? ""} maxLength={200} placeholder={field} onChange={e => {setMapping({...mapping, [field]:e.target.value}); setPreview(null);}} /></label>)}
      </details>
      <button className="primary" disabled={busy}>Preview CSV</button>
    </form>}
    {preview && <div><h3>Import preview</h3><p>{preview.rows.filter(row => !(row.errors ?? []).length).length} valid rows; {preview.rows.filter(row => (row.errors ?? []).length).length} rejected rows.</p>
      <div className="table-scroll"><table><thead><tr><th>CSV row</th><th>Normalized artifact</th><th>Validation</th></tr></thead><tbody>{preview.rows.map(row => <tr key={row.number}><td>{row.number}</td><td>{String(row.artifact?.external_id ?? "")} · {String(row.artifact?.title ?? "")}</td><td>{(row.errors ?? []).join("; ") || "Valid — links will be proposals"}</td></tr>)}</tbody></table></div>
      {canWrite && preview.status === "preview" && <><label><input type="checkbox" checked={partial} onChange={e => setPartial(e.target.checked)} /> Import valid rows even if some rows are rejected</label>
        <button disabled={busy} onClick={() => void action(async () => { const result = await send<Operation>(`/imports/${preview.id}/commit`, { accept_partial: partial }); setPreview({ ...preview, ...result }); setActivityExpanded(true); })}>Confirm import</button></>}
    </div>}
    </section></details><section className="panel" id="reports"><h2>Reports</h2><p>Create a saved review snapshot for stakeholders: agreed requirements, finding decisions, and delivery evidence at the time of generation. Later changes do not alter a saved report.</p>
    <p className="subtle">{selectedBaseline ? `Using approved scope version ${selectedBaseline.number}.` : <>Select an approved scope version to prepare a report.</>} <a className="text-button" href="#delivery-baseline">{selectedBaseline ? "Change version" : "Choose version"} →</a></p>
    {error && <p role="alert" className="alert">{error} <button onClick={() => { setError(""); setRefresh(n => n + 1); }}>Refresh report activity</button></p>}
    {!baselineId ? <p className="workflow-notice">{baselines.length ? "Choose an approved scope version above to create a report snapshot." : <>No report can be created until an approved scope version is published. <a className="text-button" href={`${base}/requirements#baselines`}>Prepare approved scope.</a></>} CSV imports and change analysis are optional.</p> : <>
      {counts?.baseline_id === baselineId && <>
        <p>{counts.requirements} requirements · {counts.accepted_current_evidence} with accepted current evidence · {counts.missing_current_evidence} without accepted current evidence · {counts.stale_links} stale links · {counts.pending_findings} pending finding proposals.</p>
        <div className="report-coverage" aria-label="Evidence coverage summary">
          <div className="report-coverage-heading"><span>Accepted current evidence</span><strong>{counts.requirements > 0 ? Math.max(0, Math.min(100, Math.round((counts.accepted_current_evidence / counts.requirements) * 100))) : 0}%</strong></div>
          <div className="report-coverage-track" role="progressbar" aria-label="Requirements with accepted current evidence" aria-valuemin={0} aria-valuemax={100} aria-valuenow={counts.requirements > 0 ? Math.max(0, Math.min(100, Math.round((counts.accepted_current_evidence / counts.requirements) * 100))) : 0}>
            <span style={{ width: `${counts.requirements > 0 ? Math.max(0, Math.min(100, (counts.accepted_current_evidence / counts.requirements) * 100)) : 0}%` }} />
          </div>
          <div className="report-coverage-detail"><span>{counts.accepted_current_evidence} accepted</span><span>{counts.missing_current_evidence} missing</span><span>{counts.stale_links} stale</span></div>
        </div>
      </>}
      <p>By default, your report includes all findings for this baseline, along with requirements and delivery evidence. Optional filters below narrow the findings only.</p>
      {counts?.baseline_id !== baselineId && !error && <p role="status">Loading the review summary for this baseline…</p>}
      <details><summary>Customize report findings (optional)</summary><fieldset className="stack" disabled={counts?.baseline_id !== baselineId}><legend>Filter report findings</legend>
        <p>Leave runs unselected to include all runs for this baseline. Leave a finding filter empty to include every value.</p>
        <div className="table-scroll"><table><caption>Change-request reviews for this scope version</caption><thead><tr><th>Select</th><th>Created</th><th>Analysis type</th><th>Finding proposals</th></tr></thead><tbody>
          {(counts?.baseline_id === baselineId ? runs : []).map(run => <tr key={run.id}><td><label><input type="checkbox" checked={selectedRunIds.includes(run.id)} onChange={event => setSelectedRunIdsByBaseline(previous => {
            const current = previous[baselineId] ?? [];
            return { ...previous, [baselineId]: event.target.checked ? [...new Set([...current, run.id])] : current.filter(id => id !== run.id) };
          })} /> Include review</label></td><td>{new Date(run.created_at).toLocaleString()}</td><td>{run.provider === "fixture" ? "Synthetic demonstration" : run.provider === "manual" ? "Team-recorded" : "AI-assisted"}</td><td>{run.findings.length}</td></tr>)}
          {!runs.length && <tr><td colSpan={4}>No analysis runs for this baseline.</td></tr>}
        </tbody></table></div>
        <nav aria-label="Report run pages"><button type="button" disabled={runPage === 1} onClick={() => setRunPages(previous => ({ ...previous, [baselineId]: runPage - 1 }))}>Previous runs</button> Page {runPage} <button type="button" disabled={runs.length < 25} onClick={() => setRunPages(previous => ({ ...previous, [baselineId]: runPage + 1 }))}>Next runs</button></nav>
        <fieldset><legend>Finding classifications</legend>
          {["IN_SCOPE", "POTENTIAL_SCOPE_ADDITION", "CONFLICT", "AMBIGUOUS", "INSUFFICIENT_EVIDENCE"].map(value => <label key={value}><input type="checkbox" checked={classifications.includes(value)} onChange={event => setClassifications(current => event.target.checked ? [...current, value] : current.filter(item => item !== value))} /> {findingLabels[value] ?? value.replaceAll("_", " ")}</label>)}
        </fieldset>
        <fieldset><legend>Review states</legend>
          {["pending", "confirmed", "dismissed", "clarification_requested"].map(value => <label key={value}><input type="checkbox" checked={reviewStatuses.includes(value)} onChange={event => setReviewStatuses(current => event.target.checked ? [...current, value] : current.filter(item => item !== value))} /> {reviewStatusLabel(value)}</label>)}
        </fieldset>
      </fieldset></details>
        {canWrite && <button className="primary" disabled={busy || counts?.baseline_id !== baselineId} onClick={() => void action(async () => {
          await send("/reports", {
            baseline_id: baselineId,
            run_ids: selectedRunIds.length ? selectedRunIds : null,
            classifications,
            review_statuses: reviewStatuses,
          });
        })}>Generate executive report</button>}
    </>}
        <h3>Saved report history</h3>
        {!reportHistory.length && <p>No report revisions saved yet.</p>}
        {reportHistory.map(saved => <article className="panel" id={`report-${saved.id}`} key={saved.id}>
          <div className="section-heading"><h4>Revision {saved.revision} · Approved scope version {saved.baseline_number}</h4>
            <span>{saved.generation_mode === "llm" ? "AI-generated" : "Rule-based (no AI)"}</span></div>
          <p>Saved {new Date(saved.generated_at).toLocaleString()}</p>
          {saved.warning && <p role="status" className="workflow-notice">{saved.warning}</p>}
          <details><summary>Generation details</summary>
            <p>Method: {saved.generation_mode === "llm" ? "AI-generated" : "Rule-based summary without AI"}.</p>
            {saved.provider && saved.model && <p>AI provider and model: {saved.provider} / {saved.model}.</p>}
          </details>
          <button onClick={() => void action(async () => {
            const response = await fetch(`/api/v1${base}/reports/${saved.id}/download?format=md`, { cache: "no-store", credentials: "same-origin" });
            if (!response.ok) throw new Error("Report unavailable. Sign in again if your session expired.");
            setReport(await response.text());
          })}>Preview revision {saved.revision}</button>{" "}
          <a href={`/api/v1${base}/reports/${saved.id}/download?format=md`}>Download Markdown</a>{" · "}
          <a href={`/api/v1${base}/reports/${saved.id}/download?format=csv`}>Download CSV</a>
        </article>)}
        {!externalAiConsent && baselineId && <p className="workflow-notice">External AI consent is off. Generated reports will use an explicitly labeled deterministic executive summary with no AI recommendations.</p>}
        <details className="delivery-tool-disclosure" open={activityExpanded ?? activityNeedsAttention} onToggle={event => setActivityExpanded(event.currentTarget.open)}><summary>Import and report activity ({operations.length})</summary><section className="panel">
    {!operations.length && <p>No imports or reports on this page.</p>}
    {operations.map(op => {
      const reportId = typeof op.result?.report_id === "string" ? op.result.report_id : null;
      const snapshotIsSaved = reportId !== null && reportHistory.some(saved => saved.id === reportId);
      return <div key={op.id}><p>{op.kind === "report" ? "Review report" : op.kind === "import" ? "Evidence import" : op.kind === "analysis" ? "Change analysis" : "Requirement extraction"} · {processingLabel(op.status)} · {new Date(op.created_at).toLocaleString()}</p>
      {op.status === "queued" && <p role="status">Queued for the background worker. This page updates automatically.</p>}
      {op.error && <p role="alert">{op.error}</p>}
      {op.kind === "import" && <button onClick={() => { setImportExpanded(true); void action(async () => setPreview(await api<Preview>(`${base}/operations/${op.id}`))); }}>Inspect import</button>}
      {op.result && op.kind === "import" && <p>Accepted: {String(op.result.accepted)}; rejected: {String(op.result.rejected)}; changed: {String(op.result.changed)}; unchanged: {String(op.result.unchanged)}.</p>}
      {reportId && snapshotIsSaved && <p><a className="text-button" href={`#report-${reportId}`}>View saved snapshot</a></p>}
      {reportId && !snapshotIsSaved && <div>
        <button onClick={() => void action(async () => { const response = await fetch(`/api/v1${base}/reports/${reportId}/download?format=md`, { cache: "no-store", credentials: "same-origin" }); if (!response.ok) throw new Error("Report unavailable. Sign in again if your session expired."); setReport(await response.text()); })}>Preview snapshot</button>{" "}
        <a href={`/api/v1${base}/reports/${reportId}/download?format=md`}>Download Markdown</a>{" · "}
        <a href={`/api/v1${base}/reports/${reportId}/download?format=csv`}>Download CSV</a>
      </div>}
    </div>;
    })}
    <nav aria-label="Import and report pages"><button disabled={page === 1} onClick={() => setPage(p => p - 1)}>Previous jobs</button> Page {page} <button disabled={operations.length < 25} onClick={() => setPage(p => p + 1)}>Next jobs</button></nav>
    </section></details>
    {report && <details open><summary>Frozen report preview</summary><ReportContent text={report} /><details><summary>Original report text</summary><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{report}</pre></details></details>}
  </section></>;
}
