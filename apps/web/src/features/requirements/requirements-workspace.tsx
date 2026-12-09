"use client";
import Link from "next/link";
import { BaselineSummary } from "./baseline-summary";
import { QuotedPassage } from "@/components/shared/quoted-passage";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";
import { RequirementEvidencePicker } from "./requirement-evidence-picker";
import { RequirementExtraction } from "./requirement-extraction";
import { ProviderObservations } from "@/components/shared/provider-observations";

type Requirement = components["schemas"]["RequirementOut"];
type RequirementVersion = components["schemas"]["RequirementVersionOut"];
type Page = components["schemas"]["RequirementPage"];
type Baseline = components["schemas"]["BaselineOut"];
type QualityHistory = components["schemas"]["RequirementQualityHistoryOut"];
type QualityFinding = components["schemas"]["RequirementQualityFindingOut"];
type QualityRun = components["schemas"]["RequirementQualityRunOut"];

function sourceCitationHref(projectId: string, version: RequirementVersion): string | undefined {
  if (!version.source_document_id || !version.source_version_id || !version.source_span_id) return;
  const query = new URLSearchParams({
    version_id: version.source_version_id,
    span_id: version.source_span_id,
  });
  return `/projects/${projectId}/documents/${version.source_document_id}?${query}#span-${encodeURIComponent(version.source_span_id)}`;
}

export function RequirementsWorkspace({ projectId }: { projectId: string }) {
  const session = useSession();
  const [project, setProject] = useState<Project | null>(null);
  const [requirements, setRequirements] = useState<Page | null>(null);
  const [collectionOpen, setCollectionOpen] = useState(false);
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [page, setPage] = useState(1);
  const [baselinePage, setBaselinePage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<Requirement | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [selected, setSelected] = useState<Record<string, string>>({});
  const [mergeSelected, setMergeSelected] = useState<Record<string, Requirement>>({});
  const [transformAction, setTransformAction] = useState<"split" | "merge" | null>(null);
  const [transformParents, setTransformParents] = useState<Requirement[]>([]);
  const [childIds, setChildIds] = useState([0, 1]);
  const childCount = childIds.length;
  const [qualityHistory, setQualityHistory] = useState<QualityHistory[]>([]);
  const [qualityRunId, setQualityRunId] = useState("");
  const [qualityRun, setQualityRun] = useState<QualityRun | null>(null);
  const [qualityLoading, setQualityLoading] = useState(false);
  const [qualityRetryAllowed, setQualityRetryAllowed] = useState(false);
  const [qualitySelected, setQualitySelected] = useState<Record<string, boolean>>({});
  const command = useRef<{ signature: string; key: string } | null>(null);
  const collectionProjectId = useRef<string | null>(null);
  const base = `/projects/${projectId}`;
  const canWrite = project?.status === "active" && (session.user.is_admin || project.role === "lead" || project.role === "member");
  const canReview = canWrite && (session.user.is_admin || project?.role === "lead");
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      api<Project>(base, { signal: controller.signal }),
      api<Page>(`${base}/requirements?page=${page}`, { signal: controller.signal }),
      api<Baseline[]>(`${base}/baselines?page=${baselinePage}`, { signal: controller.signal }),
    ]).then(([p, r, b]) => {
      setProject(p); setRequirements(r); setBaselines(b);
      if (collectionProjectId.current !== projectId) {
        collectionProjectId.current = projectId;
        setCollectionOpen(r.total === 0);
      }
    })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [base, page, baselinePage, refresh, projectId]);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const history = await api<QualityHistory[]>(`${base}/requirement-quality`, { signal: controller.signal });
        setQualityHistory(history);
        if (!qualityRunId && history[0]) setQualityRunId(history[0].id);
        if (history.some(run => run.status === "queued" || run.status === "running")) {
          timer = setTimeout(load, 2500);
        }
      } catch (e) { if (!controller.signal.aborted) setError(message(e)); }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [base, refresh, qualityRunId]);
  useEffect(() => {
    if (!qualityRunId) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      setQualityLoading(true);
      setQualityRetryAllowed(false);
      try {
        const run = await api<QualityRun>(`${base}/requirement-quality/${qualityRunId}`, { signal: controller.signal });
        setQualityRun(run);
        if (run.status === "failed") {
          const operation = await api<components["schemas"]["OperationOut"]>(`${base}/operations/${run.operation_id}`, { signal: controller.signal });
          setQualityRetryAllowed(operation.status === "failed");
        }
        if (run.status === "queued" || run.status === "running") timer = setTimeout(load, 2500);
      } catch (e) { if (!controller.signal.aborted) setError(message(e)); }
      finally { if (!controller.signal.aborted) setQualityLoading(false); }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [base, qualityRunId, refresh]);

  async function mutate(path: string, body: object, success: string, retryable = false) {
    setBusy(true); setError(""); setNotice("");
    const payload = JSON.stringify(body);
    const signature = path + payload;
    if (command.current?.signature !== signature) command.current = { signature, key: crypto.randomUUID() };
    try {
      await api(path, { method: "POST", body: payload, headers: retryable ? { "Idempotency-Key": command.current.key } : {} }, session.csrf_token);
      command.current = null;
      setNotice(success); setRefresh(n => n + 1);
      return true;
    } catch (e) { setError(message(e)); return false; }
    finally { setBusy(false); }
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      title: String(form.get("title")), content: String(form.get("content")),
      kind: String(form.get("kind") || "functional"),
      acceptance_criteria: String(form.get("acceptance_criteria") || ""),
      source_version_id: String(form.get("source_version_id") || "") || null,
      source_span_id: String(form.get("source_span_id") || "") || null,
      source_quote: String(form.get("source_quote") || "") || null,
      ...(editing ? { expected_version: editing.current_version } : {}),
    };
    if (await mutate(editing ? `${base}/requirements/${editing.id}/versions` : `${base}/requirements`, body, "Draft saved for review.", true)) {
      setShowForm(false); setEditing(null);
    }
  }
  async function saveTransform(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!transformAction) return;
    const form = new FormData(event.currentTarget);
    const children = Array.from({ length: childCount }, (_, index) => {
      const prefix = `child_${index}_`;
      return {
        title: String(form.get(`${prefix}title`) ?? ""),
        content: String(form.get(`${prefix}content`) ?? ""),
        kind: String(form.get(`${prefix}kind`) || "functional"),
        acceptance_criteria: String(form.get(`${prefix}acceptance_criteria`) || ""),
        source_version_id: String(form.get(`${prefix}source_version_id`) || "") || null,
        source_span_id: String(form.get(`${prefix}source_span_id`) || "") || null,
        source_quote: String(form.get(`${prefix}source_quote`) || "") || null,
      };
    });
    const body = {
      action: transformAction,
      parents: transformParents.map(parent => ({
        requirement_id: parent.id,
        expected_version: parent.current_version,
      })),
      children,
    };
    const parentIds = transformParents.map(parent => parent.id);
    if (await mutate(
      `${base}/requirements/transform`,
      body,
      transformAction === "split" ? "Requirement split into source-grounded drafts." : "Requirements merged into a source-grounded draft.",
      true,
    )) {
      setSelected(previous => Object.fromEntries(Object.entries(previous).filter(([id]) => !parentIds.includes(id))));
      setMergeSelected({});
      setTransformAction(null);
      setTransformParents([]);
      setRefresh(n => n + 1);
    }
  }
  async function analyzeQuality() {
    setBusy(true); setError(""); setNotice("");
    const selectedIds = Object.keys(qualitySelected).filter(id => qualitySelected[id]);
    const body = selectedIds.length ? JSON.stringify({ requirement_ids: selectedIds }) : "{}";
    const signature = `${base}/requirement-quality/analyze${body}`;
    if (command.current?.signature !== signature) command.current = { signature, key: crypto.randomUUID() };
    try {
      const operation = await api<{ id: string; result: Record<string, unknown> | null }>(
        `${base}/requirement-quality/analyze`,
        { method: "POST", body, headers: { "Idempotency-Key": command.current.key } },
        session.csrf_token,
      );
      command.current = null;
      const runId = operation.result?.quality_run_id;
      if (typeof runId !== "string") throw new Error("Quality analysis was queued without a run reference.");
      setQualityRunId(runId);
      setNotice("Requirement quality analysis queued.");
      setRefresh(n => n + 1);
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }
  async function reviewQuality(finding: QualityFinding, decision: "accepted" | "dismissed" | "needs_revision") {
    setBusy(true); setError("");
    try {
      await api(
        `${base}/requirement-quality/${qualityRunId}/findings/${finding.id}/review`,
        { method: "POST", body: JSON.stringify({ decision, expected_revision: finding.revision }) },
        session.csrf_token,
      );
      setNotice(`Quality finding ${decision.replace("_", " ")}.`);
      setRefresh(n => n + 1);
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }
  const current = editing?.versions.find(v => v.version_number === editing.current_version);
  const draftCount = requirements?.items.filter(requirement =>
    requirement.status === "active" &&
    requirement.versions.find(version => version.version_number === requirement.current_version)?.status === "draft"
  ).length ?? 0;
  const approvedCount = requirements?.items.filter(requirement =>
    requirement.status === "active" &&
    requirement.versions.find(version => version.version_number === requirement.current_version)?.status === "approved"
  ).length ?? 0;
  const rejectedCount = requirements?.items.filter(requirement =>
    requirement.status === "active" &&
    requirement.versions.find(version => version.version_number === requirement.current_version)?.status === "rejected"
  ).length ?? 0;
  const needsSourceCount = requirements?.items.filter(requirement => {
    const version = requirement.versions.find(row => row.version_number === requirement.current_version);
    return requirement.status === "active" && version?.status === "draft" && !version.source_quote;
  }).length ?? 0;
  const latestBaseline = baselines[0];
  const approvedPendingCount = requirements?.items.filter(requirement => {
    const currentVersion = requirement.versions.find(version => version.version_number === requirement.current_version);
    return requirement.status === "active"
      && currentVersion?.status === "approved"
      && latestBaseline
      && !latestBaseline.items.some(item => item.requirement_version_id === currentVersion.id);
  }).length ?? 0;
  const nextAction = !requirements
    ? { title: "Checking project scope", text: "Loading the requirements and approved scope version.", href: "#requirements-list", label: "View requirements" }
    : requirements.total === 0
      ? { title: canWrite ? "Add the first requirement" : "Waiting for the first requirement", text: "Start from an approved source or enter a clear project obligation manually.", href: "#collect-requirements", label: canWrite ? "Add a requirement" : "View collection options" }
      : draftCount > 0
        ? { title: canReview ? `Review ${draftCount} ${draftCount === 1 ? "draft" : "drafts"}` : "Drafts await lead review", text: needsSourceCount > 0 ? `${needsSourceCount} draft${needsSourceCount === 1 ? " needs" : "s need"} source evidence before approval.` : "Review the wording and source evidence before a lead approves it.", href: "#requirements-list", label: canReview ? "Review drafts" : "View drafts" }
        : approvedCount > 0 && (!latestBaseline || approvedPendingCount > 0)
          ? { title: canReview ? "Publish the agreed scope" : "Waiting for scope approval", text: approvedPendingCount > 0 ? `${approvedPendingCount} approved ${approvedPendingCount === 1 ? "revision is" : "revisions are"} not included in the current scope version.` : "Approved requirements are ready to become the agreed scope.", href: "#publish-scope", label: canReview ? "Select and publish" : "View approved scope" }
          : latestBaseline
            ? { title: "Agreed scope is published", text: `Approved scope version ${latestBaseline.number} is the current saved agreement for this project.`, href: "#baselines", label: "View approved scope" }
            : { title: "Check or add requirements", text: "The project has requirements, but no draft or approved revision is ready for the next step.", href: "#requirements-list", label: "View requirements" };
  return <>
    <div className="page-heading"><div><div className="eyebrow">AGREED SCOPE</div><h1>Agreed scope</h1><p>Use project documents to draft requirements, review their evidence, and publish the agreement.</p></div>
      {canWrite && <button className="primary" disabled={busy} onClick={() => { setEditing(null); setShowForm(true); }}>Create draft</button>}</div>
    {error && <div role="alert" className="alert">{error} <button onClick={() => { setError(""); setRefresh(n => n + 1); }}>Refresh</button></div>}
    {notice && <p role="status" className="success"><span>{notice}</span>{notice === "Approved scope published." && <> Future reviews can compare requests with this saved scope. <Link href={`${base}/analysis`}>Review a change request</Link></>}</p>}
    {!requirements && !error && <p role="status">Loading requirements…</p>}
    {project && <>
      <ol className="scope-workflow-steps" aria-label="Agreed scope workflow">
        <li><span>1</span><div><strong>Project documents</strong><Link href={`${base}/documents`}>Add or inspect sources</Link></div></li>
        <li><span>2</span><div><strong>Requirements</strong><a href="#collect-requirements">Extract or write drafts</a></div></li>
        <li><span>3</span><div><strong>Approved scope</strong><a href={canReview ? "#publish-scope" : "#baselines"}>Review and publish</a></div></li>
      </ol>
      <section className="scope-status-grid" aria-label="Scope status">
        <div><span>Approved scope version</span><strong>{latestBaseline ? `Version ${latestBaseline.number}` : "Not published"}</strong></div>
        <div><span>Awaiting review</span><strong>{draftCount}</strong></div>
        <div><span>Approved</span><strong>{approvedCount}</strong></div>
        <div><span>Rejected</span><strong>{rejectedCount}</strong></div>
      </section>
      <section className="scope-next-action" aria-label="Recommended next action">
        <div><span className="eyebrow">NEXT ACTION</span><h2>{nextAction.title}</h2><p>{nextAction.text}</p></div>
        <a className="workflow-action" href={nextAction.href}>{nextAction.label} →</a>
      </section>
    </>}
    {project && !canWrite && <p className="workflow-notice">You have view-only access here. A member can draft requirements; a lead approves them and publishes an approved scope version. Archived projects must be reactivated before changes.</p>}
    {project && <details className="scope-tool-disclosure" id="collect-requirements" open={collectionOpen} onToggle={event => setCollectionOpen(event.currentTarget.open)}>
      <summary>Collect requirements</summary>
      <div>
        <RequirementExtraction projectId={projectId} canWrite={canWrite} canCancel={canReview} externalAiConsent={project.external_ai_consent === true} onComplete={() => setRefresh(n => n + 1)} />
        {canWrite && <p className="subtle">Or <button className="text-button" type="button" onClick={() => { setEditing(null); setShowForm(true); }}>create a requirement manually</button>.</p>}
        <p className="subtle"><Link href={`${base}/documents`}>View approved project sources</Link></p>
      </div>
    </details>}
    <details className="scope-tool-disclosure" id="quality-checks" open={qualityRunId ? true : undefined}>
      <summary>Specialist tool: requirement quality checks</summary>
    <section className="panel" aria-labelledby="quality-heading">
      <div className="section-heading"><h2 id="quality-heading">Requirement quality</h2>
        <button className="primary" disabled={!canWrite || busy || !requirements?.total || !project?.external_ai_consent}
          onClick={() => void analyzeQuality()}>{busy ? "Queueing…" : Object.values(qualitySelected).some(Boolean) ? `Analyze ${Object.values(qualitySelected).filter(Boolean).length} selected` : "Analyze Requirement Quality"}</button>
      </div>
      <p>AI reviews the current project requirements for ambiguity, missing or non-testable acceptance criteria, duplicates, contradictions, unclear roles, and missing business rules. It creates advisory findings only; it never edits requirements or approved scope versions.</p>
      {canWrite && requirements?.total ? <p className="subtle"><button className="text-button" onClick={() => setQualitySelected({})}>Clear selection</button> — leave all unchecked to analyze every active requirement, or check specific requirements below to analyze a subset.</p> : null}
      {!project?.external_ai_consent && <p className="workflow-notice">Enable external AI processing in project settings before sending requirement context to the configured provider.</p>}
      {qualityLoading && !qualityRun && <p role="status">Loading quality analysis…</p>}
      {!qualityHistory.length && !qualityLoading && <p>No requirement quality analyses yet. Add one or more drafts, then run the analyzer.</p>}
      {qualityHistory.length > 0 && <label>Analysis history
        <select aria-label="Requirement quality analysis history" value={qualityRunId}
          onChange={event => setQualityRunId(event.target.value)}>
          {qualityHistory.map(run => <option key={run.id} value={run.id}>
            {new Date(run.created_at).toLocaleString()} · {run.status} · {run.findings_count} findings · {run.requirements_count ?? "all"} requirements
          </option>)}
        </select>
      </label>}
      {qualityRun && <div className="stack">
        {(qualityRun.status === "queued" || qualityRun.status === "running") && <p role="status">AI analysis is {qualityRun.status}. This page refreshes automatically.</p>}
        {qualityRun.error && <p role="alert" className="alert">{qualityRun.error}</p>}
        {qualityRun.status === "failed" && qualityRetryAllowed && canWrite && project?.external_ai_consent && (
          <button disabled={busy} onClick={async () => {
            setBusy(true); setError("");
            const key = crypto.randomUUID();
            try {
              await api(`${base}/operations/${qualityRun.operation_id}/retry`, { method: "POST", body: "{}", headers: { "Idempotency-Key": key } }, session.csrf_token);
              setRefresh(n => n + 1);
            } catch (e) { setError(message(e)); } finally { setBusy(false); }
          }}>Retry quality analysis</button>
        )}
        <details><summary>Model and input references</summary><p><strong>Model provenance:</strong> {qualityRun.provider} / {qualityRun.model}; {qualityRun.prompt_version}; prompt SHA-256 {qualityRun.prompt_sha256}; input SHA-256 {qualityRun.input_sha256}.</p></details>
        <ProviderObservations result={{ provider: qualityRun.provider, model: qualityRun.model, provider_observations: qualityRun.provider_observations }} />
        <details><summary>Provider execution details</summary><pre>{JSON.stringify(qualityRun.provider_observations, null, 2)}</pre></details>
        {qualityRun.status === "succeeded" && qualityRun.findings.length === 0 && <p>No supported quality findings were returned for this revision set.</p>}
        {qualityRun.findings.map(finding => <article className="panel decision-card" key={finding.id}>
          <div className="section-heading"><h3>{finding.category.replaceAll("_", " ")}</h3>
            <span>{finding.severity} · {finding.review_status.replaceAll("_", " ")}</span></div>
          <h4>What needs improvement</h4><p>{finding.summary}</p>
          <h4>Evidence</h4>
          {finding.citations.map((citation, index) => <blockquote key={`${citation.requirement_version_id}-${index}`}>
            <p><strong>{citation.requirement_code}</strong> · {citation.quote}</p>
            <small>Requirement revision {citation.requirement_version_id}
              {citation.source_version_id && citation.source_span_id ? ` · source ${citation.source_version_id} / span ${citation.source_span_id}` : " · no source passage attached"}
            </small>
          </blockquote>)}
          <h4>Suggested improvement</h4><p>{finding.recommendation}</p>
          {canReview && finding.review_status === "pending" && <div>
            <button disabled={busy} onClick={() => void reviewQuality(finding, "accepted")}>Accept finding</button>{" "}
            <button disabled={busy} onClick={() => void reviewQuality(finding, "needs_revision")}>Request revision</button>{" "}
            <button disabled={busy} onClick={() => void reviewQuality(finding, "dismissed")}>Dismiss finding</button>
          </div>}
        </article>)}
      </div>}
    </section>
    </details>
    {showForm && <section className="panel"><h2>{editing ? `Revise ${editing.code}` : "New requirement draft"}</h2>
      <p>Edits create a new draft revision. Approved scope versions retain their original revisions.</p>
      <form key={editing?.id ?? "new"} onSubmit={save} className="stack">
        <label>Title<input name="title" required maxLength={200} defaultValue={current?.title} /></label>
        <label>Requirement<textarea name="content" required maxLength={10000} defaultValue={current?.content} /></label>
        <label>Requirement type<select name="kind" defaultValue={current?.kind ?? "functional"}>
          <option value="functional">Functional</option>
          <option value="non_functional">Non-functional</option>
        </select></label>
        <label>Acceptance criteria<textarea name="acceptance_criteria" maxLength={1000} defaultValue={current?.acceptance_criteria ?? ""} /></label>
        <RequirementEvidencePicker projectId={projectId} initial={current} />
        <div><button className="primary" disabled={busy} type="submit">{busy ? "Saving…" : "Save draft"}</button> <button type="button" disabled={busy} onClick={() => setShowForm(false)}>Cancel</button></div>
      </form></section>}
    {transformAction && <section className="panel"><h2>{transformAction === "split" ? "Split requirement" : "Merge requirements"}</h2>
      <p>Parent revisions are retained in existing scope versions and marked superseded for future versions. Every new draft must cite an exact source passage.</p>
      <p>Parents: {transformParents.map(parent => parent.code).join(", ")}</p>
      <form className="stack" onSubmit={saveTransform}>
        {childIds.map((childId, index) => {
          const parentVersion = transformParents[0]?.versions.find(version => version.version_number === transformParents[0].current_version);
          return <fieldset key={childId} className="stack"><legend>Child draft {index + 1}</legend>
            <label>Title<input name={`child_${index}_title`} required maxLength={200} /></label>
            <label>Requirement<textarea name={`child_${index}_content`} required maxLength={10000} /></label>
            <label>Requirement type<select name={`child_${index}_kind`} defaultValue="functional">
              <option value="functional">Functional</option>
              <option value="non_functional">Non-functional</option>
            </select></label>
            <label>Acceptance criteria<textarea name={`child_${index}_acceptance_criteria`} maxLength={1000} /></label>
            <RequirementEvidencePicker projectId={projectId} initial={parentVersion} namePrefix={`child_${index}_`} />
            {transformAction === "split" && childCount > 2 && <button type="button" onClick={() => setChildIds(ids => ids.filter(id => id !== childId))}>Remove this child</button>}
          </fieldset>;
        })}
        {transformAction === "split" && <button type="button" disabled={childCount >= 10} onClick={() => setChildIds(ids => ids.length < 10 ? [...ids, Math.max(...ids) + 1] : ids)}>Add another child requirement</button>}
        <div><button className="primary" disabled={busy}>{busy ? "Saving…" : transformAction === "split" ? "Create split drafts" : "Create merged draft"}</button>{" "}
          <button type="button" disabled={busy} onClick={() => { setTransformAction(null); setTransformParents([]); }}>Cancel</button></div>
      </form>
    </section>}
    {requirements?.items.length === 0 && <section className="panel"><h2>What must this project deliver?</h2><p>Start with one testable obligation from your source, such as “Checkout accepts USD payments only.” Choose Create draft, select the supporting passage, and save it for a lead to review. A draft is not agreed scope until it is approved and included in an approved scope version.</p></section>}
    <section className="requirements-list-section" id="requirements-list" aria-labelledby="requirements-list-heading">
      <div className="section-heading"><div><h2 id="requirements-list-heading">Agreed requirements</h2><p className="subtle">{requirements?.total ?? 0} current requirements</p></div></div>
    <div className="stack">{requirements?.items.map(requirement => {
      const currentVersion = requirement.versions.find(version => version.version_number === requirement.current_version);
      const statusLabel = requirement.status === "superseded" ? "Superseded"
        : currentVersion?.status === "draft" ? "Awaiting review"
        : currentVersion?.status === "approved" ? "Approved"
        : currentVersion?.status === "rejected" ? "Rejected"
        : "Active";
      return <section className="panel requirement-card" key={requirement.id}>
      <div className="section-heading"><h2>{requirement.code}</h2><span className={`badge ${statusLabel === "Approved" ? "green" : ""}`}>{statusLabel}</span>{canWrite && requirement.status === "active" && <button disabled={busy} onClick={() => { setEditing(requirement); setShowForm(true); }}>Create revision</button>}</div>
      {canWrite && requirement.status === "active" && project?.external_ai_consent && <label><input type="checkbox" checked={Boolean(qualitySelected[requirement.id])} onChange={event => setQualitySelected(previous => ({ ...previous, [requirement.id]: event.target.checked }))} /> Select for quality analysis</label>}
      {canReview && requirement.status === "active" && <label><input type="checkbox" checked={Boolean(mergeSelected[requirement.id])} onChange={event => setMergeSelected(previous => {
        const next = { ...previous };
        if (event.target.checked) next[requirement.id] = requirement;
        else delete next[requirement.id];
        return next;
      })} /> Select for merge</label>}
      {requirement.versions.map(version => <details key={version.id} open={version.version_number === requirement.current_version}>
        <summary>v{version.version_number} · {version.title} · {version.status}</summary>
        <p>{version.content}</p>
        <p><strong>Type:</strong> {version.kind === "non_functional" ? "Non-functional" : "Functional"}</p>
        {version.acceptance_criteria && <p><strong>Acceptance criteria:</strong> {version.acceptance_criteria}</p>}
        {version.source_quote ? <QuotedPassage text={version.source_quote} sourceHref={sourceCitationHref(projectId, version)} /> : <p>Source evidence is required before approval.</p>}
        {canReview && requirement.status === "active" && version.status === "approved" && <label><input type="checkbox" checked={selected[requirement.id] === version.id} onChange={e => setSelected(previous => { const next = { ...previous }; if (e.target.checked) next[requirement.id] = version.id; else delete next[requirement.id]; return next; })} /> Include this revision in the next approved scope version</label>}
        {canReview && version.status === "draft" && version.version_number === requirement.current_version && <div>
          <button disabled={busy || !version.source_quote} onClick={() => void mutate(`${base}/requirements/${requirement.id}/approve`, { expected_version: version.version_number }, `${requirement.code} approved.`)}>Approve</button>{" "}
          <button disabled={busy} onClick={() => void mutate(`${base}/requirements/${requirement.id}/reject`, { expected_version: version.version_number }, `${requirement.code} rejected.`)}>Reject</button>
        </div>}
      </details>)}
      {canReview && requirement.status === "active" && <button disabled={busy} onClick={() => {
        setTransformAction("split");
        setTransformParents([requirement]);
        setChildIds([0, 1]);
      }}>Split into drafts</button>}
      {(requirement.lineage ?? []).length > 0 && <details><summary>Requirement lineage</summary>{(requirement.lineage ?? []).map(edge => <p key={edge.id}>{edge.action}: {edge.parent_requirement_code} → {edge.child_requirement_code}</p>)}</details>}
    </section>;
    })}</div>
    </section>
    {requirements && <nav aria-label="Requirement pages"><button disabled={page === 1 || busy} onClick={() => setPage(p => p - 1)}>Previous</button> Page {page} <button disabled={page * 25 >= requirements.total || busy} onClick={() => setPage(p => p + 1)}>Next</button></nav>}
    {canReview && <section className="panel" id="publish-scope"><h2>Publish approved scope</h2><p>This saves selected approved requirement revisions as the project’s agreed scope. Later edits create new drafts without changing this version.</p><p>{Object.keys(selected).length} approved revisions selected. Selections persist across pages; only one revision per requirement can be selected.</p>
      <button className="primary" disabled={busy || !Object.keys(selected).length} onClick={async () => { if (await mutate(`${base}/baselines`, { requirement_version_ids: Object.values(selected).sort() }, "Approved scope published.", true)) setSelected({}); }}>Publish approved scope</button>
    </section>}
    {canReview && Object.keys(mergeSelected).length >= 2 && <section className="panel"><h2>Merge selected requirements</h2>
      <p>{Object.values(mergeSelected).map(requirement => requirement.code).join(", ")} will become superseded; their historical scope versions remain unchanged.</p>
      <button disabled={busy} onClick={() => {
        setTransformAction("merge");
        setTransformParents(Object.values(mergeSelected));
        setChildIds([0]);
      }}>Create merged draft</button>{" "}
      <button disabled={busy} onClick={() => setMergeSelected({})}>Clear merge selection</button>
    </section>}
    <section className="panel" id="baselines"><h2>Approved scope versions</h2><p>Each version is a saved agreement. Later requirement edits do not change it, and change requests are compared with the same version.</p><p>{canReview && <a className="text-button" href="#publish-scope">Prepare a new version</a>} <Link className="text-button" href={`${base}/analysis`}>Next: review a change request</Link></p>{baselines.length ? baselines.map(b => <BaselineSummary key={b.id} projectId={projectId} baseline={b} showTechnicalReferences={canReview} />) : <p>No approved scope version yet. A project lead reviews requirements, selects the approved revisions, and publishes them here.</p>}
      <nav aria-label="Baseline pages"><button disabled={baselinePage === 1} onClick={() => setBaselinePage(p => p - 1)}>Previous</button> Page {baselinePage} <button disabled={baselines.length < 25} onClick={() => setBaselinePage(p => p + 1)}>Next</button></nav>
    </section>
  </>;
}
