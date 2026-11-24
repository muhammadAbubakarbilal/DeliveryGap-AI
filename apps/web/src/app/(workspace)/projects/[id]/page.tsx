"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ProjectProgress } from "@/components/project-progress";
import { use, useEffect, useState, type FormEvent } from "react";
import { ArrowRight, Check, FileText, Settings2, ShieldCheck, Users } from "lucide-react";
import { useSession } from "@/components/shell";
import { api, message, type Member, type Project } from "@/lib/api";

export default function ProjectDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const session = useSession();
  const [project, setProject] = useState<Project | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("overview");
  const manage = session.user.is_admin || project?.role === "lead";
  const contribute = project?.status === "active" && (manage || project?.role === "member");
  const isSyntheticDemo = Boolean(project && /synthetic|demo fixture|fictional/i.test(`${project.name} ${project.description ?? ""}`));
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([api<Project>(`/projects/${id}`, { signal: controller.signal }), api<Member[]>(`/projects/${id}/members`, { signal: controller.signal })]).then(([p, m]) => { setProject(p); setMembers(m); }).catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [id, reload]);
  async function mutate(path: string, method: string, body?: object) {
    setBusy(true); setError(""); setNotice("");
    try { await api(path, { method, ...(body ? { body: JSON.stringify(body) } : {}) }, session.csrf_token); setNotice("Changes saved."); setReload(x => x + 1); return true; }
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
    {!project ? !error && <div className="loading" role="status">Loading project…</div> : <><div className="page-heading"><div><div className="eyebrow">PROJECT WORKSPACE</div><h1>{project.name}</h1><p>{project.description || "Give your team a shared starting point."}</p></div><span className="badge-group">{isSyntheticDemo && <span className="badge demo">Synthetic demo</span>}<span className={`badge ${project.status === "active" ? "green" : ""}`}>{project.status}</span></span></div>
      {isSyntheticDemo && <section className="synthetic-demo-banner" role="note"><span className="eyebrow">SHOWCASE PROJECT</span><h2>Demonstration data only</h2><p>This project contains scripted requirements, change proposals, Jira-style evidence, and reports. It is not evidence of live integrations or AI-provider quality.</p></section>}
      {session.user.is_admin && tab === "overview" && <section className="showcase-onboarding" aria-labelledby="showcase-onboarding-heading">
        <div className="section-heading"><div><span className="eyebrow">FIRST-PROJECT SETUP</span><h2 id="showcase-onboarding-heading">Set up this project</h2></div><span className="badge">Super Admin guide</span></div>
        <ol className="showcase-onboarding-steps">
          <li className="is-current"><span>1</span><div><strong>Confirm the project</strong><p>Name, purpose, and project team are ready.</p><button className="text-button" onClick={() => setTab("members")}>Review members</button></div></li>
          <li><span>2</span><div><strong>Assign approved sources</strong><p>Connect an account, then assign only the Jira project or Drive documents this client approved.</p><Link className="text-button" href={`/projects/${id}/integrations`}>Open source assignments</Link></div></li>
          <li><span>3</span><div><strong>Verify and import</strong><p>Check connection status, synchronize assigned sources, and review the imported copies.</p><Link className="text-button" href={`/projects/${id}/documents`}>Review documents</Link></div></li>
          <li><span>4</span><div><strong>Confirm the agreed scope</strong><p>Review extracted or manual requirements, approve revisions, and publish the agreed scope.</p><Link className="text-button" href={`/projects/${id}/requirements#baselines`}>Review scope</Link></div></li>
          <li><span>5</span><div><strong>Start a delivery review</strong><p>Compare change requests and delivery evidence, record human decisions, and share a report.</p><Link className="text-button" href={`/projects/${id}/analysis`}>Open change reviews</Link></div></li>
        </ol>
      </section>}
      <nav className="tabs" aria-label="Project sections">{[{ id: "overview", label: "Overview", icon: FileText }, { id: "members", label: "Members", icon: Users }, ...(manage ? [{ id: "settings", label: "Settings", icon: Settings2 }] : [])].map(item => <button key={item.id} aria-current={tab === item.id ? "page" : undefined} className={tab === item.id ? "selected" : ""} onClick={() => setTab(item.id)}><item.icon size={16} />{item.label}</button>)}</nav>
      {tab === "overview" && <><ProjectProgress projectId={id} readOnly={!contribute} isSuperAdmin={session.user.is_admin} canReview={contribute && manage} /><div className="detail-grid project-overview-grid">
        <section className="panel" aria-labelledby="workflow-heading">
          <div className="section-heading"><h2 id="workflow-heading">Project tools</h2><span className="badge">Optional</span></div>
          <p className="subtle">Use these tools only when you need more detail. The recommended next step above is the normal starting point.</p>
          {!contribute && <p className="workflow-notice">{project.status === "archived" ? "This project is archived. You can inspect existing work; a lead or admin can restore it before changes are made." : project.status === "completed" ? "This project is marked completed/delivered and is read-only. A lead or admin can reopen it if delivery work resumes." : "Your reviewer role is read-only. You can inspect every step; ask a lead if you need to contribute."}</p>}
          <details className="workflow-reference"><summary>View all project tools</summary><ol className="workflow-steps workflow-card-grid">
            {[
              { title: "Upload source documents", description: "Add the project brief, requirements, or client communications. Open Documents and sources to upload a file or paste text.", href: "documents", action: contribute ? "Upload sources" : "View sources", note: "Start here if the project has no sources." },
              { title: "Draft and review requirements", description: "Turn source passages into requirement drafts, or revise existing drafts. Each requirement should cite its source.", href: "requirements", action: contribute ? "Work on requirements" : "View requirements", note: manage ? "You can review and approve draft revisions." : "A lead or admin approves your drafts." },
              { title: "Publish the agreed scope", description: "A baseline is a saved set of approved requirement revisions. Use it as the reference for delivery and change reviews.", href: "requirements#baselines", action: contribute && manage ? "Prepare a baseline" : "View approved scope", note: "A lead or admin selects approved revisions and publishes the baseline." },
              { title: "Compare a new request", description: "Paste a new client request and compare it with a published baseline. Use AI assistance or write your own evidence-backed proposal.", href: "analysis", action: "Open analysis", note: "Requires published scope; AI assistance also requires project consent." },
              { title: "Review finding proposals", description: "Inspect the request and supporting scope, then confirm, dismiss, or ask for clarification.", href: "analysis#findings", action: "Review findings", note: "A confirmed finding records your assessment; it does not change the agreed scope." },
              { title: "Add delivery evidence", description: "Record tasks and delivery artifacts, then link them to the requirements they support.", href: "evidence", action: contribute ? "Add delivery evidence" : "View delivery evidence", note: "Use a published baseline to inspect coverage and traceability." },
              { title: "Compare delivery with scope", description: "Compare the approved promise with linked development, test, pull request, deployment, and manual evidence.", href: "delivery-intelligence", action: "Review delivery", note: "Recommendations remain subject to human review; failed tests are surfaced as contradictions." },
              { title: "Check traceability", description: "See which agreed requirements have accepted, up-to-date tasks, tests, or code reviews linked to them.", href: "evidence#traceability", action: "Check coverage", note: "Missing evidence is a prompt to investigate, not proof the work is missing." },
              { title: "Share a review report", description: "Generate a saved snapshot of scope, findings, decisions, and evidence for stakeholders.", href: "evidence#reports", action: "Prepare report", note: "Download Markdown or CSV. Generate a new report when decisions change." },
            ].map((step, index) => <li key={step.title}>
              <span className="workflow-number" aria-hidden="true">{index + 1}</span>
              <div className="workflow-content"><h3>{step.title}</h3><p>{step.description}</p><p className="subtle">{step.note}</p><Link className="workflow-action" href={`/projects/${id}/${step.href}`}>{step.action}<ArrowRight size={16} aria-hidden="true" /></Link></div>
            </li>)}
          </ol></details>
          {!project.external_ai_consent && <div className="workflow-notice"><strong>Optional AI assistance is off</strong><p>You can upload sources, draft requirements, and record manual proposals. {manage ? "Enable external AI processing in Settings to use extraction and AI analysis." : "Ask a lead or admin to enable external AI processing if you need extraction or AI analysis."}</p>{manage && <button className="text-button" onClick={() => setTab("settings")}>Open AI settings</button>}</div>}
        </section>
        <aside className="panel project-access"><h2>Your project access</h2><dl><dt>Your role</dt><dd className="role-label">{project.role}</dd><dt>Created</dt><dd>{new Date(project.created_at).toLocaleDateString()}</dd><dt>Visibility</dt><dd><ShieldCheck size={14} /> Project members</dd></dl><p>{project.member_count} people have access.</p><button className="text-button" onClick={() => setTab("members")}>View members</button><p className="subtle">Project membership gives you access to these workflows. Specific work assignments should be agreed with your project lead.</p></aside>
      </div></>}
      {tab === "members" && <section className="panel"><div className="section-heading"><h2>People with access</h2><span className="count">{members.length}</span></div><p className="subtle">Leads manage scope and access. Members contribute. Reviewers can view only.</p><div className="table-scroll"><table><thead><tr><th>Person</th><th>Role</th>{manage && <th><span className="sr-only">Actions</span></th>}</tr></thead><tbody>{members.map(member => <tr key={member.user_id}><td><strong>{member.display_name}</strong><small>{member.email}{!member.is_active && " · Inactive"}</small></td><td>{manage ? <select aria-label={`Role for ${member.display_name}`} value={member.role} disabled={busy} onChange={e => mutate(`/projects/${id}/members/${member.user_id}`, "PATCH", { role: e.target.value })}><option value="lead">Lead</option><option value="member">Member</option><option value="reviewer">Reviewer</option></select> : <span className="badge">{member.role}</span>}</td>{manage && <td><button className="text-button danger" disabled={busy} onClick={() => { if (window.confirm(`Remove ${member.display_name} from this project?`)) void mutate(`/projects/${id}/members/${member.user_id}`, "DELETE"); }}>Remove</button></td>}</tr>)}</tbody></table></div>{manage && <form className="member-form" onSubmit={add}><label>Workspace user’s email<input name="email" type="email" required placeholder="teammate@company.com" /></label><label>Role<select name="role" defaultValue="member"><option value="member">Member</option><option value="reviewer">Reviewer</option><option value="lead">Lead</option></select></label><button className="primary" disabled={busy}>Add member</button><p className="subtle">The user must already have a workspace account.</p></form>}</section>}
      {tab === "settings" && manage && <>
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
      </>}
    </>}</>;
}
