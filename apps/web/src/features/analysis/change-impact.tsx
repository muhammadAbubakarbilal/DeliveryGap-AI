"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";
import { api, invalidateCache, message, updateCache } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

type Impact = components["schemas"]["ImpactOut"];
type Commercial = components["schemas"]["CommercialImpactOut"];

export function ChangeImpact({
  projectId,
  findingId,
  canReview,
}: {
  projectId: string;
  findingId: string;
  canReview: boolean;
}) {
  const session = useSession();
  const [data, setData] = useState<Impact | null>(null);
  const [commercial, setCommercial] = useState<Commercial | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [explaining, setExplaining] = useState(false);
  const keys = useRef(new Map<string, string>());
  const path = `/projects/${projectId}/findings/${findingId}/impact`;
  const commercialPath = path.replace(/\/impact$/, "/commercial-impact");

  async function load() {
    setBusy(true);
    setError("");
    try {
      const [impact, finances] = await Promise.all([
        api<Impact>(path),
        api<Commercial>(commercialPath),
      ]);
      setData(impact);
      setCommercial(finances);
    } catch (value) {
      setError(message(value));
    } finally {
      setBusy(false);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!data) return;
    const form = new FormData(event.currentTarget);
    const body = JSON.stringify({
      notes: form.get("notes"),
      expected_revision: data.latest_revision,
    });
    const key = keys.current.get(body) ?? crypto.randomUUID();
    keys.current.set(body, key);
    setBusy(true);
    setError("");
    try {
      await api(
        path,
        { method: "POST", body, headers: { "Idempotency-Key": key } },
        session.csrf_token,
      );
      keys.current.delete(body);
      invalidateCache(path);
      await load();
    } catch (value) {
      setError(message(value));
    } finally {
      setBusy(false);
    }
  }

  async function saveCommercial(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!commercial) return;
    const form = new FormData(event.currentTarget);
    const body = JSON.stringify({
      estimated_hours: form.get("estimated_hours") || null,
      approved_change_fee: form.get("approved_change_fee") || null,
      assumptions: form.get("assumptions"),
      expected_revision: commercial.latest_revision,
    });
    const key = keys.current.get(path + body) ?? crypto.randomUUID();
    keys.current.set(path + body, key);
    setBusy(true);
    setError("");
    try {
      const updated = await api<Commercial>(
        commercialPath,
        { method: "POST", body, headers: { "Idempotency-Key": key } },
        session.csrf_token,
      );
      updateCache(commercialPath, updated);
      keys.current.delete(path + body);
      await load();
    } catch (value) {
      setError(message(value));
    } finally {
      setBusy(false);
    }
  }

  async function explainCommercial() {
    setExplaining(true);
    setError("");
    const abort = new AbortController();
    try {
      await api(
        `${commercialPath}/explanation`,
        { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() } },
        session.csrf_token,
      );
      for (let attempt = 0; attempt < 30; attempt += 1) {
        await new Promise<void>((resolve, reject) => {
          const t = window.setTimeout(resolve, 2000);
          abort.signal.addEventListener("abort", () => { window.clearTimeout(t); reject(new DOMException("Aborted", "AbortError")); }, { once: true });
        });
        const latest = await api<Commercial>(commercialPath, { signal: abort.signal });
        setCommercial(latest);
        if (!["queued", "running"].includes(latest.ai_explanation_status)) {
          if (latest.ai_explanation_status !== "completed") {
            throw new Error(
              latest.ai_generation_warning ?? "AI explanation could not be generated.",
            );
          }
          return;
        }
      }
      throw new Error("AI explanation is still processing. Refresh the assessment shortly.");
    } catch (value) {
      if (value instanceof DOMException && value.name === "AbortError") return;
      setError(message(value));
    } finally {
      setExplaining(false);
      abort.abort();
    }
  }

  async function explainImpact() {
    setExplaining(true);
    setError("");
    const abort = new AbortController();
    try {
      await api(
        `${path}/explanation`,
        { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() } },
        session.csrf_token,
      );
      for (let attempt = 0; attempt < 30; attempt += 1) {
        await new Promise<void>((resolve, reject) => {
          const t = window.setTimeout(resolve, 2000);
          abort.signal.addEventListener("abort", () => { window.clearTimeout(t); reject(new DOMException("Aborted", "AbortError")); }, { once: true });
        });
        const latest = await api<Impact>(path, { signal: abort.signal });
        setData(latest);
        if (!["queued", "running"].includes(latest.ai_explanation_status)) {
          if (latest.ai_explanation_status !== "completed") {
            throw new Error(
              latest.ai_generation_warning ?? "AI impact interpretation could not be generated.",
            );
          }
          return;
        }
      }
      throw new Error("AI impact interpretation is still processing. Refresh the assessment shortly.");
    } catch (value) {
      if (value instanceof DOMException && value.name === "AbortError") return;
      setError(message(value));
    } finally {
      setExplaining(false);
      abort.abort();
    }
  }

  return (
    <details
      onToggle={event => {
        if (event.currentTarget.open && !data && !busy) void load();
      }}
    >
      <summary>Delivery impact & manager assessment</summary>
      {error && (
        <p role="alert">
          {error}
          <button onClick={() => void load()}>Refresh impact</button>
        </p>
      )}
      {busy && <p role="status">Loading or saving assessment…</p>}
      {data && (
        <>
          <p>{data.advisory}</p>
          <p>AI impact interpretation status: {data.ai_explanation_status}</p>
          {data.ai_explanation && <p><strong>AI interpretation:</strong> {data.ai_explanation}</p>}
          {data.ai_generation_warning && <p role="status">{data.ai_generation_warning}</p>}
          {canReview && data.ai_explanation_status !== "queued" && data.ai_explanation_status !== "running" && (
            <button type="button" disabled={busy || explaining} onClick={() => void explainImpact()}>
              {explaining ? "Generating AI impact interpretation…" : "Generate AI impact interpretation"}
            </button>
          )}
          {explaining && <p role="status">AI interpretation is separate from the deterministic dependency links and does not create estimates.</p>}
          <p>Related requirement: {data.requirement_version_id ?? "No requirement cited"}</p>
          <ul>
            {data.tasks.map(task => (
              <li key={task.id}>
                <Link href={`/projects/${projectId}/tasks`}>{task.title}</Link> · {task.status} ·{" "}
                {task.due_date ?? "No due date"}
                {task.depends_on_id && ` · Depends on task ${task.depends_on_id}`}
              </li>
            ))}
          </ul>
          {!data.tasks.length && (
            <p>
              No accepted current task links found. Inspect the project before concluding whether
              work is affected.
            </p>
          )}
          <p>Related milestones: {data.milestones.join(", ") || "None linked"}</p>
          {canReview && (
            <form key={data.latest_revision} onSubmit={save}>
              <label>
                Manager impact assessment
                <textarea
                  name="notes"
                  required
                  maxLength={4000}
                  defaultValue={data.history[0]?.notes ?? ""}
                  placeholder="Record affected work, assumptions, team estimates and questions to clarify."
                />
              </label>
              <button disabled={busy}>Save assessment revision</button>
            </form>
          )}
          <details>
            <summary>Assessment history ({data.history.length})</summary>
            {data.history.map(row => (
              <div key={row.id}>
                <p>{row.notes}</p>
                <small>
                  Revision {row.revision} · Reviewer {row.actor_id} ·{" "}
                  {new Date(row.created_at).toLocaleString()}
                </small>
              </div>
            ))}
          </details>
          {commercial && (
            <details>
              <summary>Commercial exposure</summary>
              <p>{commercial.explanation}</p>
              {commercial.missing_inputs.length ? (
                <p>Missing inputs: {commercial.missing_inputs.join(", ")}</p>
              ) : (
                <p>
                  Cost exposure: {commercial.cost_exposure} · Billable exposure:{" "}
                  {commercial.billable_exposure} · Margin impact: {commercial.margin_impact}
                </p>
              )}
              {commercial.ai_explanation && (
                <p>
                  AI explanation (configured provider): {commercial.ai_explanation}
                </p>
              )}
              <p>AI explanation status: {commercial.ai_explanation_status}</p>
              {commercial.ai_generation_warning && (
                <p role="status">{commercial.ai_generation_warning}</p>
              )}
              {canReview && commercial.latest_revision > 0 && (
                <button
                  type="button"
                  disabled={busy || explaining}
                  onClick={() => void explainCommercial()}
                >
                  {explaining ? "Generating AI explanation…" : "Generate AI explanation"}
                </button>
              )}
              {explaining && (
                <p role="status">
                  AI is preparing a separate explanation; deterministic financial calculations
                  remain unchanged.
                </p>
              )}
              {canReview && (
                <form onSubmit={saveCommercial}>
                  <div className="form-grid">
                    <label>
                      Estimated additional hours
                      <input
                        name="estimated_hours"
                        type="number"
                        min="0"
                        step="0.25"
                        defaultValue={commercial.estimated_hours?.toString() ?? ""}
                      />
                    </label>
                    <label>
                      Approved change fee
                      <input
                        name="approved_change_fee"
                        type="number"
                        min="0"
                        step="0.01"
                        defaultValue={commercial.approved_change_fee?.toString() ?? ""}
                      />
                    </label>
                  </div>
                  <label>
                    Calculation assumptions
                    <textarea
                      name="assumptions"
                      maxLength={4000}
                      defaultValue={commercial.history[0]?.assumptions ?? ""}
                      placeholder="Record the source of the hours and fee."
                    />
                  </label>
                  <button disabled={busy}>Save commercial assessment</button>
                </form>
              )}
            </details>
          )}
        </>
      )}
    </details>
  );
}
