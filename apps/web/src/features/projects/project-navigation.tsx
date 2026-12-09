"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { api, type Project } from "@/lib/api";
import { useSession } from "@/components/layout/shell";
import { ArrowDown } from "lucide-react";

type ProjectContext = { id: string; name: string; role: Project["role"]; data: Project } | null;

const toolDescriptions: Record<string, string> = {
  scenarios: "Try how a task delay, removing a task, clearing a blocker, or adding capacity could change the delivery plan. It does not change tasks.",
  recovery: "Propose actions for an open delivery risk. A lead reviews the proposal; approval and creating a task are separate steps.",
  "evaluation-lab": "Compare how well different AI search methods find requirements using reviewed examples. Use it to check search quality, not for routine project decisions.",
  "ai-inspector": "Look into how an AI result was produced or why an AI run failed. Use this when troubleshooting, not for everyday project reviews.",
  "requirements#quality-checks": "Check requirement quality with advisory AI findings. These checks do not edit requirements or approved scope.",
};

const ProjectDataContext = createContext<ProjectContext>(null);

/** Consume the project record already fetched by the nearest ProjectNavigation. */
export function useProjectData(): ProjectContext {
  return useContext(ProjectDataContext);
}

const subscribeHash = (notify: () => void) => {
  window.addEventListener("hashchange", notify);
  return () => window.removeEventListener("hashchange", notify);
};

export function ProjectNavigation({ projectId, bottom = false }: { projectId: string; bottom?: boolean }) {
  const session = useSession();
  const pathname = usePathname();
  const hash = useSyncExternalStore(subscribeHash, () => window.location.hash, () => "");
  const base = `/projects/${projectId}`;
  const [context, setContext] = useState<ProjectContext>(null);
  useEffect(() => {
    if (bottom) return;
    const controller = new AbortController();
    api<Project>(base, { signal: controller.signal }).then(project => {
      if (!controller.signal.aborted) setContext({ id: projectId, name: project.name, role: project.role, data: project });
    }).catch(() => { if (!controller.signal.aborted) setContext(null); });
    return () => controller.abort();
  }, [base, projectId, bottom]);

  const primary = [
    { path: base, label: "Overview" },
    { path: `${base}/requirements`, label: "Agreed scope" },
    { path: `${base}/analysis`, label: "Change requests" },
    { path: `${base}/approvals`, label: "Review queue" },
    { path: `${base}/evidence#reports`, label: "Reports" },
  ];
  const tools: { title: string; paths: { path: string; label: string }[] }[] = [
    {
      title: "Project setup",
      paths: [
        { path: "documents", label: "Sources" },
        { path: "integrations", label: "Jira & Google Drive" },
        { path: "github", label: "GitHub" },
        { path: "#members", label: "Members" },
        { path: "#settings", label: "Project settings" },
      ],
    },
    {
      title: "Delivery and planning",
      paths: [
        { path: "evidence", label: "Delivery evidence" },
        { path: "promise-vs-reality", label: "Delivery status" },
        { path: "delivery-intelligence", label: "Evidence assessment" },
        { path: "risks", label: "Risks" },
        { path: "recovery", label: "Recovery" },
        { path: "activity", label: "Activity" },
        { path: "tasks", label: "Tasks & milestones" },
        { path: "scenarios", label: "Scenarios" },
      ],
    },
    {
      title: "AI & diagnostics",
      paths: [
        { path: "requirements#quality-checks", label: "Requirement quality checks" },
        { path: "assistant", label: "Project Assistant" },
        { path: "evaluation-lab", label: "Evaluation Lab" },
        { path: "ai-inspector", label: "AI Inspector" },
      ],
    },
  ];
  const visibleTools = tools
    .map(group => {
      if (group.title === "Project setup") {
        const canManageSettings = session.user.is_admin || (context?.id === projectId && context.role === "lead");
        return {
          ...group,
          paths: group.paths.filter(({ path }) => path !== "#settings" || canManageSettings),
        };
      }
      if (group.title !== "AI & diagnostics") return group;
      const isLead = context?.id === projectId && context.role === "lead";
      const isReviewer = context?.id === projectId && context.role === "reviewer";
      const canEvaluate = session.user.is_admin || isLead || isReviewer;
      const canInspect = session.user.is_admin || isLead;
      const paths = group.paths.filter(({ path }) => (
        path === "assistant"
        || (path === "requirements#quality-checks" && canEvaluate)
        || (path === "evaluation-lab" && canEvaluate)
        || (path === "ai-inspector" && canInspect)
      ));
      return {
        ...group,
        paths,
      };
    })
    .filter(group => group.paths.length > 0);
  const isDocumentDetail = pathname.startsWith(`${base}/documents/`);
  function isCurrent(path: string) {
    const [route, anchor] = path.slice(base.length + 1).split("#");
    const target = `${base}/${route}`;
    if (anchor) return pathname === target && hash === `#${anchor}`;
    return pathname === target || pathname.startsWith(`${target}/`);
  }
  function isRouteOrNested(route: string) {
    return pathname === route || pathname.startsWith(`${route}/`);
  }
  const isReportsRoute = pathname === `${base}/evidence` && hash === "#reports";
  const currentPrimary = pathname === base && !["#members", "#settings"].includes(hash) ? primary[0]
    : isRouteOrNested(`${base}/requirements`) ? primary[1]
    : isRouteOrNested(`${base}/analysis`) ? primary[2]
    : isRouteOrNested(`${base}/approvals`) ? primary[3]
    : isReportsRoute ? primary[4]
    : undefined;
  const specialistRoutes = [
    `${base}/documents`,
    `${base}/evidence`,
    `${base}/tasks`,
    `${base}/scenarios`,
    `${base}/integrations`,
    `${base}/github`,
    `${base}/promise-vs-reality`,
    `${base}/delivery-intelligence`,
    `${base}/risks`,
    `${base}/recovery`,
    `${base}/activity`,
    `${base}/assistant`,
    `${base}/evaluation-lab`,
    `${base}/ai-inspector`,
  ];
  const isSpecialistRoute = specialistRoutes.some(route => isRouteOrNested(route))
    || (pathname === `${base}/requirements` && hash === "#quality-checks");
  const isProjectSetupRoute = pathname === base && ["#members", "#settings"].includes(hash);
  const workflow = [
    { path: `${base}/documents`, short: "sources" },
    { path: `${base}/requirements`, short: "requirements" },
    { path: `${base}/analysis`, short: "change requests" },
    { path: `${base}/approvals`, short: "review queue" },
    { path: `${base}/evidence`, short: "delivery evidence" },
    { path: `${base}/evidence#reports`, short: "reports" },
  ];
  const workflowIndex = isDocumentDetail ? 0 : workflow.findIndex(item =>
    item.path.includes("#") ? pathname + hash === item.path : pathname === item.path && !(item.path === `${base}/evidence` && hash === "#reports"),
  );
  const previous = isDocumentDetail
    ? { href: `${base}/documents`, label: "all sources" }
    : workflowIndex > 0 ? { href: workflow[workflowIndex - 1].path, label: workflow[workflowIndex - 1].short } : null;
  const next = workflowIndex >= 0 && workflowIndex < workflow.length - 1
    ? { href: workflow[workflowIndex + 1].path, label: workflow[workflowIndex + 1].short }
    : null;

  return <ProjectDataContext value={context}><div className={bottom ? "project-navigation project-navigation-bottom" : "project-navigation"}>
    {!bottom && <>
      {context?.id === projectId && <p className="project-context"><span>Current project</span><strong>{context.name}</strong></p>}
      <div className="project-breadcrumbs">
        <Link href="/projects">All projects</Link><span aria-hidden="true">/</span>
        <Link href={base} aria-current={pathname === base ? "page" : undefined}>Project overview</Link>
        {isDocumentDetail && <><span aria-hidden="true">/</span><Link href={`${base}/documents`}>All sources</Link><span aria-hidden="true">/</span><span>Source viewer</span></>}
      </div>
      <nav className="project-workflow-navigation" aria-label="Project workflow">
        <div className="project-primary-navigation">
          {primary.map(item => <Link
            key={item.path}
            href={item.path}
            className={currentPrimary?.path === item.path ? "is-active" : undefined}
            aria-current={currentPrimary?.path === item.path ? "page" : undefined}
          >{item.label}</Link>)}
        </div>
        <details className="project-navigation-menu" open={isSpecialistRoute || isProjectSetupRoute ? true : undefined}>
          <summary className={isSpecialistRoute ? "is-active" : undefined}>More project tools <ArrowDown size={16} aria-hidden="true" /></summary>
          <div className="project-navigation-sections">
            {visibleTools.map(group => <div className="navigation-group" key={group.title}>
              <strong>{group.title}</strong>
              {group.paths.map(({ path, label }) => {
                const href = path.startsWith("#") ? `${base}${path}` : `${base}/${path}`;
                const current = path.startsWith("#")
                  ? pathname === base && hash === path
                  : isCurrent(href);
                const exact = pathname === href.split("#")[0] && (!href.includes("#") || hash === href.slice(href.indexOf("#")));
                const description = toolDescriptions[path];
                const descriptionId = `project-tool-description-${path}`;
                return <Link
                  key={path}
                  href={href}
                  className={`${current ? "is-active " : ""}${description ? "project-navigation-tool-link" : ""}`.trim() || undefined}
                  aria-current={current ? exact ? "page" : "location" : undefined}
                  aria-label={description ? label : undefined}
                  aria-describedby={description ? descriptionId : undefined}
                >
                  {label}
                  {description && <>
                    <span id={descriptionId} className="sr-only">{description}</span>
                    <span className="project-tool-tooltip" aria-hidden="true">{description}</span>
                  </>}
                </Link>;
              })}
            </div>)}
          </div>
        </details>
      </nav>
    </>}
    {bottom && pathname !== base && <nav className="project-step-links" aria-label="Continue project workflow">
      {previous && <Link href={previous.href}>Back to {previous.label}</Link>}
      {next ? <Link className="project-next-link" href={next.href}>Next: {next.label} →</Link> : <Link className="project-next-link" href={base}>Return to project overview →</Link>}
    </nav>}
  </div></ProjectDataContext>;
}
