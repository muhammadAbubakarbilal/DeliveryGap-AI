"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ArrowRight, RefreshCw } from "lucide-react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";

type Dashboard = components["schemas"]["ManagementDashboardOut"];
type Status = "all" | "active" | "completed" | "archived";
type ApprovalState = "all" | "pending" | "clear";
type RiskSeverity = "" | "low" | "medium" | "high" | "critical";

const metricLabels: Array<[keyof Dashboard["metrics"], string]> = [
  ["total_projects", "Projects in view"],
  ["projects_requiring_attention", "Projects needing attention"],
  ["pending_change_reviews", "Change decisions"],
  ["requirements_without_accepted_evidence", "Requirements without current accepted evidence"],
  ["unresolved_risks", "Open risks"],
];

export function ManagementDashboard() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [status, setStatus] = useState<Status>("all");
  const [approvalState, setApprovalState] = useState<ApprovalState>("all");
  const [riskSeverity, setRiskSeverity] = useState<RiskSeverity>("");
  const [projectId, setProjectId] = useState("");
  const [leadId, setLeadId] = useState("");
  const [memberId, setMemberId] = useState("");
  const [clientId, setClientId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const query = useMemo(() => {
    const params = new URLSearchParams({
      status,
      approval_state: approvalState,
      page: String(page),
      page_size: "25",
    });
    if (riskSeverity) params.set("risk_severity", riskSeverity);
    if (projectId) params.set("project_id", projectId);
    if (leadId) params.set("lead_id", leadId);
    if (memberId) params.set("member_id", memberId);
    if (clientId) params.set("client_id", clientId);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    return params.toString();
  }, [approvalState, clientId, dateFrom, dateTo, leadId, memberId, page, projectId, riskSeverity, status]);

  useEffect(() => {
    const abort = new AbortController();
    api<Dashboard>(`/management/dashboard?${query}`, { signal: abort.signal })
      .then(result => {
        setData(result);
        setError("");
      })
      .catch(cause => {
        if (!abort.signal.aborted) setError(message(cause));
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [query, refresh]);

  function resetPage(action: () => void) {
    setLoading(true);
    setError("");
    setPage(1);
    action();
  }

  function changePage(nextPage: number) {
    setLoading(true);
    setPage(nextPage);
  }

  const filterOptions = data?.filter_options;

  return (
    <div className="management-dashboard">
      <div className="page-heading">
        <div>
          <div className="eyebrow">PORTFOLIO HOME</div>
          <h1>Home</h1>
          <p>Start with projects and decisions that need attention. Open a project for scope, evidence, and delivery detail.</p>
        </div>
        <button className="secondary" type="button" onClick={() => {
          setLoading(true);
          setError("");
          setRefresh(value => value + 1);
        }} disabled={loading}>
          <RefreshCw size={16} aria-hidden="true" /> Refresh
        </button>
      </div>

      <details className="panel management-dashboard-filter-panel">
        <summary>Filter projects</summary>
        <section className="management-dashboard-filters" aria-label="Portfolio dashboard filters">
        <label>Project lifecycle
          <select value={status} onChange={event => resetPage(() => setStatus(event.target.value as Status))}>
            <option value="all">All lifecycle states</option>
            <option value="active">Active</option>
            <option value="completed">Completed</option>
            <option value="archived">Archived</option>
          </select>
        </label>
        <label>Approval status
          <select value={approvalState} onChange={event => resetPage(() => setApprovalState(event.target.value as ApprovalState))}>
            <option value="all">All approval states</option>
            <option value="pending">Awaiting a decision</option>
            <option value="clear">No pending decisions</option>
          </select>
        </label>
        <label>Open risk severity
          <select value={riskSeverity} onChange={event => resetPage(() => setRiskSeverity(event.target.value as RiskSeverity))}>
            <option value="">Any severity</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </label>
        <label>Project
          <select value={projectId} onChange={event => resetPage(() => setProjectId(event.target.value))}>
            <option value="">All projects</option>
            {filterOptions?.projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
        </label>
        <label>Project lead
          <select value={leadId} onChange={event => resetPage(() => setLeadId(event.target.value))}>
            <option value="">All leads</option>
            {filterOptions?.leads.map(lead => <option key={lead.id} value={lead.id}>{lead.name}</option>)}
          </select>
        </label>
        <label>Team member
          <select value={memberId} onChange={event => resetPage(() => setMemberId(event.target.value))}>
            <option value="">All team members</option>
            {filterOptions?.members.map(member => <option key={member.id} value={member.id}>{member.name}</option>)}
          </select>
        </label>
        <label>Client
          <select value={clientId} onChange={event => resetPage(() => setClientId(event.target.value))}>
            <option value="">All clients</option>
            {filterOptions?.clients.map(client => <option key={client.id} value={client.id}>{client.name}</option>)}
          </select>
        </label>
        <label>Created from<input type="date" value={dateFrom} onChange={event => resetPage(() => setDateFrom(event.target.value))} /></label>
        <label>Created through<input type="date" value={dateTo} onChange={event => resetPage(() => setDateTo(event.target.value))} /></label>
        </section>
      </details>

      {error && <div role="alert" className="alert">{error}<button type="button" onClick={() => setRefresh(value => value + 1)}>Retry</button></div>}
      {loading && !data && <p role="status">Loading authorized portfolio metrics…</p>}
      {data && (
        <>
          <section aria-label="Portfolio metrics" className="management-metric-grid">
            {metricLabels.map(([key, label]) => (
              <article className="panel management-metric" key={key}>
                <strong>{data.metrics[key].toLocaleString()}</strong>
                <span>{label}</span>
              </article>
            ))}
          </section>

          <details className="panel management-project-list">
            <summary>View matching projects</summary>
            <section>
            <div className="section-heading">
              <div><h2>Projects</h2><p className="subtle">{data.total_projects.toLocaleString()} matching projects · showing {data.project_count} on this page</p></div>
              <Link href="/projects">Open projects <ArrowRight size={15} aria-hidden="true" /></Link>
            </div>
            {data.projects.length ? (
              <div className="table-scroll" tabIndex={0} role="region" aria-label="Project health table">
                <table>
                  <caption>Project health signals calculated from recorded evidence and plans; these are not delivery-completion percentages.</caption>
                  <thead><tr><th scope="col">Project</th><th scope="col">Client</th><th scope="col">Lead</th><th scope="col">Lifecycle</th><th scope="col">Next milestone</th><th scope="col">Overdue tasks</th><th scope="col">Open risks</th><th scope="col">Pending decisions</th><th scope="col">Evidence gaps</th><th scope="col">Last recorded activity</th></tr></thead>
                  <tbody>{data.projects.map(project => (
                    <tr key={project.id}>
                      <th scope="row"><Link href={project.href}>{project.name}</Link></th>
                      <td>{project.client_name ?? "Not assigned"}</td>
                      <td>{project.lead_name}</td>
                      <td>{project.status}</td>
                      <td>{project.next_milestone_title ? <>{project.next_milestone_title}<small>{project.next_milestone_due ?? "No due date"}</small></> : "Not recorded"}</td>
                      <td>{project.overdue_tasks}</td>
                      <td>{project.open_risks}</td>
                      <td>{project.pending_decisions}</td>
                      <td>{project.evidence_gaps}</td>
                      <td>{project.last_activity ? new Date(project.last_activity).toLocaleString() : "No recorded activity"}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <p role="status">No projects match these filters.</p>}
            {data.total_projects > data.page_size && (
              <div className="pagination">
                <button type="button" disabled={page <= 1 || loading} onClick={() => changePage(page - 1)}>Previous</button>
                <span>Page {page} of {Math.ceil(data.total_projects / data.page_size)}</span>
                <button type="button" disabled={page * data.page_size >= data.total_projects || loading} onClick={() => changePage(page + 1)}>Next</button>
              </div>
            )}
            </section>
          </details>

          <section className="management-dashboard-columns">
            <section className="panel">
              <h2>Decisions and follow-ups</h2>
              <p className="subtle">These are recorded review queues, not AI decisions.</p>
              {data.actions.length ? data.actions.map(item => (
                <article className="management-dashboard-row" key={`${item.kind}-${item.id}`}>
                  <div><span className="badge">{item.kind}</span><h3>{item.title}</h3><p>{item.project_name} · {item.status}</p></div>
                  <Link href={item.href} aria-label={`Review ${item.title} in ${item.project_name}`}>Review <ArrowRight size={14} aria-hidden="true" /></Link>
                </article>
              )) : <p role="status">No pending review actions in this scope.</p>}
            </section>
            <section className="panel">
              <h2>Team workload</h2>
              <p className="subtle">Recorded assigned tasks; not a measure of individual productivity.</p>
              {data.team.length ? <div className="table-scroll" tabIndex={0} role="region" aria-label="Team workload table"><table>
                <thead><tr><th scope="col">Team member</th><th scope="col">Projects</th><th scope="col">Active tasks</th><th scope="col">Overdue</th><th scope="col">Blocked</th></tr></thead>
                <tbody>{data.team.map(member => <tr key={member.user_id}><th scope="row">{member.display_name}</th><td>{member.project_count}</td><td>{member.assigned_active_tasks}</td><td>{member.overdue_tasks}</td><td>{member.blocked_tasks}</td></tr>)}</tbody>
              </table></div> : <p role="status">No assigned active tasks are recorded.</p>}
            </section>
          </section>

          <section className="panel">
            <h2>Task assignments</h2>
            <p className="subtle">The list is bounded to the 200 soonest due active tasks.</p>
            {data.assignments.length ? <div className="table-scroll" tabIndex={0} role="region" aria-label="Task assignments table"><table>
              <thead><tr><th scope="col">Task</th><th scope="col">Project</th><th scope="col">Owner</th><th scope="col">Status</th><th scope="col">Priority</th><th scope="col">Due</th><th scope="col">Signals</th></tr></thead>
              <tbody>{data.assignments.map(task => <tr key={task.task_id}><th scope="row"><Link href={task.href}>{task.title}</Link></th><td>{task.project_name}</td><td>{task.owner_name ?? "Unassigned"}</td><td>{task.status}</td><td>{task.priority}</td><td>{task.due_date ?? "Not dated"}</td><td>{[task.overdue ? "Overdue" : "", task.blocked ? "Blocked" : ""].filter(Boolean).join(" · ") || "No flagged condition"}</td></tr>)}</tbody>
            </table></div> : <p role="status">No active task assignments are recorded.</p>}
          </section>

          <section className="panel">
            <h2>Recent project activity</h2>
            {data.activity.length ? data.activity.map(item => (
              <article className="management-dashboard-row" key={item.id}>
                <div><h3>{item.event_type.replaceAll(".", " ").replaceAll("_", " ")}</h3><p>{item.project_name} · {item.actor_name} · {new Date(item.created_at).toLocaleString()}</p></div>
                <Link href={item.href}>Open activity <ArrowRight size={14} aria-hidden="true" /></Link>
              </article>
            )) : <p role="status">No project activity is recorded for this scope.</p>}
          </section>
        </>
      )}
    </div>
  );
}
