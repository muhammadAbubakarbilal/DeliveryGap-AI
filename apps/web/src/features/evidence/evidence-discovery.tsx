"use client";

import { DecisionSection, EmptyState } from "@/components/shared/information-design";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { processingLabel } from "@/lib/utils/workflow-language";
import { useSession } from "@/components/layout/shell";

type Operation = components["schemas"]["OperationOut"];
type Suggestion = {
  artifact_id: string;
  explanation: string;
  quote: string;
  link_id?: string;
  artifact_title?: string;
  artifact_kind?: string;
  artifact_external_id?: string;
  artifact_status?: string;
  link_review_status?: string;
  link_revision?: number;
};

export function EvidenceDiscovery({ projectId, baselineId, requirements, canWrite }: {
  projectId: string; baselineId: string;
  requirements: { requirement_version_id: string; requirement_code: string }[];
  canWrite: boolean;
}) {
  const session = useSession();
  const base = `/projects/${projectId}`;
  const [selected, setSelected] = useState("");
  const [runs, setRuns] = useState<Operation[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const requirementId = requirements.some(r => r.requirement_version_id === selected) ? selected : requirements[0]?.requirement_version_id ?? "";
  const [retryKeys] = useState(() => new Map<string, string>());
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();
    async function refresh() {
      try {
        const operations = await api<Operation[]>(`${base}/operations?kind=evidence_discovery`, { signal: controller.signal });
        if (active) {
          setRuns(operations);
          setLoading(false);
          if (operations.some(operation => operation.status === "queued" || operation.status === "running")) {
            timer = setTimeout(() => void refresh(), 3000);
          }
        }
      } catch (e) { if (active) { setError(message(e)); setLoading(false); } }
    }
    void refresh();
    return () => { active = false; clearTimeout(timer); controller.abort(); };
  }, [base, refresh]);
  async function discover() {
    setBusy(true); setError("");
    try {
      const row = await api<Operation>(`${base}/evidence-discovery`, {
        method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ baseline_id: baselineId, requirement_version_id: requirementId }),
      }, session.csrf_token);
      setRuns(current => [row, ...current]);
      setRefresh(value => value + 1);
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  async function retryDiscovery(operationId: string) {
    setBusy(true); setError("");
    const key = retryKeys.get(operationId) ?? crypto.randomUUID();
    retryKeys.set(operationId, key);
    try {
      await api<Operation>(`${base}/operations/${operationId}/retry`, {
        method: "POST", body: "{}", headers: { "Idempotency-Key": key },
      }, session.csrf_token);
      retryKeys.delete(operationId);
      setRefresh(value => value + 1);
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  return <section className="panel"><h2>Discover related evidence</h2>
    <p>Find development work that may support your approved requirements. You review suggested links before they count as accepted evidence.</p>
    {error && <p role="alert" className="alert">{error}</p>}
    <label>Approved requirement<select value={requirementId} onChange={e => setSelected(e.target.value)}>
      {!requirements.length && <option value="">Select a baseline first</option>}
      {requirements.map(row => <option key={row.requirement_version_id} value={row.requirement_version_id}>{row.requirement_code}</option>)}
    </select></label>
    {!requirements.length && <p className="workflow-notice">Publish an approved scope baseline before looking for related delivery records. <Link href={`${base}/requirements#baselines`}>Review requirements →</Link></p>}
    <button disabled={!canWrite || !requirementId || busy} onClick={() => void discover()}>Discover evidence with AI</button>
    <p><Link href={`${base}/evidence#traceability`}>Accept or reject suggested links in Traceability</Link></p>
    {loading && <p role="status">Loading discovery history…</p>}
    {!loading && !runs.length && <EmptyState title="Find evidence worth reviewing">Choose approved requirements and run discovery. Suggestions will appear here with the artifact, supporting excerpt and reason for the match.</EmptyState>}
    {runs.filter(run => !run.result?.baseline_id || run.result.baseline_id === baselineId).map(run => <article key={run.id} className="source-row"><div>
      <h3>Evidence search · {processingLabel(run.status)}</h3><p role={["queued", "running"].includes(run.status) ? "status" : undefined}>{run.error ?? String(run.result?.inference ?? "Waiting for the worker")}</p>
      {((run.result?.suggestions ?? []) as Suggestion[]).map((item, idx) => <div key={item.link_id ?? item.artifact_id ?? idx}><h4>{item.artifact_kind ? item.artifact_kind.replaceAll("_", " ") + " · " : ""}{item.artifact_title ?? item.artifact_external_id ?? "Suggested delivery record"}</h4>{item.artifact_external_id && <p><small>{item.artifact_external_id} · {(item.artifact_status ?? "Status not provided").replaceAll("_", " ")}</small></p>}<DecisionSection title="Why this may be relevant"><p>{item.explanation}</p></DecisionSection><DecisionSection title="Supporting excerpt"><blockquote>{item.quote}</blockquote></DecisionSection>{item.link_review_status && <p className="subtle">Link status: {item.link_review_status.replaceAll("_", " ")} (review in Traceability)</p>}</div>)}
      {run.status === "succeeded" && !(run.result?.suggestions as unknown[])?.length && <p>No related evidence was proposed. This does not establish missing implementation.</p>}
      {canWrite && run.status === "failed" && run.attempts !== undefined && run.attempts < 3 && (
        <button disabled={busy} onClick={() => void retryDiscovery(run.id)}>Retry discovery</button>
      )}
      {run.status === "failed" && run.attempts !== undefined && run.attempts >= 3 && (
        <p className="subtle">Retry limit reached. Start a new discovery run.</p>
      )}
    </div></article>)}
  </section>;
}
