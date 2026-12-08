"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, RefreshCw, RotateCcw } from "lucide-react";
import { ManagementDashboard } from "./management-dashboard";
import { useSession } from "@/components/layout/shell";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";

type Dashboard = components["schemas"]["AdminDashboard"];
type MetricKey =
  | "total_projects"
  | "active_projects"
  | "completed_projects"
  | "archived_projects"
  | "deleted_projects"
  | "total_users"
  | "project_memberships"
  | "failed_project_operations"
  | "integrations_with_errors";

const metricLabels: Array<[MetricKey, string]> = [
  ["total_projects", "Projects"],
  ["active_projects", "Active"],
  ["completed_projects", "Completed"],
  ["archived_projects", "Archived"],
  ["deleted_projects", "Recoverable deleted"],
  ["total_users", "Registered users"],
  ["project_memberships", "Project memberships"],
  ["failed_project_operations", "Failed project operations"],
  ["integrations_with_errors", "Integration connections with errors"],
];

export function PlatformDashboard() {
  const session = useSession();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [health, setHealth] = useState<"checking" | "ready" | "unavailable">("checking");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [restoring, setRestoring] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api<Dashboard>(`/admin/dashboard?page=${page}`, { signal: controller.signal })
      .then(result => {
        setData(result);
        setError("");
      })
      .catch(cause => {
        if (!controller.signal.aborted) setError(message(cause));
      });
    api<{ status: string }>("/health/ready", { signal: controller.signal })
      .then(result => {
        if (!controller.signal.aborted) setHealth(result.status === "ready" ? "ready" : "unavailable");
      })
      .catch(() => {
        if (!controller.signal.aborted) setHealth("unavailable");
      });
    return () => controller.abort();
  }, [page, refresh]);

  async function restoreProject(projectId: string) {
    setRestoring(projectId);
    setError("");
    try {
      await api(`/projects/${projectId}/restore`, { method: "POST" }, session.csrf_token);
      setRefresh(value => value + 1);
    } catch (cause) {
      setError(message(cause));
    } finally {
      setRestoring("");
    }
  }

  return (
    <div className="management-dashboard">
      <div className="page-heading">
        <div>
          <div className="eyebrow">PLATFORM ADMINISTRATION</div>
          <h1>Platform overview</h1>
          <p>Manage workspace access and oversee project lifecycle. Project source assignments remain attached to each project.</p>
        </div>
        <button className="secondary" type="button" onClick={() => setRefresh(value => value + 1)}>
          <RefreshCw size={16} aria-hidden="true" /> Refresh
        </button>
      </div>

      {error && <div role="alert" className="alert">{error}</div>}
      {!data && !error && <p role="status">Loading platform overview…</p>}
      {data && (
        <>
          <section aria-label="Platform overview metrics" className="management-metric-grid">
            {metricLabels.map(([key, label]) => (
              <article className="panel management-metric" key={key}>
                <strong>{data[key].toLocaleString()}</strong>
                <span>{label}</span>
              </article>
            ))}
          </section>

          <section className="panel">
            <div className="section-heading">
              <div><h2>Platform checks</h2><p className="subtle">The readiness check verifies API and database connectivity.</p></div>
              <span className={`badge ${health === "ready" ? "green" : ""}`}>
                {health === "checking" ? "Checking" : health === "ready" ? "Database ready" : "Database unavailable"}
              </span>
            </div>
            <p className="subtle">Worker, object storage, and AI-provider health are not exposed by the current monitoring endpoints.</p>
          </section>

          <section className="panel">
            <div className="section-heading">
              <div><h2>Project and access administration</h2><p className="subtle">Open a project to manage its owner, members, lifecycle, and authorized source assignments.</p></div>
              <Link href="/projects">Open projects <ArrowRight size={15} aria-hidden="true" /></Link>
            </div>
            <p>Manage registered users and account access from the workspace directory.</p>
            <Link href="/admin/users">People & access <ArrowRight size={15} aria-hidden="true" /></Link>
          </section>

          <section className="panel">
            <div className="section-heading">
              <div>
                <h2>Deleted projects available to recover</h2>
                <p className="subtle">{data.deleted_projects.toLocaleString()} soft-deleted projects. Recovery preserves their stored project records.</p>
              </div>
            </div>
            {data.recoverable_projects.length ? (
              <div className="table-scroll" tabIndex={0} role="region" aria-label="Recoverable projects">
                <table>
                  <thead><tr><th scope="col">Project</th><th scope="col">Owner</th><th scope="col">Deleted</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
                  <tbody>
                    {data.recoverable_projects.map(project => (
                      <tr key={project.id}>
                        <th scope="row">{project.name}</th>
                        <td>{project.owner_name}</td>
                        <td>{new Date(project.deleted_at).toLocaleString()}</td>
                        <td>
                          <button
                            className="text-button"
                            type="button"
                            disabled={restoring !== ""}
                            onClick={() => restoreProject(project.id)}
                          >
                            <RotateCcw size={14} aria-hidden="true" /> {restoring === project.id ? "Restoring…" : "Restore"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p role="status">No deleted projects are available to recover.</p>}
            {data.deleted_projects > data.recoverable_projects_page * data.recoverable_projects_page_size && (
              <div className="pagination">
                <button type="button" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous deleted projects</button>
                <span>Page {page}</span>
                <button type="button" onClick={() => setPage(value => value + 1)}>Next deleted projects</button>
              </div>
            )}
          </section>

          {session.portfolio_assistant_access && (
            <section aria-label="Portfolio operations">
              <h2>Portfolio delivery overview</h2>
              <ManagementDashboard />
            </section>
          )}
        </>
      )}
    </div>
  );
}
