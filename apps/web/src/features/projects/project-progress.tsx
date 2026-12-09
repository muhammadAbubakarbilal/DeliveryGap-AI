"use client";

import Link from "next/link";
import { processingLabel } from "@/lib/utils/workflow-language";
import { useEffect, useState } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";

type Schemas = components["schemas"];
type Readiness = Schemas["ProjectReadiness"];
type Connection = Schemas["ConnectionOut"];
type ProgressData = {
  readiness: Readiness;
  baseline?: Schemas["BaselineOut"];
  overview: Schemas["OverviewOut"] | null;
  analyses: Schemas["AnalysisOut"][];
  analysisDetailsError: string;
  risks: Schemas["RiskOut"][];
  reports: Schemas["OperationOut"][];
  connections: Connection[];
  sourceDetailsError: string;
};
type StageStatus = "Done" | "Processing" | "Awaiting review" | "Needs attention" | "Ready to publish" | "Draft" | "When needed";
type WorkflowStep = { label: string; status: StageStatus; href: string; note: string };
type NextAction = { title: string; text: string; path: string; action: string; owner: string };

const operationLabels: Record<string, string> = {
  analysis: "Change analysis",
  assistant: "Project assistant",
  delivery_intelligence: "Delivery review",
  evidence_discovery: "Evidence discovery",
  extraction: "Requirement extraction",
  integration_review: "Integration review",
  integration_sync: "Source synchronization",
  report: "Handover report",
  requirement_quality: "Requirement quality review",
};

function operationHref(kind: string) {
  if (kind === "integration_sync" || kind === "integration_review") return "integrations";
  if (kind === "extraction" || kind === "requirement_quality") return "requirements";
  if (kind === "analysis") return "analysis";
  if (kind === "assistant") return "assistant";
  if (kind === "delivery_intelligence") return "delivery-intelligence";
  if (kind === "evidence_discovery" || kind === "report") return "evidence";
  return "ai-inspector";
}

function statusClass(status: StageStatus) {
  return status === "Done" ? "workflow-status is-done"
    : status === "Needs attention" || status === "Awaiting review" ? "workflow-status needs-attention"
    : status === "Ready to publish" ? "workflow-status is-ready"
    : "workflow-status";
}

export function ProjectProgress({ projectId, projectStatus, readOnly, isSuperAdmin, canReview }: { projectId: string; projectStatus: Project["status"]; readOnly: boolean; isSuperAdmin: boolean; canReview: boolean }) {
  const [data, setData] = useState<ProgressData | null>(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const base = `/projects/${projectId}`;
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const options = { signal: controller.signal };
        // Fire all independent fetches simultaneously.
        const readinessP = api<Readiness>(`${base}/readiness`, options);
        const baselinesP = api<Schemas["BaselineOut"][]>(`${base}/baselines`, options);
        const reportsP = api<Schemas["OperationOut"][]>(`${base}/operations?kind=report`, options);
        const analysisDetailsP = api<Schemas["AnalysisOut"][]>(`${base}/analysis?page=1`, options)
          .then(analyses => ({ analyses, error: "" }))
          .catch(error => ({ analyses: [] as Schemas["AnalysisOut"][], error: message(error) }));
        const connectionsP = api<Connection[]>(`${base}/integrations`, options)
          .then(connections => ({ connections, error: "" }))
          .catch(error => ({ connections: [] as Connection[], error: message(error) }));
        const independentReadsP = Promise.allSettled([readinessP, reportsP]);

        // Wait only for baselines (usually fast) to get the baseline ID, then
        // immediately start overview + risks without waiting for readiness/reports.
        const baselines = await baselinesP;
        const baseline = baselines[0];
        const overviewP = baseline
          ? api<Schemas["OverviewOut"]>(`${base}/overview?baseline_id=${baseline.id}`, options)
          : Promise.resolve(null as Schemas["OverviewOut"] | null);
        const risksP = baseline
          ? api<Schemas["RiskOut"][]>(`${base}/risks?baseline_id=${baseline.id}`, options)
          : Promise.resolve([] as Schemas["RiskOut"][]);

        // Collect everything — overview/risks started before readiness settled.
        const [independentReads, connectionDetails, overview, risks, analysisDetails] = await Promise.all([
          independentReadsP,
          connectionsP,
          overviewP,
          risksP,
          analysisDetailsP,
        ]);
        const [readinessResult, reportsResult] = independentReads;
        if (readinessResult.status === "rejected") throw readinessResult.reason;
        if (reportsResult.status === "rejected") throw reportsResult.reason;
        const readiness = readinessResult.value;
        if (!controller.signal.aborted) {
          setData({
            readiness,
            baseline,
            overview,
            analyses: analysisDetails.analyses,
            analysisDetailsError: analysisDetails.error,
            risks,
            reports: reportsResult.value,
            connections: connectionDetails.connections,
            sourceDetailsError: connectionDetails.error,
          });
        }
      } catch (e) {
        if (!controller.signal.aborted) setError(message(e));
      }
    }
    void load();
    return () => controller.abort();
  }, [base, refresh]);
  if (error) return <section className="panel" role="alert">Project progress could not be loaded. {error} <button onClick={() => { setError(""); setData(null); setRefresh(n => n + 1); }}>Retry progress</button></section>;
  if (!data) return <section className="panel" role="status">Checking your project progress…</section>;

  const { readiness } = data;
  const approvedRequirements = readiness.approved_requirements;
  const drafts = readiness.draft_requirements;
  const rejected = readiness.rejected_requirements;
  const assignedIntegrations = readiness.integrations.filter(integration => integration.assigned);
  const integrationNeedsAttention = readiness.integrations.some(integration =>
    (integration.status !== "connected" && Boolean(integration.assigned || integration.selected_sources || integration.last_sync_at))
      || integration.failed_sources > 0 || Boolean(integration.last_error),
  );
  const sourceNeedsAttention = readiness.attention_documents > 0 || integrationNeedsAttention;
  const sourceInProgress = readiness.processing_documents > 0 || readiness.active_syncs > 0
    || assignedIntegrations.some(integration =>
      integration.status === "connected"
      && (integration.synced_sources === 0 || integration.synced_sources < integration.selected_sources),
    );
  const assignedSourcesReady = assignedIntegrations.length > 0 && assignedIntegrations.every(
    integration => integration.status === "connected"
      && integration.synced_sources > 0
      && integration.synced_sources >= integration.selected_sources
      && Boolean(integration.last_sync_at),
  );
  const sourcesStatus: StageStatus = sourceNeedsAttention ? "Needs attention"
    : readiness.document_count === 0 && !assignedIntegrations.length ? "Draft"
    : sourceInProgress ? "Processing"
    : readiness.document_count > 0 && readiness.ready_documents === readiness.document_count ? "Done"
    : assignedSourcesReady ? "Done"
    : readiness.document_count > 0 ? "Needs attention"
    : "Processing";
  const requirementsStatus: StageStatus = !readiness.requirement_count ? "Draft"
    : rejected > 0 ? "Needs attention"
    : drafts > 0 ? "Awaiting review"
    : "Done";
  const approvedForBaseline = approvedRequirements > 0;
  const baselineStatus: StageStatus = data.baseline ? "Done"
    : approvedForBaseline ? "Ready to publish"
    : rejected > 0 ? "Needs attention"
    : drafts > 0 ? "Awaiting review"
    : "Draft";
  const latestReport = [...data.reports].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
  const reportStatus: StageStatus = !latestReport ? "Draft"
    : latestReport.status === "succeeded" ? "Done"
    : ["queued", "running"].includes(latestReport.status) ? "Processing"
    : "Needs attention";
  const overview = data.overview;
  const evidenceStatus: StageStatus = !data.baseline ? "Draft"
    : !overview ? "Processing"
    : overview.missing_current_evidence === 0 && overview.stale_links === 0 ? "Done"
    : overview.accepted_current_evidence > 0 ? "Processing"
    : "Draft";

  const steps: WorkflowStep[] = [
    {
      label: "Add and check sources",
      status: sourcesStatus,
      href: "documents",
      note: !readiness.document_count && !assignedIntegrations.length ? "Add the agreed brief or have a Super Admin assign external project sources."
        : sourceNeedsAttention ? "At least one source needs attention before it can support requirements."
        : sourceInProgress ? "Some sources are still being processed."
        : readiness.document_count ? `${readiness.ready_documents} project documents are readable. Check source permissions before extraction.`
        : "External sources are assigned; synchronize them or add a project-owned brief.",
    },
    {
      label: "Review requirements",
      status: requirementsStatus,
      href: "requirements",
      note: !readiness.requirement_count ? "Create source-backed requirements from your project material."
        : rejected > 0 ? `${rejected} current ${rejected === 1 ? "requirement needs" : "requirements need"} revision.`
        : drafts > 0 ? `${drafts} ${drafts === 1 ? "draft needs" : "drafts need"} a lead's review.`
        : `${approvedRequirements} current ${approvedRequirements === 1 ? "requirement is" : "requirements are"} approved.`,
    },
    {
      label: "Publish the agreed scope",
      status: baselineStatus,
      href: "requirements#baselines",
      note: data.baseline ? `Approved scope version ${data.baseline.number} is the reference for reviews.`
        : approvedForBaseline ? "A lead can publish selected approved revisions; other drafts can remain under review."
        : "A project lead publishes approved requirement revisions as the scope reference.",
    },
    {
      label: "Review delivery evidence",
      status: evidenceStatus,
      href: "evidence#traceability",
      note: !data.baseline ? "Available after the agreed scope is published."
        : !overview ? "Evidence coverage could not be calculated yet."
        : overview.missing_current_evidence > 0 || overview.stale_links > 0
          ? `${overview.missing_current_evidence} requirements need accepted current evidence; ${overview.stale_links} links changed. Investigate with the team.`
          : `Accepted current evidence covers ${overview.accepted_current_evidence} of ${overview.requirements} requirements.`,
    },
    {
      label: "Prepare a handover report",
      status: reportStatus,
      href: "evidence#reports",
      note: !data.baseline ? "Available after the agreed scope is published."
        : reportStatus === "Done" ? "The latest report is ready to share."
        : latestReport?.status === "cancelled" ? "The latest report was cancelled. Open reports to create a new snapshot."
        : latestReport?.status === "failed" ? "The latest report failed. Open reports to inspect it or create a new snapshot."
        : latestReport ? `Report ${processingLabel(latestReport.status).toLowerCase()}.`
        : "Create a saved snapshot of the current scope, decisions, and evidence.",
    },
  ];

  const next: NextAction = integrationNeedsAttention
    ? { title: "Check an external source connection", text: "A connected source needs attention before its assigned records can support new reviews.", path: "integrations", action: "Check integrations", owner: "Super Admin" }
    : readiness.attention_documents > 0
    ? { title: "Check a source that needs attention", text: "Open the source list to retry processing or add a readable copy.", path: "documents", action: "Check sources", owner: readOnly ? "Project member or lead" : "You or a project member" }
    : !readiness.document_count && !assignedIntegrations.length
      ? readOnly
        ? { title: "Waiting for a project member to add sources", text: "A project member can upload the agreed brief. External source connections are managed separately.", path: "documents", action: "View sources", owner: "Project member or lead" }
        : { title: "Add your project brief", text: "Upload the agreed brief or enter its text. External source connections can be configured later.", path: "documents", action: "Add a project document", owner: "You or a project member" }
      : readiness.active_syncs > 0
        ? { title: "Assigned sources are synchronizing", text: "The current sync is in progress. Imported records will remain read-only and will not approve scope or confirm delivery.", path: "integrations", action: "View sync status", owner: "Project team" }
      : assignedIntegrations.some(integration =>
        integration.status === "connected"
        && (
          !integration.last_sync_at
          || integration.synced_sources === 0
          || integration.synced_sources < integration.selected_sources
        ),
      )
        ? { title: "Synchronize assigned project sources", text: "The external source is assigned but has not been synchronized yet. Syncing imports read-only copies for project review.", path: "integrations", action: readOnly ? "View source status" : "Sync assigned sources", owner: readOnly ? "Project lead or member" : "You or a project member" }
      : data.baseline && overview && overview.pending_findings > 0
        ? { title: canReview ? "Review proposed changes" : "Inspect proposed changes", text: `${overview.pending_findings} proposals await a lead's decision. Compare each with its source; newer drafts do not change the published baseline.`, path: "analysis#findings", action: canReview ? "Review proposals" : "View proposals", owner: canReview ? "You (project lead)" : "Project lead" }
      : readiness.workspace.attention.some(item => item.kind === "Recovery approval")
        ? { title: canReview ? "Review recovery proposal" : "Awaiting recovery approval", text: "A saved recovery draft is ready for a lead's review. Approval and execution remain separate actions.", path: "recovery", action: canReview ? "Review recovery proposal" : "View recovery proposal", owner: canReview ? "You (project lead)" : "Project lead" }
      : !data.baseline && approvedForBaseline
        ? { title: canReview ? "Publish the agreed scope" : "Awaiting baseline publication", text: canReview ? "Choose the approved requirement revisions that the team has agreed to deliver. Other drafts can remain under review." : "A project lead or Super Admin must select approved revisions and publish the baseline. You can inspect the requirements while awaiting approval.", path: "requirements#baselines", action: canReview ? "Prepare the scope" : "View approved requirements", owner: canReview ? "You (project lead)" : "Project lead or Super Admin" }
      : !readiness.document_count && !data.baseline
      ? { title: "Add your project brief", text: "Upload the agreed scope or paste its text. This becomes the source for your requirements.", path: "documents", action: "Add first source", owner: readOnly ? "Project member or lead" : "You or a project member" }
      : sourcesStatus === "Processing"
        ? { title: "Sources are being prepared", text: "Once processing finishes, use the readable source passages to create requirements.", path: "documents", action: "Check sources", owner: "Project team" }
        : !data.baseline && (requirementsStatus === "Needs attention" || requirementsStatus === "Awaiting review" || requirementsStatus === "Draft")
          ? { title: readiness.requirement_count ? "Review requirement drafts" : "Create requirements from your sources", text: readiness.requirement_count ? "Resolve drafts and revisions before publishing the agreed scope." : "Create source-backed requirements, then ask a project lead to review them.", path: "requirements", action: readiness.requirement_count ? "Review requirements" : "Create requirements", owner: readiness.requirement_count && !canReview ? "Project lead" : "You or a project member" }
          : evidenceStatus !== "Done"
                ? { title: "Check delivery evidence", text: "Review what has been linked to the agreed scope. Gaps are a prompt to investigate, not proof that work is missing.", path: "evidence#traceability", action: "Review evidence", owner: readOnly ? "Project member or lead" : "You or a project member" }
                : reportStatus !== "Done"
                  ? { title: "Prepare a handover snapshot", text: "Save the current scope, decisions, and evidence in a report for your team.", path: "evidence#reports", action: "Prepare report", owner: readOnly ? "Project member or lead" : "You or a project member" }
                  : { title: "Your latest review snapshot is ready", text: "Return here when scope changes or new delivery evidence is available.", path: "evidence#reports", action: "View reports", owner: "Project team" };

  const remaining = steps.filter(step => step.status !== "Done");
  const nextPath = `${base}/${next.path}`.split("#")[0];
  const attention = readiness.workspace.attention
    .filter(item => item.href.split("#")[0] !== nextPath)
    .slice(0, 5);
  const failures = readiness.failed_operations.slice(0, 5);
  const activity = readiness.workspace.activity.slice(0, 5);
  const failedExternalSources = readiness.integrations.reduce((total, integration) => total + integration.failed_sources, 0);
  const nextCoversSourceIssues = next.path === "integrations" || next.path === "documents";
  const lifecycleLabel = projectStatus === "completed" ? "Completed" : projectStatus === "archived" ? "Archived" : "Active";
  const lifecycleExplanation = projectStatus === "active"
    ? "The project is open for updates. Delivery signals below explain review work; they are not a health score."
    : "Project records are read-only while this project is completed or archived.";
  const openRisks = data.risks.filter(risk => risk.status === "open");
  const evidenceTotal = overview?.requirements ?? 0;
  const evidenceAccepted = overview?.accepted_current_evidence ?? 0;
  const evidencePercent = evidenceTotal > 0
    ? Math.max(0, Math.min(100, Math.round((evidenceAccepted / evidenceTotal) * 100)))
    : 0;
  const openRiskCount = openRisks.length;
  const criticalOpenRisks = openRisks.filter(risk => risk.severity === "critical").length;
  const highOpenRisks = openRisks.filter(risk => risk.severity === "high").length;
  const mediumOpenRisks = openRisks.filter(risk => risk.severity === "medium").length;
  const lowOpenRisks = openRiskCount - criticalOpenRisks - highOpenRisks - mediumOpenRisks;
  return <section className="project-progress" aria-label="Project progress">
    <p className="subtle"><strong>Project status: {lifecycleLabel}.</strong> {lifecycleExplanation}</p>
    <div className="project-context" aria-label="Project team">
      <span>Project lead: {readiness.lead_name ?? "Not assigned"}</span>
      <span>{readiness.team_size} {readiness.team_size === 1 ? "team member" : "team members"}</span>
    </div>
    <div className="next-action">
      <div>
        <span className="eyebrow">{readOnly ? "TEAM'S NEXT STEP" : "RECOMMENDED NEXT STEP"}</span>
        <h2>{next.title}</h2><p>{next.text}</p>
        <p><strong>Next step owner:</strong> {next.owner}</p>
        {readOnly && <small>You can inspect this work. A project lead or Super Admin must approve changes.</small>}
      </div>
      <Link className="workflow-action" href={`${base}/${next.path}`}>{readOnly ? "View next step" : next.action} →</Link>
    </div>
    {(attention.length > 0 || failures.length > 0 || latestReport?.status === "cancelled" || latestReport?.status === "failed" || (sourceNeedsAttention && !nextCoversSourceIssues)) && <section className="panel" aria-labelledby="current-attention-heading">
      <h2 id="current-attention-heading">Pending decisions and attention</h2>
      {attention.length > 0 && <ul>{attention.map(item => <li key={`${item.kind}-${item.id}`}><span>{item.kind}: {item.title}</span> · {item.status} · <Link href={item.href}>Open review</Link></li>)}</ul>}
      {latestReport?.status === "cancelled" && <p>The latest report was cancelled. Open reports to create a new snapshot.</p>}
      {latestReport?.status === "failed" && <p><strong>Report update:</strong> The latest report failed. Open reports to inspect it or create a new snapshot.</p>}
      {sourceNeedsAttention && !nextCoversSourceIssues && <ul>
        {readiness.attention_documents > 0 && <li>{readiness.attention_documents} source {readiness.attention_documents === 1 ? "document needs" : "documents need"} attention · <Link href={`${base}/documents`}>Check sources</Link></li>}
        {(integrationNeedsAttention || failedExternalSources > 0) && <li>
          {failedExternalSources > 0 ? `${failedExternalSources} assigned external ${failedExternalSources === 1 ? "source needs" : "sources need"} attention` : "An assigned source connection needs attention"}
          {" · "}<Link href={`${base}/integrations`}>Check connections</Link>
        </li>}
      </ul>}
      {failures.length > 0 && <ul>{failures.map(operation => <li key={operation.id}>
        {operationLabels[operation.kind] ?? "Project operation"} failed · {new Date(operation.created_at).toLocaleString()} · <Link href={`${base}/${operationHref(operation.kind)}`}>Inspect and retry</Link>
      </li>)}</ul>}
    </section>}
    <div className="project-health-grid" aria-label="Project status summary">
      <Link href={`${base}/requirements#baselines`}>
        <span className="project-health-label">Agreed scope</span>
        <strong>{data.baseline ? `Approved · Version ${data.baseline.number}` : "Not confirmed yet"}</strong>
        <small>{data.baseline ? `${data.baseline.items.length} approved requirements` : `${approvedRequirements} requirements ready to review`}</small>
      </Link>
      <Link href={`${base}/evidence#traceability`}>
        <span className="project-health-label">Delivery evidence</span>
        <strong>{overview ? `${overview.accepted_current_evidence} of ${overview.requirements} confirmed` : "Waiting for agreed scope"}</strong>
        <small>{overview ? `${overview.missing_current_evidence} requirements need evidence review; gaps are not proof that work is missing` : "Evidence coverage appears after scope confirmation"}</small>
        {overview && <div className="coverage-progress" role="progressbar" aria-label="Accepted current evidence coverage" aria-valuemin={0} aria-valuemax={100} aria-valuenow={evidencePercent}>
          <span style={{ width: `${evidencePercent}%` }} />
        </div>}
      </Link>
      <Link href={`${base}/analysis#findings`}>
        <span className="project-health-label">Change requests</span>
        <strong>{overview ? `${overview.pending_findings} awaiting review` : "Available after scope is confirmed"}</strong>
        <small>{overview?.pending_findings ? "Proposals need a decision; they do not change the agreed scope." : overview ? "No proposals are waiting for review." : "Compare requests with the agreed scope after publication."}</small>
      </Link>
    </div>
    <section className="panel recent-change-requests" aria-labelledby="recent-change-requests-heading">
      <div className="section-heading">
        <div><h2 id="recent-change-requests-heading">Recent change requests</h2><p className="subtle">Original requests and their current review state.</p></div>
        <Link href={`${base}/analysis`}>Open change requests →</Link>
      </div>
      {data.analysisDetailsError && <p role="status">Recent change requests could not be loaded: {data.analysisDetailsError}</p>}
      {!data.analysisDetailsError && !data.analyses.length && <p>No change requests have been recorded yet. <Link href={`${base}/analysis`}>Create the first request</Link>.</p>}
      {data.analyses.slice(0, 3).map(run => {
        const pending = run.findings.filter(finding => finding.review_status === "pending").length;
        const status = pending
          ? `${pending} awaiting review`
          : run.outcome === "partial"
            ? "Partially completed"
            : run.outcome === "no_actionable_requests"
              ? "No changes proposed"
              : run.findings.length
                ? "Reviewed"
                : "Analysis saved";
        const label = run.provider === "fixture" ? "Synthetic demonstration data"
          : run.provider === "manual" ? "Team-recorded proposal"
          : "AI-assisted analysis";
        const request = run.input_text?.trim() || "Request text unavailable";
        return <article className="recent-change-request" key={run.id}>
          <div><strong>{request.length > 180 ? `${request.slice(0, 177)}…` : request}</strong>
            <p>{label} · {new Date(run.created_at).toLocaleString()} · {run.findings.length} {run.findings.length === 1 ? "finding" : "findings"}</p>
          </div>
          <span className={`badge ${pending ? "" : "green"}`}>{status}</span>
        </article>;
      })}
    </section>
    <section className="panel" aria-labelledby="project-source-status-heading">
      <div className="section-heading">
        <div><h2 id="project-source-status-heading">Assigned source status</h2><p className="subtle">Only sources assigned to this project are shown here. Super Admins control connections and assignments.</p></div>
        <Link href={`${base}/integrations`}>{isSuperAdmin ? "Manage source assignments" : "View source details"} →</Link>
      </div>
      {data.sourceDetailsError && <p role="status">Source assignment details could not be loaded: {data.sourceDetailsError}</p>}
      <div className="project-source-status-list">
        {readiness.integrations.map(integration => {
          const connection = data.connections.find(row => row.provider === integration.provider);
          const state = !integration.assigned
            ? isSuperAdmin ? "Not assigned" : "Waiting for a Super Admin"
            : integration.status !== "connected"
              ? integration.status === "disconnected" ? "Disconnected" : `Connection ${integration.status.replaceAll("_", " ")}`
              : integration.failed_sources > 0
                ? `${integration.failed_sources} source${integration.failed_sources === 1 ? "" : "s"} failed`
                : readiness.active_syncs > 0
                  ? "Synchronization in progress"
                  : !integration.last_sync_at
                    || integration.synced_sources === 0
                    || integration.synced_sources < integration.selected_sources
                    ? integration.synced_sources > 0 && integration.synced_sources < integration.selected_sources
                      ? "Partially synchronized"
                      : "Assigned, not synchronized"
                    : "Synchronized";
          const detail = !integration.assigned
            ? isSuperAdmin
              ? `Choose the approved ${integration.provider === "jira" ? "Jira project" : "Drive documents"} for this project.`
              : `A Super Admin must assign the ${integration.provider === "jira" ? "Jira project" : "Drive documents"}. You can still add project-owned documents.`
            : integration.status !== "connected"
              ? isSuperAdmin
                ? "Reconnect this authorized account to make the assigned source available."
                : "A Super Admin must restore the authorized connection."
              : integration.failed_sources > 0
                ? integration.last_error ?? "Review the failed source records before retrying synchronization."
                : readiness.active_syncs > 0
                  ? "The assigned source update is still running."
                  : integration.synced_sources > 0 && integration.synced_sources < integration.selected_sources
                    ? `${integration.synced_sources} of ${integration.selected_sources} assigned sources synchronized.`
                    : !integration.last_sync_at || integration.synced_sources === 0
                    || integration.synced_sources < integration.selected_sources
                    ? "The source is assigned, but no successful synchronization is recorded yet."
                    : `${integration.synced_sources} source${integration.synced_sources === 1 ? "" : "s"} synchronized${integration.last_sync_at ? ` · Last update ${new Date(integration.last_sync_at).toLocaleString()}` : ""}.`;
          const sourceName = integration.provider === "jira"
            ? connection?.remote_project_name
              ? `${connection.remote_project_name}${connection.remote_project_key ? ` (${connection.remote_project_key})` : ""}`
              : integration.assigned ? "Assigned Jira project" : ""
            : "";
          return <div className="source-row" key={integration.provider}>
            <div>
              <strong>{integration.provider === "jira" ? "Jira" : "Google Drive"}</strong>
              <span className="badge">{state}</span>
              <p>{detail}</p>
              {integration.assigned && integration.provider === "jira" && <p><strong>Assigned project:</strong> {sourceName}</p>}
              {integration.assigned && integration.provider === "drive" && (
                data.sourceDetailsError
                  ? <p role="status">Source assignment details could not be loaded. <button className="text-button" onClick={() => { setData(null); setRefresh(value => value + 1); }}>Retry source status</button></p>
                  : <><p><strong>Assigned Google Drive documents:</strong> {integration.selected_sources}</p><p className="subtle">This overview does not browse Drive. Only sources assigned by a Super Admin are in scope.</p></>
              )}
              {integration.assigned && integration.failed_sources > 0 && <p>Some assigned records need attention; their absence does not prove delivery is missing.</p>}
              {integration.assigned && integration.status === "connected" && integration.failed_sources === 0 && readiness.active_syncs === 0 && (!integration.last_sync_at || integration.synced_sources === 0 || integration.synced_sources < integration.selected_sources) && !readOnly && <p>Active project leads and members can sync assigned sources from source details. Reviewers cannot sync.</p>}
            </div>
          </div>;
        })}
      </div>
    </section>
    <section className="panel" aria-labelledby="project-risks-heading">
      <div className="section-heading"><div><h2 id="project-risks-heading">Risks requiring attention</h2><p className="subtle">Risk signals are prompts to review supporting records, not proof that work is missing.</p></div><Link href={`${base}/risks`}>Open risk review →</Link></div>
      {!data.baseline
        ? <p>Risk review is available after the agreed scope is published.</p>
        : openRisks.length
          ? <><div className="risk-summary" aria-label="Open risks by severity">
              <div><strong>{openRiskCount}</strong><span>Open</span></div>
              <div><strong>{criticalOpenRisks}</strong><span>Critical</span></div>
              <div><strong>{highOpenRisks}</strong><span>High</span></div>
              <div><strong>{mediumOpenRisks}</strong><span>Medium</span></div>
              <div><strong>{lowOpenRisks}</strong><span>Low / other</span></div>
            </div>
            <ul>{openRisks.slice(0, 3).map(risk => <li key={risk.id}><Link href={`${base}/risks`}>{risk.title}</Link> · {risk.severity}<p>{risk.explanation}</p><p><strong>Suggested next step:</strong> {risk.suggested_action}</p></li>)}</ul>
            {openRisks.length > 3 && <p><Link href={`${base}/risks`}>View all {openRisks.length} open risks</Link></p>}
          </>
          : <><p>No open risks are recorded for the current baseline.</p><p className="subtle">This does not establish that delivery is complete.</p></>}
    </section>
    <details className="project-source-details">
      <summary>Source connections and processing</summary>
      <div className="project-source-details-body">
        {!readiness.integrations.length && <p>No external connection is configured. A Super Admin controls approved Jira and Google Drive assignments; contributors can still add project-owned documents.</p>}
        {readiness.integrations.map(integration => <p key={integration.provider}>
          <strong>{integration.provider === "jira" ? "Jira" : "Google Drive"}</strong> · {integration.status}
          {integration.assigned ? ` · ${integration.provider === "jira" ? "project mapped" : `${integration.selected_sources} assigned document${integration.selected_sources === 1 ? "" : "s"}`}` : " · no source assigned"}
          {integration.provider === "drive" && integration.selected_sources > 0 && ` · ${integration.synced_sources} synchronized`}
          {integration.failed_sources > 0 && ` · ${integration.failed_sources} need attention`}
          {integration.last_sync_at && ` · last sync ${new Date(integration.last_sync_at).toLocaleString()}`}
          {integration.last_error && <small>{integration.last_error}</small>}
        </p>)}
        <Link href={`${base}/integrations`}>{isSuperAdmin ? "Manage source assignments" : "View source status"} →</Link>
      </div>
    </details>
    <details className="project-checklist-details">
      <summary>View the full project checklist</summary>
      <section className="project-checklist" aria-labelledby="project-checklist-heading">
        <div className="section-heading"><h2 id="project-checklist-heading">Project checklist</h2><span className="subtle">A working guide, not a delivery-completion score.</span></div>
        <ol className="setup-milestones">
          {steps.map(step => <li key={step.label}>
            <Link href={`${base}/${step.href}`}>
              <span className={statusClass(step.status)}>{step.status}</span>
              <strong>{step.label}</strong><small>{step.note}</small>
            </Link>
          </li>)}
        </ol>
        <div className="optional-change-review">
          <div><span className="workflow-status">{overview && overview.pending_findings > 0 ? "Awaiting review" : "When needed"}</span><strong>Review a new client request</strong><small>{overview && overview.pending_findings > 0 ? `${overview.pending_findings} proposals are waiting for a decision.` : "This step is optional until a new request arrives. Confirming a proposal does not change the agreed scope."}</small></div>
          <Link href={`${base}/analysis${overview && overview.pending_findings > 0 ? "#findings" : ""}`}>{overview && overview.pending_findings > 0 ? "Review proposals" : "Open change requests"} →</Link>
        </div>
        {remaining.length === 0 && <p className="subtle">No core review items are currently outstanding. Revisit the checklist when the scope or evidence changes.</p>}
        {readOnly && <p className="subtle">Your role is read-only. Ask a project lead or Super Admin to complete actions that need approval.</p>}
      </section>
    </details>
    <details className="progress-history">
      <summary>Recent project activity</summary>
      {activity.length ? <ul>{activity.map(item => <li key={item.id}>{new Date(item.created_at).toLocaleString()} · {item.actor} · {item.event.replace(/[._]/g, " ")}</li>)}</ul> : <p>No project activity has been recorded yet.</p>}
    </details>
    <details className="progress-history">
      <summary>Recent report activity</summary>
      {data.reports.length ? <ul>{data.reports.slice(0, 5).map(report => <li key={report.id}>{new Date(report.created_at).toLocaleString()} · {report.status === "succeeded" ? "Ready to download" : processingLabel(report.status)} · <Link href={`${base}/evidence#reports`}>Open reports</Link></li>)}</ul> : <p>No report has been generated. Create one when you are ready to share a review snapshot.</p>}
    </details>
  </section>;
}
