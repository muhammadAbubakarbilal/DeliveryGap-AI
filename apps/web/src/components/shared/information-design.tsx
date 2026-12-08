import Link from "next/link";
import type { ReactNode } from "react";

/** A consistent reading order for evidence-backed decisions. */
export function DecisionSection({ title, children }: { title: string; children: ReactNode }) {
  return <section className="decision-section"><h4>{title}</h4><div>{children}</div></section>;
}

export function EmptyState({ title, children, href, action }: {
  title: string; children: ReactNode; href?: string; action?: string;
}) {
  return <div className="guided-empty"><h3>{title}</h3><p>{children}</p>
    {href && action && <Link className="workflow-action" href={href}>{action} →</Link>}
  </div>;
}

export function WorkflowIntroduction() {
  return <details className="workflow-introduction"><summary>Explore how DeliveryGap AI works</summary>
    <ol><li><strong>Agree the promise.</strong> Add source documents, review requirements and publish the agreed scope.</li>
      <li><strong>Review what changes.</strong> Compare new client requests with that agreement before making commitments.</li>
      <li><strong>Check the evidence.</strong> Connect delivery records, investigate risks and approve the next actions.</li></ol>
    <p>AI assistance is optional. You remain in control of approvals and project decisions.</p>
  </details>;
}

/** Text-only rendering: never interpret HTML, links or executable provider content. */
export function ReportContent({ text }: { text: string }) {
  return <div className="report-document">{text.split(/\r?\n\s*\r?\n/).map((block, index) => {
    const lines = block.split(/\r?\n/);
    return <div key={index} className="report-block">{lines.map((line, row) => {
      if (/^#{1,2} /.test(line)) return <h3 key={row}>{line.replace(/^#+ /, "")}</h3>;
      if (/^#{3,6} /.test(line)) return <h4 key={row}>{line.replace(/^#+ /, "")}</h4>;
      return <p key={row}>{line}</p>;
    })}</div>;
  })}</div>;
}
