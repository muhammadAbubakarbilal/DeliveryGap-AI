"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ProjectProgress } from "@/features/projects/project-progress";
import { use, useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { Check, FileText, Settings2, ShieldCheck, Users } from "lucide-react";
import { useSession } from "@/components/layout/shell";
import { useProjectData } from "@/features/projects/project-navigation";
import { api, invalidateCache, message, type Member, type Project } from "@/lib/api";

const subscribeProjectHash = (notify: () => void) => {
  window.addEventListener("hashchange", notify);
  return () => window.removeEventListener("hashchange", notify);
};

export default function ProjectDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const session = useSession();
  // Reuse the project record already fetched by ProjectNavigation in the layout.
  // Falls back to an independent fetch if the context is not yet populated or
  // if the component is ever rendered outside the project layout.
  const projectContext = useProjectData();
  // Initialize from context synchronously; the effect will refresh after mutations.
  const [project, setProject] = useState<Project | null>(() =>
    projectContext?.id === id ? (projectContext.data ?? null) : null,
  );
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState(() => {
    if (typeof window === "undefined") return "overview";
    const requestedTab = window.location.hash.slice(1);
    return ["overview", "members", "settings"].includes(requestedTab) ? requestedTab : "overview";
  });
  const hash = useSyncExternalStore(subscribeProjectHash, () => window.location.hash, () => "");
  const manage = session.user.is_admin || project?.role === "lead";
  const contribute = project?.status === "active" && (manage || project?.role === "member");
  const isSyntheticDemo = Boolean(project && /synthetic|demo fixture|fictional/i.test(`${project.name} ${project.description ?? ""}`));
  const hashTab = ["overview", "members", "settings"].includes(hash.slice(1)) ? hash.slice(1) : null;
  const selectedTab = hashTab ?? tab;
  const effectiveTab = selectedTab === "settings" && !manage ? "overview" : selectedTab;

  function selectTab(nextTab: string) {
    setTab(nextTab);
    const url = new URL(window.location.href);
    url.hash = nextTab === "overview" ? "" : nextTab;
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
  }

  useEffect(() => {
    const controller = new AbortController();
    // Skip the project fetch on initial load if the layout context already has it;
    // always re-fetch after a mutation (reload > 0) to pick up the latest data.
    const skipProjectFetch = reload === 0 && projectContext?.id === id && !!projectContext.data;
    if (!skipProjectFetch) {
      api<Project>(`/projects/${id}`, { signal: controller.signal })
        .then(p => { if (!controller.signal.aborted) setProject(p); })
        .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    }
    api<Member[]>(`/projects/${id}/members`, { signal: controller.signal })
      .then(m => { if (!controller.signal.aborted) setMembers(m); })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [id, reload]); // eslint-disable-line react-hooks/exhaustive-deps
  async function mutate(path: string, method: string, body?: object) {
    setBusy(true); setError(""); setNotice("");
    try { await api(path, { method, ...(body ? { body: JSON.stringify(body) } : {}) }, session.csrf_token); invalidateCache(`/projects/${id}`); setNotice("Changes saved."); setReload(x => x + 1); return true; }
    catch (e) { setError(message(e)); return false; } finally { setBusy(false); }
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = new FormData(event.currentTarget);
    await mutate(`/projects/${id}`, "PATCH", { name: form.get("name"), description: form.get("description"), status: form.get("status"), revision: project?.revision });
  }
  async function deleteProject() {
    if (!project) return;
    const confirmation = window.prompt(`Type "${project.name}" to confirm deleting this project.`);
    if (confirmation !== project.name) {
      if (confirmation !== null) setError("Confirmation name did not match. The project was not deleted.");
      return;
    }
    setBusy(true); setError(""); setNotice("");
    try {
      await api(`/projects/${id}`, { method: "DELETE", body: JSON.stringify({ confirmation_name: confirmation, revision: project.revision }) }, session.csrf_token);
      invalidateCache(`/projects/${id}`);
      invalidateCache("/workspace/overview");
      router.push("/projects");
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const element = event.currentTarget; const form = new FormData(element);
    if (await mutate(`/projects/${id}/members`, "POST", { email: form.get("email"), role: form.get("role") })) element.reset();
  }
  return <>{error && <div role="alert" className="alert">{error} <button className="text-button" onClick={() => { setError(""); setReload(x => x + 1); }}>Refresh</button></div>}{notice && <div role="status" className="success"><Check size={16} />{notice}</div>}
    {!project ? !error && <div className="loading" role="status">Loading project…</div> : <><div className="page-heading"><div><div className="eyebrow">PROJECT WORKSPACE</div><h1>{project.name}</h1><p>{project.description || "Give your team a shared starting point."}</p></div><span className="badge-group">{isSyntheticDemo && <span className="badge demo">Synthetic demo</span>}<span className={`badge ${project.status === "active" ? "green" : ""}`}>{project.status === "active" ? "Active" : project.status === "completed" ? "Completed" : "Archived"}</span></span></div>
      <nav className="tabs" aria-label="Project sections">{[{ id: "overview", label: "Overview", icon: FileText }, { id: "members", label: "Members", icon: Users }, ...(manage ? [{ id: "settings", label: "Settings", icon: Settings2 }] : [])].map(item => <button key={item.id} aria-current={effectiveTab === item.id ? "page" : undefined} className={effectiveTab === item.id ? "selected" : ""} onClick={() => selectTab(item.id)}><item.icon size={16} />{item.label}</button>)}</nav>
      {effectiveTab === "overview" && <>
        <ProjectProgress projectId={id} projectStatus={project.status} readOnly={!contribute} isSuperAdmin={session.user.is_admin} canReview={contribute && manage} />
        {isSyntheticDemo && <section className="synthetic-demo-banner" role="note"><span className="eyebrow">SHOWCASE PROJECT</span><h2>Demonstration data only</h2><p>This project contains scripted requirements, change proposals, Jira-style evidence, and reports. It is not evidence of live integrations or AI-provider quality.</p></section>}
        {session.user.is_admin && <details className="showcase-onboarding">
          <summary>First-project setup guide</summary>
          <div className="showcase-onboarding-content">
            <div className="section-heading"><div><span className="eyebrow">FIRST-PROJECT SETUP</span><h2 id="showcase-onboarding-heading">Set up this project</h2></div><span className="badge">Super Admin guide</span></div>
            <ol className="showcase-onboarding-steps">
            <li className="is-current"><span>1</span><div><strong>Confirm the project</strong><p>Name, purpose, and project team are ready.</p><button className="text-button" onClick={() => selectTab("members")}>Review members</button></div></li>
            <li><span>2</span><div><strong>Assign approved sources</strong><p>Connect an account, then assign only the Jira project or Drive documents this client approved.</p><Link className="text-button" href={`/projects/${id}/integrations`}>Open source assignments</Link></div></li>
            <li><span>3</span><div><strong>Verify and import</strong><p>Check connection status, synchronize assigned sources, and review the imported copies.</p><Link className="text-button" href={`/projects/${id}/documents`}>Review documents</Link></div></li>
            <li><span>4</span><div><strong>Confirm the agreed scope</strong><p>Review extracted or manual requirements, approve revisions, and publish the agreed scope.</p><Link className="text-button" href={`/projects/${id}/requirements#baselines`}>Review scope</Link></div></li>
            <li><span>5</span><div><strong>Start a delivery review</strong><p>Compare change requests and delivery evidence, record human decisions, and share a report.</p><Link className="text-button" href={`/projects/${id}/analysis`}>Open change reviews</Link></div></li>
            </ol>
          </div>
        </details>}
        {!project.external_ai_consent && <section className="panel ai-consent-notice" aria-label="External AI processing">
          <div><strong>AI assistance is off</strong><p className="subtle">The project remains usable without AI. Enabling external processing is optional.</p></div>
          {manage && <button className="text-button" onClick={() => selectTab("settings")}>Review AI settings</button>}
        </section>}
        <details className="project-access-details">
          <summary>Project access and team</summary>
          <aside className="panel project-access"><h2>Your project access</h2><dl><dt>Your role</dt><dd className="role-label">{project.role}</dd><dt>Created</dt><dd>{new Date(project.created_at).toLocaleDateString()}</dd><dt>Visibility</dt><dd><ShieldCheck size={14} /> Project members</dd></dl><p>{project.member_count} people have access.</p><button className="text-button" onClick={() => selectTab("members")}>View members</button><p className="subtle">Project membership gives you access to these workflows. Specific work assignments should be agreed with your project lead.</p></aside>
        </details>
      </>}
      {effectiveTab === "members" && <section className="panel"><div className="section-heading"><h2>People with access</h2><span className="count">{members.length}</span></div><p className="subtle">Leads manage scope and access. Members contribute. Reviewers can view only.</p><div className="table-scroll"><table><thead><tr><th>Person</th><th>Role</th>{manage && <th><span className="sr-only">Actions</span></th>}</tr></thead><tbody>{members.map(member => <tr key={member.user_id}><td><strong>{member.display_name}</strong><small>{member.email}{!member.is_active && " · Inactive"}</small></td><td>{manage ? <select aria-label={`Role for ${member.display_name}`} value={member.role} disabled={busy} onChange={e => mutate(`/projects/${id}/members/${member.user_id}`, "PATCH", { role: e.target.value })}><option value="lead">Lead</option><option value="member">Member</option><option value="reviewer">Reviewer</option></select> : <span className="badge">{member.role}</span>}</td>{manage && <td><button className="text-button danger" disabled={busy} onClick={() => { if (window.confirm(`Remove ${member.display_name} from this project?`)) void mutate(`/projects/${id}/members/${member.user_id}`, "DELETE"); }}>Remove</button></td>}</tr>)}</tbody></table></div>{manage && <form className="member-form" onSubmit={add}><label>Workspace user’s email<input name="email" type="email" required placeholder="teammate@company.com" /></label><label>Role<select name="role" defaultValue="member"><option value="member">Member</option><option value="reviewer">Reviewer</option><option value="lead">Lead</option></select></label><button className="primary" disabled={busy}>Add member</button><p className="subtle">The user must already have a workspace account.</p></form>}</section>}
      {effectiveTab === "settings" && manage && <div id="settings">
        {session.user.is_admin && <section className="panel"><h2>Project owner</h2><form onSubmit={event => {event.preventDefault(); void mutate(`/projects/${id}/owner`, "PATCH", {owner_id: new FormData(event.currentTarget).get("owner_id"), revision:project.revision});}}><label>Active project lead<select name="owner_id" defaultValue={project.owner_id}>{members.filter(member => member.is_active && member.role === "lead").map(member => <option key={member.user_id} value={member.user_id}>{member.display_name}</option>)}</select></label><button disabled={busy}>Save project owner</button></form><Link href={`/projects/${id}/tasks`}>Manage client and delivery dates →</Link></section>}
        <section className="panel"><h2>Project settings</h2><form key={project.revision} onSubmit={save} className="settings-form"><label>Project name<input name="name" required maxLength={120} defaultValue={project.name} /></label><label>Description<textarea name="description" maxLength={4000} defaultValue={project.description} rows={4} /></label><label>Lifecycle status<select name="status" defaultValue={project.status}><option value="active">Active</option><option value="completed">Completed / delivered</option><option value="archived">Archived</option></select></label><p className="subtle">Completed projects and archives are read-only but retain their records and history. Set a project back to Active to resume work; archiving does not delete data.</p><button className="primary" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button></form></section>
        {(session.user.is_admin || project.owner_id === session.user.id) && <section className="panel"><h2>Delete project</h2><p className="subtle">This hides the project and revokes external AI consent while preserving its audit and business records. A workspace administrator or project owner can restore it by project ID through the restore API.</p><button className="danger" type="button" disabled={busy} onClick={() => void deleteProject()}>Delete project</button></section>}
        <section className="panel"><h2>External AI processing</h2>
          <p>When enabled, source passages, change requests, and approved requirements may be sent to your workspace’s configured AI provider to suggest requirements and compare changes. Only enable this for material your team is authorized to share. Manual workflows do not require AI.</p>
          <p role="status">External AI processing is {project.external_ai_consent ? "enabled" : "disabled"} for this project.</p>
          <p className="subtle">Revoking consent blocks new jobs and prevents workers from saving results after a permission recheck. A provider request already in flight may have been transmitted.</p>
          <button className={project.external_ai_consent ? "" : "primary"} disabled={busy || (project.status !== "active" && !project.external_ai_consent)} onClick={() => void mutate(`/projects/${id}/ai-consent`, "PATCH", { enabled: !project.external_ai_consent })}>
            {project.external_ai_consent ? "Revoke external AI consent" : "Enable external AI processing"}
          </button>
        </section>
      </div>}
    </>}</>;
}
