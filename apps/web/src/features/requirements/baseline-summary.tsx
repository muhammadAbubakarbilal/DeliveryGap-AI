"use client";

import { useEffect, useState } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";

type Citation = components["schemas"]["BaselineCitation"];
type Baseline = components["schemas"]["BaselineOut"];

export function BaselineSummary({ projectId, baseline, showTechnicalReferences = false }: { projectId: string; baseline: Baseline; showTechnicalReferences?: boolean }) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<Citation[] | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    api<Citation[]>(`/projects/${projectId}/baselines/${baseline.id}/citations`, { signal: controller.signal })
      .then(setItems).catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [projectId, baseline.id, open, retry]);
  return <details onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Approved scope · Version {baseline.number} · {baseline.items.length} requirements</summary>
    <p>Published {new Date(baseline.created_at).toLocaleDateString()}. These saved requirements do not change when new drafts are edited.</p>
    {error ? <p role="alert">{error} <button onClick={() => { setError(""); setRetry(n => n + 1); }}>Retry saved scope</button></p>
      : !items ? <p role="status">Loading the saved agreement…</p>
      : <ul>{items.map(item => <li key={item.requirement_version_id}><strong>{item.requirement_code} · {item.title}</strong><p>{item.content}</p></li>)}</ul>}
    {showTechnicalReferences && <details><summary>Technical revision references</summary><ul>{baseline.items.map(item => <li key={item.requirement_version_id}>{item.requirement_code} · {item.requirement_version_id}</li>)}</ul></details>}
  </details>;
}
