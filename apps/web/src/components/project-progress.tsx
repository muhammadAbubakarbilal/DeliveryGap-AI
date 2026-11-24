"use client";

import Link from "next/link";
import { processingLabel } from "@/lib/workflow-language";
import { useEffect, useState } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";

type Schemas = components["schemas"];
type Readiness = Schemas["ProjectReadiness"];
type ProgressData = {
  readiness: Readiness;
  baseline?: Schemas["BaselineOut"];
  overview: Schemas["OverviewOut"] | null;
  risks: Schemas["RiskOut"][];
  reports: Schemas["OperationOut"][];
};
type StageStatus = "Done" | "In progress" | "Needs review" | "Needs attention" | "Ready to publish" | "Not started" | "When needed";
type WorkflowStep = { label: string; status: StageStatus; href: string; note: string };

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
    : status === "Needs attention" || status === "Needs review" ? "workflow-status needs-attention"
    : status === "Ready to publish" ? "workflow-status is-ready"
    : "workflow-status";
}

export function ProjectProgress({ projectId, readOnly, isSuperAdmin, canReview }: { projectId: string; readOnly: boolean; isSuperAdmin: boolean; canReview: boolean }) {
  const [data, setData] = useState<ProgressData | null>(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const base = `/projects/${projectId}`;
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const options = { signal: controller.signal };
        const [readiness, baselines, reports] = await Promise.all([
          api<Readiness>(`${base}/readiness`, options),
          api<Schemas["BaselineOut"][]>(`${base}/baselines`, options),
          api<Schemas["OperationOut"][]>(`${base}/operations?kind=report`, options),
        ]);
        const baseline = baselines[0];
        const [overview, risks] = await Promise.all([
          baseline ? api<Schemas["OverviewOut"]>(`${base}/overview?baseline_id=${baseline.id}`, options) : Promise.resolve(null),
          baseline ? api<Schemas["RiskOut"][]>(`${base}/risks?baseline_id=${baseline.id}`, options) : Promise.resolve([]),
        ]);
        if (!controller.signal.aborted) setData({ readiness, baseline, overview, risks, reports });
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
    || assignedIntegrations.some(integration => integration.status === "connected" && !integration.last_sync_at);
  const assignedSourcesReady = assignedIntegrations.length > 0 && assignedIntegrations.every(
    integration => integration.status === "connected" && Boolean(integration.last_sync_at),
  );
  const sourcesStatus: StageStatus = sourceNeedsAttention ? "Needs attention"
    : readiness.document_count === 0 && !assignedIntegrations.length ? "Not started"
    : sourceInProgress ? "In progress"
    : readiness.document_count > 0 && readiness.ready_documents === readiness.document_count ? "Done"
    : assignedSourcesReady ? "Done"
    : readiness.document_count > 0 ? "Needs attention"
    : "In progress";
  const requirementsStatus: StageStatus = !readiness.requirement_count ? "Not started"
    : rejected > 0 ? "Needs attention"
    : drafts > 0 ? "Needs review"
    : "Done";
  const approvedForBaseline = approvedRequirements > 0;
  const baselineStatus: StageStatus = data.baseline ? "Done"
    : approvedForBaseline ? "Ready to publish"
    : rejected > 0 ? "Needs attention"
    : drafts > 0 ? "Needs review"
    : "Not started";
  const openRisks = data.risks.filter(risk => risk.status === "open").length;
  const latestReport = [...data.reports].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
  const reportStatus: StageStatus = !latestReport ? "Not started"
    : latestReport.status === "succeeded" ? "Done"
    : ["queued", "running"].includes(latestReport.status) ? "In progress"
    : "Needs attention";
  const overview = data.overview;
  const evidenceStatus: StageStatus = !data.baseline ? "Not started"
    : !overview ? "In progress"
    : overview.missing_current_evidence === 0 && overview.stale_links === 0 ? "Done"
    : overview.accepted_current_evidence > 0 ? "In progress"
    : "Not started";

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
      note: data.baseline ? `Baseline B${data.baseline.number} is the approved reference for reviews.`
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

  const next = integrationNeedsAttention
    ? { title: "Check an external source connection", text: "A connected source needs attention before its assigned records can support new reviews.", path: "integrations", action: "Check integrations" }
    : readiness.attention_documents > 0
    ? { title: "Check a source that needs attention", text: "Open the source list to retry processing or add a readable copy.", path: "documents", action: "Check sources" }
    : !readiness.document_count && !assignedIntegrations.length
      ? isSuperAdmin
        ? { title: "Assign project evidence sources", text: "Connect an authorized Jira or Drive account and choose which external sources this project may use.", path: "integrations", action: "Configure sources" }
        : { title: "Waiting for a Super Admin to assign sources", text: "External source access is managed centrally. You can still add a project-owned brief while source access is being configured.", path: "integrations", action: "View source status" }
      : readiness.active_syncs > 0
        ? { title: "Assigned sources are synchronizing", text: "The current sync is in progress. Imported records will remain read-only and will not approve scope or confirm delivery.", path: "integrations", action: "View sync status" }
      : assignedIntegrations.some(integration => integration.status === "connected" && !integration.last_sync_at)
        ? { title: "Synchronize assigned project sources", text: "The external source is assigned but has not been synchronized yet. Syncing imports read-only copies for project review.", path: "integrations", action: readOnly ? "View source status" : "Sync assigned sources" }
      : data.baseline && overview && overview.pending_findings > 0
        ? { title: canReview ? "Review proposed changes" : "Inspect proposed changes", text: `${overview.pending_findings} proposals await a lead's decision. Compare each with its source; newer drafts do not change the published baseline.`, path: "analysis#findings", action: canReview ? "Review proposals" : "View proposals" }
      : readiness.workspace.attention.some(item => item.kind === "Recovery approval")
        ? { title: canReview ? "Review recovery proposal" : "Awaiting recovery approval", text: "A saved recovery draft is ready for a lead's review. Approval and execution remain separate actions.", path: "recovery", action: canReview ? "Review recovery proposal" : "View recovery proposal" }
      : !data.baseline && approvedForBaseline
        ? { title: canReview ? "Publish the agreed scope" : "Awaiting baseline publication", text: canReview ? "Choose the approved requirement revisions that the team has agreed to deliver. Other drafts can remain under review." : "A project lead or Super Admin must select approved revisions and publish the baseline. You can inspect the requirements while awaiting approval.", path: "requirements#baselines", action: canReview ? "Prepare the scope" : "View approved requirements" }
      : !readiness.document_count && !data.baseline
      ? { title: "Add your project brief", text: "Upload the agreed scope or paste its text. This becomes the source for your requirements.", path: "documents", action: "Add first source" }
      : sourcesStatus === "In progress"
        ? { title: "Sources are being prepared", text: "Once processing finishes, use the readable source passages to create requirements.", path: "documents", action: "Check sources" }
        : !data.baseline && (requirementsStatus === "Needs attention" || requirementsStatus === "Needs review" || requirementsStatus === "Not started")
          ? { title: readiness.requirement_count ? "Review requirement drafts" : "Create requirements from your sources", text: readiness.requirement_count ? "Resolve drafts and revisions before publishing the agreed scope." : "Create source-backed requirements, then ask a project lead to review them.", path: "requirements", action: readiness.requirement_count ? "Review requirements" : "Create requirements" }
          : evidenceStatus !== "Done"
                ? { title: "Check delivery evidence", text: "Review what has been linked to the agreed scope. Gaps are a prompt to investigate, not proof that work is missing.", path: "evidence#traceability", action: "Review evidence" }
                : reportStatus !== "Done"
                  ? { title: "Prepare a handover snapshot", text: "Save the current scope, decisions, and evidence in a report for your team.", path: "evidence#reports", action: "Prepare report" }
                  : { title: "Your latest review snapshot is ready", text: "Return here when scope changes or new delivery evidence is available.", path: "evidence#reports", action: "View reports" };

  const remaining = steps.filter(step => step.status !== "Done");
  const attention = readiness.workspace.attention.slice(0, 5);
  const failures = readiness.failed_operations.slice(0, 5);
  const activity = readiness.workspace.activity.slice(0, 5);
  return <section className="project-progress" aria-label="Project progress">
    <div className="project-context" aria-label="Project team">
      <span>Project lead: {readiness.lead_name ?? "Not assigned"}</span>
      <span>{readiness.team_size} {readiness.team_size === 1 ? "team member" : "team members"}</span>
    </div>
    <div className="next-action">
      <div>
        <span className="eyebrow">{readOnly ? "TEAM'S NEXT STEP" : "RECOMMENDED NEXT STEP"}</span>
        <h2>{next.title}</h2><p>{next.text}</p>
        {readOnly && <small>You can inspect this work. A project lead or member makes changes.</small>}
        {!readiness.document_count && !isSuperAdmin && !readOnly && <small><Link href={`${base}/documents`}>Upload a project-owned source now</Link></small>}
      </div>
      <Link className="workflow-action" href={`${base}/${next.path}`}>{readOnly ? "View next step" : next.action} →</Link>
    </div>
    <div className="project-health-grid" aria-label="Project status summary">
      <Link href={`${base}/requirements#baselines`}>
        <span className="project-health-label">Agreed scope</span>
        <strong>{data.baseline ? `Confirmed · V${data.baseline.number}` : "Not confirmed yet"}</strong>
        <small>{data.baseline ? `${data.baseline.items.length} approved requirements` : `${approvedRequirements} requirements ready to review`}</small>
      </Link>
      <Link href={`${base}/evidence#traceability`}>
        <span className="project-health-label">Delivery evidence</span>
        <strong>{overview ? `${overview.accepted_current_evidence} of ${overview.requirements} confirmed` : "Waiting for agreed scope"}</strong>
        <small>{overview ? `${overview.missing_current_evidence} requirements need evidence review; missing evidence is not proof that work is missing` : "Evidence coverage appears after scope confirmation"}</small>
      </Link>
      <Link href={`${base}/risks`}>
        <span className="project-health-label">Delivery risk</span>
        <strong>{openRisks ? `${openRisks} open` : "No open risks"}</strong>
        <small>{openRisks ? "Review the risk and decide the next action" : "No recorded risk is currently open"}</small>
      </Link>
    </div>
    <details className="project-source-details">
      <summary>Project sources and connections</summary>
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
    {(attention.length > 0 || failures.length > 0) && <section className="panel" aria-labelledby="current-attention-heading">
      <h2 id="current-attention-heading">Current attention</h2>
      {attention.length > 0 && <ul>{attention.map(item => <li key={`${item.kind}-${item.id}`}><span>{item.kind}: {item.title}</span> · {item.status} · <Link href={item.href}>Open review</Link></li>)}</ul>}
      {failures.length > 0 && <ul>{failures.map(operation => <li key={operation.id}>
        {operationLabels[operation.kind] ?? "Project operation"} failed · {new Date(operation.created_at).toLocaleString()} · <Link href={`${base}/${operationHref(operation.kind)}`}>Inspect and retry</Link>
      </li>)}</ul>}
    </section>}
    <section className="project-checklist" aria-labelledby="project-checklist-heading">
      <div className="section-heading"><h2 id="project-checklist-heading">What&apos;s done and what remains</h2><span className="subtle">A working checklist, not a delivery-completion score.</span></div>
      <ol className="setup-milestones">
        {steps.map(step => <li key={step.label}>
          <Link href={`${base}/${step.href}`}>
            <span className={statusClass(step.status)}>{step.status}</span>
            <strong>{step.label}</strong><small>{step.note}</small>
          </Link>
        </li>)}
      </ol>
      <div className="optional-change-review">
        <div><span className="workflow-status">{overview && overview.pending_findings > 0 ? "Needs review" : "When needed"}</span><strong>Review a new client request</strong><small>{overview && overview.pending_findings > 0 ? `${overview.pending_findings} proposals are waiting for a decision.` : "This step is optional until a new request arrives. Confirming a proposal does not change the agreed scope."}</small></div>
        <Link href={`${base}/analysis${overview && overview.pending_findings > 0 ? "#findings" : ""}`}>{overview && overview.pending_findings > 0 ? "Review proposals" : "Open change reviews"} →</Link>
      </div>
      {remaining.length === 0 && <p className="subtle">No core review items are currently outstanding. Revisit the checklist when the scope or evidence changes.</p>}
      {readOnly && <p className="subtle">Your role is read-only. Ask a project lead or member to complete outstanding actions.</p>}
    </section>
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
