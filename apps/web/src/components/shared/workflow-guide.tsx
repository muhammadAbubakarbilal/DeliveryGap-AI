import Link from "next/link";

export function WorkflowGuide({ title, children, prerequisite, href, action }: {
  title: string; children: React.ReactNode; prerequisite: string; href: string; action: string;
}) {
  return <aside className="workflow-guide" aria-label={title}>
    <div><strong>{title}</strong><p>{children}</p><small>{prerequisite}</small></div>
    <Link className="workflow-action" href={href}>{action} <span aria-hidden="true">→</span></Link>
  </aside>;
}
