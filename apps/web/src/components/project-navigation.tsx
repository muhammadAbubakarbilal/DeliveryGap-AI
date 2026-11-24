"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { api, type Project } from "@/lib/api";
import { ArrowDown } from "lucide-react";

const subscribeHash = (notify: () => void) => {
  window.addEventListener("hashchange", notify);
  return () => window.removeEventListener("hashchange", notify);
};

export function ProjectNavigation({ projectId, bottom = false }: { projectId: string; bottom?: boolean }) {
  const pathname = usePathname();
  const hash = useSyncExternalStore(subscribeHash, () => window.location.hash, () => "");
  const base = `/projects/${projectId}`;
  const [context, setContext] = useState<{ id: string; name: string } | null>(null);
  useEffect(() => {
    if (bottom) return;
    const controller = new AbortController();
    api<Project>(base, { signal: controller.signal }).then(project => {
      if (!controller.signal.aborted) setContext({ id: projectId, name: project.name });
    }).catch(() => { if (!controller.signal.aborted) setContext(null); });
    return () => controller.abort();
  }, [base, projectId, bottom, pathname]);

  const primary = [
    { path: base, label: "Overview" },
    { path: `${base}/documents`, label: "Sources" },
    { path: `${base}/requirements`, label: "Agreed scope" },
    { path: `${base}/analysis`, label: "Change reviews" },
    { path: `${base}/evidence`, label: "Delivery" },
    { path: `${base}/evidence#reports`, label: "Reports" },
  ];
  const tools = [
    {
      title: "Scope and reviews",
      paths: [
        ["requirements#baselines", "Publish the agreed scope"],
        ["analysis#findings", "Review change proposals"],
        ["approvals", "Project approvals"],
      ],
    },
    {
      title: "Delivery and planning",
      paths: [
        ["integrations", "Connected services"],
        ["github", "GitHub evidence"],
        ["tasks", "Tasks and milestones"],
        ["delivery-intelligence", "Compare delivery with scope"],
        ["evidence#traceability", "Evidence coverage"],
        ["risks", "Risks and attention"],
        ["scenarios", "Scenario planning"],
        ["recovery", "Recovery planning"],
        ["activity", "Project activity"],
      ],
    },
    {
      title: "AI and evaluation tools",
      paths: [
        ["assistant", "Ask about this project"],
        ["evaluation-lab", "Evaluation Lab"],
        ["ai-inspector", "AI Inspector"],
      ],
    },
  ];
  const isDocumentDetail = pathname.startsWith(`${base}/documents/`);
  function isCurrent(path: string) {
    if (path === base) return pathname === base;
    const [route, anchor] = path.slice(base.length + 1).split("#");
    if (pathname !== `${base}/${route}`) return false;
    return anchor ? hash === `#${anchor}` : !hash || (route === "requirements" && hash === "#baselines");
  }
  const currentPrimary = isDocumentDetail ? primary[1] : primary.find(item => isCurrent(item.path));
  const workflow = [
    { path: `${base}/documents`, short: "sources" },
    { path: `${base}/requirements`, short: "requirements" },
    { path: `${base}/analysis`, short: "change requests" },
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

  return <div className={bottom ? "project-navigation project-navigation-bottom" : "project-navigation"}>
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
            aria-current={currentPrimary?.path === item.path ? "page" : undefined}
          >{item.label}</Link>)}
        </div>
        <details className="project-navigation-menu">
          <summary>More project tools <ArrowDown size={16} aria-hidden="true" /></summary>
          <div className="project-navigation-sections">
            {tools.map(group => <div className="navigation-group" key={group.title}>
              <strong>{group.title}</strong>
              {group.paths.map(([path, label]) => {
                const href = `${base}/${path}`;
                return <Link key={path} href={href} aria-current={isCurrent(href) ? "page" : undefined}>{label}</Link>;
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
  </div>;
}
