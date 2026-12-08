"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

// ---------------------------------------------------------------------------
// Local types (typed against backend schemas)
// ---------------------------------------------------------------------------

type Baseline = components["schemas"]["BaselineOut"];

type DimensionStatus = "good" | "warning" | "critical" | "insufficient_data";

interface DeliveryDimension {
  name: string;
  status: DimensionStatus;
  score_pct: number | null;
  explanation: string;
  record_count: number;
  detail_url: string;
}

interface DeliveryRadar {
  scope_coverage: DeliveryDimension;
  evidence_quality: DeliveryDimension;
  verification_status: DeliveryDimension;
  change_exposure: DeliveryDimension;
  unresolved_risks: DeliveryDimension;
  calculated_at: string;
  baseline_id: string;
  baseline_number: number;
  run_id: string | null;
}

interface CommitmentSummary {
  project_id: string;
  project_name: string;
  baseline_id: string;
  baseline_number: number;
  baseline_created_at: string;
  total_approved_requirements: number;
  requirements_with_evidence: number;
  requirements_without_evidence: number;
  requirements_needing_verification: number;
  open_high_priority_findings: number;
}

interface EvidenceItem {
  artifact_id: string;
  external_id: string;
  title: string;
  kind: string;
  status: string;
  provider: string;
  url: string | null;
  updated_at: string;
  is_stale: boolean;
  stale_reason: string;
}

type RequirementAssessment =
  | "supported"
  | "partially_supported"
  | "not_supported"
  | "unverified"
  | "contradictory_evidence"
  | "stale_evidence"
  | "needs_human_review";

interface PromiseRow {
  requirement_id: string;
  requirement_code: string;
  requirement_version_id: string;
  title: string;
  content: string;
  acceptance_criteria: string;
  baseline_number: number;
  source_document_id: string | null;
  evidence: EvidenceItem[];
  assessment: RequirementAssessment;
  assessment_explanation: string;
  delivery_finding_id: string | null;
  delivery_run_id: string | null;
}

interface PromiseVsRealityPage {
  items: PromiseRow[];
  total: number;
  page: number;
  baseline_id: string;
  baseline_number: number;
}

interface TimelineEvent {
  event_id: string;
  kind: string;
  title: string;
  occurred_at: string;
  actor_display: string | null;
  related_requirement_code: string | null;
  new_state: string | null;
  detail_url: string;
}

interface TimelinePage {
  items: TimelineEvent[];
  total: number;
  page: number;
}

interface TraceabilityRow {
  requirement_id: string;
  requirement_code: string;
  requirement_version_id: string;
  title: string;
  baseline_number: number;
  jira_issues: string[];
  implementation_evidence: EvidenceItem[];
  verification_evidence: EvidenceItem[];
  status: RequirementAssessment;
  evidence_gaps: string[];
}

interface TraceabilityPageOut {
  items: TraceabilityRow[];
  total: number;
  page: number;
  baseline_id: string;
}

type FreshnessStatus = "current" | "stale" | "invalidated" | "conflicting" | "missing" | "needs_human_review";

interface FreshnessItem {
  artifact_id: string;
  external_id: string;
  title: string;
  kind: string;
  provider: string;
  url: string | null;
  current_status: string;
  freshness: FreshnessStatus;
  freshness_reason: string;
  last_updated: string;
  requirement_version_id: string;
  requirement_code: string;
  link_id: string;
}

interface FreshnessPageOut {
  items: FreshnessItem[];
  total: number;
  page: number;
  baseline_id: string;
}

interface ExecutiveBrief {
  project_id: string;
  project_name: string;
  baseline_id: string;
  baseline_number: number;
  generated_at: string;
  total_requirements: number;
  supported_count: number;
  partially_supported_count: number;
  not_supported_count: number;
  unverified_count: number;
  scope_change_summary: string;
  confirmed_findings_count: number;
  pending_findings_count: number;
  evidence_gaps_count: number;
  stale_evidence_count: number;
  open_critical_risks: number;
  open_high_risks: number;
  decisions_required: string[];
  recommended_actions: string[];
  radar: DeliveryRadar;
  snapshot_id: string | null;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const ASSESSMENT_LABELS: Record<RequirementAssessment, string> = {
  supported: "Supported",
  partially_supported: "Partial evidence",
  not_supported: "Not supported",
  unverified: "Unverified",
  contradictory_evidence: "Contradictory evidence",
  stale_evidence: "Stale evidence",
  needs_human_review: "Needs review",
};

const ASSESSMENT_STYLES: Record<RequirementAssessment, string> = {
  supported: "pvr-badge pvr-badge--good",
  partially_supported: "pvr-badge pvr-badge--warning",
  not_supported: "pvr-badge pvr-badge--critical",
  unverified: "pvr-badge pvr-badge--muted",
  contradictory_evidence: "pvr-badge pvr-badge--critical",
  stale_evidence: "pvr-badge pvr-badge--warning",
  needs_human_review: "pvr-badge pvr-badge--warning",
};

const FRESHNESS_LABELS: Record<FreshnessStatus, string> = {
  current: "Current",
  stale: "Stale",
  invalidated: "Rejected",
  conflicting: "Conflicting",
  missing: "Missing",
  needs_human_review: "Needs review",
};

const FRESHNESS_STYLES: Record<FreshnessStatus, string> = {
  current: "pvr-badge pvr-badge--good",
  stale: "pvr-badge pvr-badge--warning",
  invalidated: "pvr-badge pvr-badge--critical",
  conflicting: "pvr-badge pvr-badge--critical",
  missing: "pvr-badge pvr-badge--muted",
  needs_human_review: "pvr-badge pvr-badge--warning",
};

const DIMENSION_STYLES: Record<DimensionStatus, string> = {
  good: "pvr-dim pvr-dim--good",
  warning: "pvr-dim pvr-dim--warning",
  critical: "pvr-dim pvr-dim--critical",
  insufficient_data: "pvr-dim pvr-dim--muted",
};

function fmt(dt: string) {
  return new Date(dt).toLocaleString(undefined, {
    year: "numeric", month: "short", day: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function BaselineSelector({
  baselines,
  baselineId,
  onChange,
}: {
  baselines: Baseline[];
  baselineId: string;
  onChange: (id: string) => void;
}) {
  return (
    <div className="pvr-baseline-selector">
      <label htmlFor="pvr-baseline">
        Approved baseline
        <select
          id="pvr-baseline"
          value={baselineId}
          onChange={(e) => onChange(e.target.value)}
        >
          <option value="">Select a baseline</option>
          {baselines.map((b) => (
            <option key={b.id} value={b.id}>
              B{b.number} · {b.items.length} requirements ·{" "}
              {new Date(b.created_at).toLocaleDateString()}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

function DimensionCard({
  dim,
  projectId,
}: {
  dim: DeliveryDimension;
  projectId: string;
}) {
  const detailHref = dim.detail_url || `/projects/${projectId}`;
  return (
    <div className={DIMENSION_STYLES[dim.status]}>
      <div className="pvr-dim-header">
        <strong>{dim.name}</strong>
        {dim.score_pct !== null ? (
          <span className="pvr-dim-score">{dim.score_pct}%</span>
        ) : (
          <span className="pvr-dim-score pvr-dim-score--muted">—</span>
        )}
      </div>
      <p className="pvr-dim-explanation">{dim.explanation}</p>
      <div className="pvr-dim-footer">
        <span className="pvr-dim-count">{dim.record_count} records</span>
        <Link href={detailHref} className="text-button">
          View →
        </Link>
      </div>
    </div>
  );
}

function AssessmentBadge({ assessment }: { assessment: RequirementAssessment }) {
  return (
    <span className={ASSESSMENT_STYLES[assessment]}>
      {ASSESSMENT_LABELS[assessment]}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Section 1: Delivery Overview
// ---------------------------------------------------------------------------

function DeliveryOverview({
  projectId,
  baselineId,
}: {
  projectId: string;
  baselineId: string;
  baselines?: Baseline[];
}) {
  const [summary, setSummary] = useState<CommitmentSummary | null>(null);
  const [radar, setRadar] = useState<DeliveryRadar | null>(null);
  const [comparison, setComparison] = useState<PromiseVsRealityPage | null>(null);
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [error, setError] = useState("");

  useEffect(() => {
    if (!baselineId) return;
    const ctrl = new AbortController();
    const base = `/projects/${projectId}/promise-vs-reality`;
    Promise.all([
      api<CommitmentSummary>(`${base}/summary?baseline_id=${baselineId}`, { signal: ctrl.signal }),
      api<DeliveryRadar>(`${base}/radar?baseline_id=${baselineId}`, { signal: ctrl.signal }),
    ])
      .then(([s, r]) => { setSummary(s); setRadar(r); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(message(e)); });
    return () => ctrl.abort();
  }, [projectId, baselineId]);

  useEffect(() => {
    if (!baselineId) return;
    const ctrl = new AbortController();
    api<PromiseVsRealityPage>(
      `/projects/${projectId}/promise-vs-reality/comparison?baseline_id=${baselineId}&page=${page}`,
      { signal: ctrl.signal },
    )
      .then((data) => { if (!ctrl.signal.aborted) setComparison(data); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(message(e)); });
    return () => ctrl.abort();
  }, [projectId, baselineId, page]);

  if (!baselineId) return null;

  return (
    <div className="pvr-overview-layout">
      {error && <p className="alert" role="alert">{error}</p>}

      <div className="pvr-overview-comparison">
        {/* Requirement-level delivery status is the primary task on this tab. */}
        {comparison ? (
          <section className="panel" aria-labelledby="pvr-comparison-heading">
            <h2 id="pvr-comparison-heading">
              Requirement comparison
              <span className="count" style={{ marginLeft: "10px" }}>{comparison.total}</span>
            </h2>
            <p className="subtle">
              Every row traces an approved commitment to its evidence and assessment. Missing evidence does not prove
              the implementation is absent.
            </p>
            {comparison.items.map((row) => (
              <details key={row.requirement_version_id} className="pvr-requirement-row"
                open={expanded[row.requirement_version_id]}
                onToggle={(e) => setExpanded((prev) => ({ ...prev, [row.requirement_version_id]: (e.target as HTMLDetailsElement).open }))}>
                <summary className="pvr-requirement-summary">
                  <span className="pvr-req-code">{row.requirement_code}</span>
                  <span className="pvr-req-title">{row.title}</span>
                  <AssessmentBadge assessment={row.assessment} />
                </summary>
                <div className="pvr-requirement-detail">
                  <section>
                    <h4>Promised</h4>
                    <p>{row.content}</p>
                    {row.acceptance_criteria && (
                      <p><strong>Acceptance criteria:</strong> {row.acceptance_criteria}</p>
                    )}
                    {row.source_document_id && (
                      <p>
                        <Link href={`/projects/${projectId}/documents/${row.source_document_id}`} className="text-button">
                          View source document →
                        </Link>
                      </p>
                    )}
                  </section>

                  <section>
                    <h4>Evidence found ({row.evidence.length})</h4>
                    {row.evidence.length === 0 ? (
                      <>
                        <p className="subtle">No accepted evidence is linked to this requirement.</p>
                        <Link href={`/projects/${projectId}/evidence#traceability`} className="text-button">
                          Review delivery evidence links →
                        </Link>
                      </>
                    ) : (
                      <ul className="pvr-evidence-list">
                        {row.evidence.map((ev) => (
                          <li key={ev.artifact_id} className={ev.is_stale ? "pvr-evidence-item pvr-evidence-item--stale" : "pvr-evidence-item"}>
                            <div>
                              <strong>{ev.external_id}</strong> · {ev.title}
                              <small>{ev.kind} · {ev.provider} · {ev.status} · updated {fmt(ev.updated_at)}</small>
                              {ev.is_stale && <small className="pvr-stale-reason">{ev.stale_reason}</small>}
                            </div>
                            {ev.url && (
                              <a href={ev.url} target="_blank" rel="noopener noreferrer" className="text-button">
                                Open →
                              </a>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>

                  <section>
                    <h4>Assessment</h4>
                    <AssessmentBadge assessment={row.assessment} />
                    <p style={{ marginTop: "8px" }}>{row.assessment_explanation}</p>
                    {row.delivery_run_id && (
                      <Link
                        href={`/projects/${projectId}/delivery-intelligence`}
                        className="text-button"
                      >
                        View evidence assessment →
                      </Link>
                    )}
                  </section>
                </div>
              </details>
            ))}

            <nav aria-label="Requirement pages" className="pagination">
              <button
                disabled={page === 1}
                onClick={() => setPage((p) => p - 1)}
              >
                Previous
              </button>
              <span>Page {page} of {Math.max(1, Math.ceil(comparison.total / 25))}</span>
              <button
                disabled={comparison.items.length < 25}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </button>
            </nav>
          </section>
        ) : baselineId ? (
          <p role="status" className="subtle">Loading requirement comparison…</p>
        ) : null}
      </div>

      <div className="pvr-overview-summary">
        {summary ? (
          <section className="panel" aria-labelledby="pvr-summary-heading">
            <h2 id="pvr-summary-heading">Coverage summary</h2>
            <div className="metric-grid">
              <div>
                <strong>{summary.total_approved_requirements}</strong>
                <span>Approved requirements</span>
              </div>
              <div>
                <strong>{summary.requirements_with_evidence}</strong>
                <span>With evidence</span>
              </div>
              <div>
                <strong style={{ color: summary.requirements_without_evidence > 0 ? "var(--danger)" : "inherit" }}>
                  {summary.requirements_without_evidence}
                </strong>
                <span>Without evidence</span>
              </div>
              <div>
                <strong style={{ color: summary.requirements_needing_verification > 0 ? "#b07040" : "inherit" }}>
                  {summary.requirements_needing_verification}
                </strong>
                <span>Needing verification</span>
              </div>
              <div>
                <strong style={{ color: summary.open_high_priority_findings > 0 ? "var(--danger)" : "inherit" }}>
                  {summary.open_high_priority_findings}
                </strong>
                <span>Open high-priority risks</span>
              </div>
            </div>
          </section>
        ) : (
          <p role="status" className="subtle">Loading coverage summary…</p>
        )}
      </div>

      <div className="pvr-overview-dimensions">
        <details className="pvr-dimensions-disclosure">
          <summary>Delivery dimensions and score details</summary>
          {radar ? (
            <section className="panel" aria-labelledby="pvr-radar-heading">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "12px" }}>
                <h2 id="pvr-radar-heading">Delivery dimensions</h2>
                <small className="subtle">Calculated {fmt(radar.calculated_at)}</small>
              </div>
              <p className="subtle" style={{ marginBottom: "16px" }}>
                Each score is calculated from actual project records. Missing evidence is not counted as delivery.
                {radar.run_id && <> Analysis run: <code>{radar.run_id.slice(0, 8)}…</code></>}
              </p>
              <div className="pvr-radar-grid">
                {(
                  [
                    radar.scope_coverage,
                    radar.evidence_quality,
                    radar.verification_status,
                    radar.change_exposure,
                    radar.unresolved_risks,
                  ] as DeliveryDimension[]
                ).map((dim) => (
                  <DimensionCard key={dim.name} dim={dim} projectId={projectId} />
                ))}
              </div>
            </section>
          ) : baselineId ? (
            <p role="status" className="subtle">Loading delivery dimensions…</p>
          ) : null}
        </details>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Section 2: Scope Change Timeline
// ---------------------------------------------------------------------------

function ScopeChangeTimeline({ projectId }: { projectId: string }) {
  const [timeline, setTimeline] = useState<TimelinePage | null>(null);
  const [page, setPage] = useState(1);
  const [filterKind, setFilterKind] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const ctrl = new AbortController();
    const qs = new URLSearchParams({ page: String(page), page_size: "50" });
    if (filterKind) qs.set("event_type", filterKind);
    api<TimelinePage>(
      `/projects/${projectId}/promise-vs-reality/timeline?${qs}`,
      { signal: ctrl.signal },
    )
      .then((data) => { if (!ctrl.signal.aborted) setTimeline(data); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(message(e)); });
    return () => ctrl.abort();
  }, [projectId, page, filterKind]);

  const EVENT_KIND_LABELS: Record<string, string> = {
    baseline_published: "Baseline published",
    requirement_created: "Requirement created",
    requirement_revised: "Requirement revised",
    requirement_approved: "Requirement approved",
    requirement_rejected: "Requirement rejected",
    finding_confirmed: "Change confirmed",
    finding_dismissed: "Change dismissed",
    risk_opened: "Risk opened",
    risk_resolved: "Risk resolved",
    risk_acknowledged: "Risk acknowledged",
    delivery_analysis_run: "Analysis run",
  };

  return (
    <section className="panel" aria-labelledby="pvr-timeline-heading">
      <h2 id="pvr-timeline-heading">Scope change timeline</h2>
      <p className="subtle">
        Chronological record of baseline publications, requirement changes, finding decisions, and risk events.
        Historical baselines are never modified.
      </p>

      <div style={{ display: "flex", gap: "16px", alignItems: "flex-end", margin: "16px 0" }}>
        <label style={{ flex: "1 1 220px" }}>
          Filter by event type
          <select value={filterKind} onChange={(e) => { setFilterKind(e.target.value); setPage(1); }}>
            <option value="">All events</option>
            {Object.entries(EVENT_KIND_LABELS).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        </label>
      </div>

      {error && <p className="alert" role="alert">{error}</p>}
      {!timeline && !error && <p role="status" className="subtle">Loading timeline…</p>}
      {timeline && timeline.items.length === 0 && (
        <p className="subtle">No timeline events match the current filter.</p>
      )}

      {timeline && timeline.items.length > 0 && (
        <ol className="pvr-timeline" aria-label="Scope change events">
          {timeline.items.map((ev) => (
            <li key={ev.event_id} className="pvr-timeline-event">
              <div className="pvr-timeline-dot" aria-hidden="true" />
              <div className="pvr-timeline-content">
                <div className="pvr-timeline-header">
                  <strong>{ev.title}</strong>
                  {ev.new_state && (
                    <span className="pvr-badge pvr-badge--muted" style={{ marginLeft: "8px" }}>
                      → {ev.new_state}
                    </span>
                  )}
                </div>
                <small>
                  {fmt(ev.occurred_at)}
                  {ev.actor_display && ` · ${ev.actor_display}`}
                  {ev.related_requirement_code && ` · ${ev.related_requirement_code}`}
                </small>
                {ev.detail_url && (
                  <Link href={ev.detail_url} className="text-button" style={{ marginTop: "4px" }}>
                    Open record →
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}

      {timeline && (
        <nav aria-label="Timeline pages" className="pagination">
          <button disabled={page === 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
          <span>Page {page} · {timeline.total} events</span>
          <button disabled={timeline.items.length < 50} onClick={() => setPage((p) => p + 1)}>Next</button>
        </nav>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Section 3: Evidence Traceability
// ---------------------------------------------------------------------------

function EvidenceTraceability({
  projectId,
  baselineId,
}: {
  projectId: string;
  baselineId: string;
}) {
  const [data, setData] = useState<TraceabilityPageOut | null>(null);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setDebouncedQ(q), 300);
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [q]);

  useEffect(() => {
    if (!baselineId) return;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({ baseline_id: baselineId, page: String(page), page_size: "25" });
    if (debouncedQ) qs.set("q", debouncedQ);
    api<TraceabilityPageOut>(
      `/projects/${projectId}/promise-vs-reality/traceability?${qs}`,
      { signal: ctrl.signal },
    )
      .then((d) => { if (!ctrl.signal.aborted) setData(d); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(message(e)); });
    return () => ctrl.abort();
  }, [projectId, baselineId, page, debouncedQ]);

  if (!baselineId) {
    return (
      <section className="panel">
        <p className="subtle">Select a baseline to explore evidence traceability.</p>
      </section>
    );
  }

  return (
    <section className="panel" aria-labelledby="pvr-traceability-heading">
      <h2 id="pvr-traceability-heading">Evidence traceability</h2>
      <p className="subtle">
        Each requirement traces from the approved commitment through Jira issues, implementation tasks, and verification tests.
        Missing links are shown explicitly.
      </p>

      <div className="list-toolbar">
        <label className="search">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
          <input
            placeholder="Filter by code or title"
            value={q}
            onChange={(e) => { setQ(e.target.value); setPage(1); }}
            aria-label="Search requirements"
          />
        </label>
      </div>

      {error && <p className="alert" role="alert">{error}</p>}
      {!data && !error && <p role="status" className="subtle">Loading traceability…</p>}
      {data && data.items.length === 0 && (
        <p className="subtle">{debouncedQ ? "No requirements match this search." : "No requirements in this baseline."}</p>
      )}

      {data && data.items.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Requirement</th>
                <th>Jira / External</th>
                <th>Implementation</th>
                <th>Verification</th>
                <th>Status</th>
                <th>Gaps</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((row) => (
                <tr key={row.requirement_version_id}>
                  <td>
                    <strong>{row.requirement_code}</strong>
                    <small>{row.title}</small>
                  </td>
                  <td>
                    {row.jira_issues.length > 0 ? (
                      row.jira_issues.map((id) => (
                        <span key={id} className="pvr-badge pvr-badge--muted" style={{ display: "inline-block", margin: "2px" }}>{id}</span>
                      ))
                    ) : (
                      <span className="subtle">—</span>
                    )}
                  </td>
                  <td>
                    {row.implementation_evidence.length > 0 ? (
                      row.implementation_evidence.map((ev) => (
                        <div key={ev.artifact_id}>
                          {ev.url ? (
                            <a href={ev.url} target="_blank" rel="noopener noreferrer" className="text-button">
                              {ev.external_id}
                            </a>
                          ) : (
                            <span>{ev.external_id}</span>
                          )}
                          {ev.is_stale && <span className="pvr-badge pvr-badge--warning" style={{ marginLeft: "4px" }}>stale</span>}
                        </div>
                      ))
                    ) : (
                      <span className="subtle">—</span>
                    )}
                  </td>
                  <td>
                    {row.verification_evidence.length > 0 ? (
                      row.verification_evidence.map((ev) => (
                        <div key={ev.artifact_id}>
                          <span>{ev.external_id} · {ev.status}</span>
                        </div>
                      ))
                    ) : (
                      <span className="subtle">—</span>
                    )}
                  </td>
                  <td>
                    <AssessmentBadge assessment={row.status} />
                  </td>
                  <td>
                    {row.evidence_gaps.length > 0 ? (
                      <ul className="pvr-gap-list">
                        {row.evidence_gaps.map((gap) => <li key={gap}>{gap}</li>)}
                      </ul>
                    ) : (
                      <span className="pvr-badge pvr-badge--good">None</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && (
        <nav aria-label="Traceability pages" className="pagination">
          <button disabled={page === 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
          <span>Page {page} · {data.total} requirements</span>
          <button disabled={data.items.length < 25} onClick={() => setPage((p) => p + 1)}>Next</button>
        </nav>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Section 4: Evidence Freshness
// ---------------------------------------------------------------------------

function EvidenceFreshness({
  projectId,
  baselineId,
}: {
  projectId: string;
  baselineId: string;
}) {
  const [data, setData] = useState<FreshnessPageOut | null>(null);
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!baselineId) return;
    const ctrl = new AbortController();
    api<FreshnessPageOut>(
      `/projects/${projectId}/promise-vs-reality/freshness?baseline_id=${baselineId}&page=${page}`,
      { signal: ctrl.signal },
    )
      .then((d) => { if (!ctrl.signal.aborted) setData(d); })
      .catch((e) => { if (!ctrl.signal.aborted) setError(message(e)); });
    return () => ctrl.abort();
  }, [projectId, baselineId, page]);

  if (!baselineId) {
    return (
      <section className="panel">
        <p className="subtle">Select a baseline to monitor evidence freshness.</p>
      </section>
    );
  }

  const countByStatus = data
    ? data.items.reduce((acc, item) => {
        acc[item.freshness] = (acc[item.freshness] ?? 0) + 1;
        return acc;
      }, {} as Record<string, number>)
    : {};

  return (
    <section className="panel" aria-labelledby="pvr-freshness-heading">
      <h2 id="pvr-freshness-heading">Evidence freshness</h2>
      <p className="subtle">
        Stale, conflicting, or missing evidence prevents it from supporting delivery assessments.
        Review these records before drawing conclusions.
      </p>

      {error && <p className="alert" role="alert">{error}</p>}
      {!data && !error && <p role="status" className="subtle">Loading evidence freshness…</p>}

      {data && (
        <>
          <div className="metric-grid" style={{ marginBottom: "16px" }}>
            {(["current", "stale", "conflicting", "missing", "needs_human_review", "invalidated"] as FreshnessStatus[]).map((status) => (
              <div key={status}>
                <strong>{countByStatus[status] ?? 0}</strong>
                <span>{FRESHNESS_LABELS[status]}</span>
              </div>
            ))}
          </div>

          {data.items.length === 0 ? (
            <p className="subtle">No evidence records for this baseline.</p>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Requirement</th>
                    <th>Evidence</th>
                    <th>Kind</th>
                    <th>Status</th>
                    <th>Freshness</th>
                    <th>Reason</th>
                    <th>Last updated</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item, idx) => (
                    <tr key={`${item.link_id || item.artifact_id}-${idx}`}>
                      <td>
                        <strong>{item.requirement_code}</strong>
                      </td>
                      <td>
                        {item.artifact_id ? (
                          item.url ? (
                            <a href={item.url} target="_blank" rel="noopener noreferrer" className="text-button">
                              {item.external_id}
                            </a>
                          ) : (
                            <span>{item.external_id || item.title}</span>
                          )
                        ) : (
                          <span className="subtle">{item.title}</span>
                        )}
                      </td>
                      <td><span>{item.kind}</span></td>
                      <td><span>{item.current_status}</span></td>
                      <td>
                        <span className={FRESHNESS_STYLES[item.freshness]}>
                          {FRESHNESS_LABELS[item.freshness]}
                        </span>
                      </td>
                      <td><small>{item.freshness_reason}</small></td>
                      <td>
                        <small>{item.artifact_id ? fmt(item.last_updated) : "—"}</small>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <nav aria-label="Freshness pages" className="pagination">
            <button disabled={page === 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
            <span>Page {page} · {data.total} records</span>
            <button disabled={data.items.length < 50} onClick={() => setPage((p) => p + 1)}>Next</button>
          </nav>
        </>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Section 5: Executive Brief
// ---------------------------------------------------------------------------

function ExecutiveBriefSection({
  projectId,
  baselineId,
}: {
  projectId: string;
  baselineId: string;
}) {
  const session = useSession();
  const [brief, setBrief] = useState<ExecutiveBrief | null>(null);
  const [generating, setGenerating] = useState(false);
  const [saveSnapshot, setSaveSnapshot] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function generate() {
    if (!baselineId) return;
    setGenerating(true);
    setError("");
    setNotice("");
    setBrief(null);
    try {
      const result = await api<ExecutiveBrief>(
        `/projects/${projectId}/promise-vs-reality/brief`,
        {
          method: "POST",
          body: JSON.stringify({ baseline_id: baselineId, save_snapshot: saveSnapshot }),
        },
        session.csrf_token,
      );
      setBrief(result);
      if (saveSnapshot && result.snapshot_id) {
        setNotice(`Snapshot saved (ID: ${result.snapshot_id}). This report is frozen at generation time.`);
      }
    } catch (e) {
      setError(message(e));
    } finally {
      setGenerating(false);
    }
  }

  if (!baselineId) {
    return (
      <section className="panel">
        <p className="subtle">Select a baseline to generate an executive brief.</p>
      </section>
    );
  }

  return (
    <section className="panel" aria-labelledby="pvr-brief-heading">
      <h2 id="pvr-brief-heading">Executive brief</h2>
      <p className="subtle">
        A traceable management summary generated from actual project records. AI is not used.
        Every figure links back to its source data. Generated reports represent a frozen snapshot.
      </p>

      <div style={{ display: "flex", gap: "16px", alignItems: "center", margin: "16px 0" }}>
        <label className="source-toggle">
          <input
            type="checkbox"
            checked={saveSnapshot}
            onChange={(e) => setSaveSnapshot(e.target.checked)}
          />
          Save as frozen snapshot
        </label>
        <button className="primary" onClick={() => void generate()} disabled={generating || !baselineId}>
          {generating ? "Generating…" : "Generate brief"}
        </button>
      </div>

      {error && <p className="alert" role="alert">{error}</p>}
      {notice && <p className="success" role="status">{notice}</p>}

      {brief && (
        <div className="pvr-brief">
          <div className="pvr-brief-header">
            <div>
              <div className="eyebrow">EXECUTIVE BRIEF</div>
              <h3>{brief.project_name}</h3>
              <small>Baseline B{brief.baseline_number} · Generated {fmt(brief.generated_at)}</small>
            </div>
          </div>

          {/* Delivery progress */}
          <section className="pvr-brief-section">
            <h4>Delivery progress</h4>
            <div className="metric-grid">
              <div><strong>{brief.total_requirements}</strong><span>Total requirements</span></div>
              <div><strong style={{ color: "var(--teal)" }}>{brief.supported_count}</strong><span>Supported</span></div>
              <div><strong style={{ color: "#b07040" }}>{brief.partially_supported_count}</strong><span>Partially supported</span></div>
              <div><strong style={{ color: "var(--danger)" }}>{brief.not_supported_count}</strong><span>Not supported</span></div>
              <div><strong>{brief.unverified_count}</strong><span>Unverified</span></div>
            </div>
          </section>

          {/* Scope changes */}
          <section className="pvr-brief-section">
            <h4>Scope changes</h4>
            <p>{brief.scope_change_summary}</p>
            <dl>
              <dt>Confirmed change findings</dt>
              <dd>{brief.confirmed_findings_count}</dd>
              <dt>Pending change findings</dt>
              <dd>{brief.pending_findings_count}</dd>
            </dl>
          </section>

          {/* Evidence */}
          <section className="pvr-brief-section">
            <h4>Evidence gaps</h4>
            <dl>
              <dt>Requirements with no evidence</dt>
              <dd style={{ color: brief.evidence_gaps_count > 0 ? "var(--danger)" : "inherit" }}>{brief.evidence_gaps_count}</dd>
              <dt>Stale evidence records</dt>
              <dd style={{ color: brief.stale_evidence_count > 0 ? "#b07040" : "inherit" }}>{brief.stale_evidence_count}</dd>
            </dl>
          </section>

          {/* Risks */}
          {(brief.open_critical_risks + brief.open_high_risks > 0) && (
            <section className="pvr-brief-section">
              <h4>Critical risks</h4>
              <dl>
                <dt>Critical open risks</dt>
                <dd style={{ color: brief.open_critical_risks > 0 ? "var(--danger)" : "inherit" }}>{brief.open_critical_risks}</dd>
                <dt>High open risks</dt>
                <dd style={{ color: brief.open_high_risks > 0 ? "#b07040" : "inherit" }}>{brief.open_high_risks}</dd>
              </dl>
              <Link href={`/projects/${projectId}/risks`} className="text-button">View all risks →</Link>
            </section>
          )}

          {/* Decisions */}
          {brief.decisions_required.length > 0 && (
            <section className="pvr-brief-section">
              <h4>Decisions required</h4>
              <ul>
                {brief.decisions_required.map((d) => <li key={d}>{d}</li>)}
              </ul>
            </section>
          )}

          {/* Actions */}
          {brief.recommended_actions.length > 0 && (
            <section className="pvr-brief-section">
              <h4>Recommended next actions</h4>
              <ul>
                {brief.recommended_actions.map((a) => <li key={a}>{a}</li>)}
              </ul>
            </section>
          )}

          {/* Delivery dimensions in brief */}
          <section className="pvr-brief-section">
            <h4>Delivery dimensions (at time of generation)</h4>
            <div className="pvr-radar-grid pvr-radar-grid--compact">
              {([
                brief.radar.scope_coverage,
                brief.radar.evidence_quality,
                brief.radar.verification_status,
                brief.radar.change_exposure,
                brief.radar.unresolved_risks,
              ] as DeliveryDimension[]).map((dim) => (
                <DimensionCard key={dim.name} dim={dim} projectId={projectId} />
              ))}
            </div>
          </section>

          {/* Provenance */}
          <section className="pvr-brief-section pvr-brief-provenance">
            <h4>Report provenance</h4>
            <dl>
              <dt>Project</dt><dd>{brief.project_id}</dd>
              <dt>Baseline</dt><dd>B{brief.baseline_number} ({brief.baseline_id})</dd>
              <dt>Generated</dt><dd>{fmt(brief.generated_at)}</dd>
              {brief.radar.run_id && <><dt>Analysis run</dt><dd>{brief.radar.run_id}</dd></>}
              {brief.snapshot_id && <><dt>Snapshot ID</dt><dd>{brief.snapshot_id}</dd></>}
            </dl>
          </section>
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Section tabs
// ---------------------------------------------------------------------------

type SectionId = "overview" | "timeline" | "traceability" | "freshness" | "brief";

const SECTIONS: { id: SectionId; label: string }[] = [
  { id: "overview", label: "Delivery overview" },
  { id: "timeline", label: "Scope timeline" },
  { id: "traceability", label: "Evidence traceability" },
  { id: "freshness", label: "Evidence freshness" },
  { id: "brief", label: "Executive brief" },
];

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

export function PromiseVsReality({ projectId }: { projectId: string }) {
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [baselineId, setBaselineId] = useState("");
  const [section, setSection] = useState<SectionId>("overview");
  const [error, setError] = useState("");

  useEffect(() => {
    const ctrl = new AbortController();
    api<Baseline[]>(`/projects/${projectId}/baselines?page=1`, { signal: ctrl.signal })
      .then((data) => {
        if (!ctrl.signal.aborted) {
          setBaselines(data);
          if (data.length > 0 && !baselineId) setBaselineId(data[0].id);
        }
      })
      .catch((e) => { if (!ctrl.signal.aborted) setError(message(e)); });
    return () => ctrl.abort();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">PROJECT DELIVERY</div>
          <h1>Delivery status</h1>
          <p>
            Compare an approved scope with saved delivery evidence. Review coverage, scope
            changes, evidence traceability, and freshness. Missing evidence is not proof of missing implementation.
          </p>
        </div>
      </div>

      {error && <p className="alert" role="alert">{error}</p>}

      {baselines.length === 0 && !error ? (
        <div className="empty-state">
          <h2>No approved baseline yet</h2>
          <p>
            Publish an approved scope baseline before reviewing delivery status. The baseline
            records the agreed requirements used to assess delivery evidence.
          </p>
          <Link className="workflow-action" href={`/projects/${projectId}/requirements#baselines`}>
            Prepare approved scope →
          </Link>
        </div>
      ) : (
        <>
          <div className="pvr-controls">
            <BaselineSelector
              baselines={baselines}
              baselineId={baselineId}
              onChange={(id) => setBaselineId(id)}
            />
          </div>

          <div className="tabs" role="tablist" aria-label="Delivery status sections">
            {SECTIONS.map((s) => (
              <button
                key={s.id}
                role="tab"
                aria-selected={section === s.id}
                className={section === s.id ? "selected" : ""}
                onClick={() => setSection(s.id)}
              >
                {s.label}
              </button>
            ))}
          </div>

          <div role="tabpanel" aria-label={SECTIONS.find((s) => s.id === section)?.label}>
            {section === "overview" && (
              <DeliveryOverview
                projectId={projectId}
                baselineId={baselineId}
              />
            )}
            {section === "timeline" && <ScopeChangeTimeline projectId={projectId} />}
            {section === "traceability" && (
              <EvidenceTraceability projectId={projectId} baselineId={baselineId} />
            )}
            {section === "freshness" && (
              <EvidenceFreshness projectId={projectId} baselineId={baselineId} />
            )}
            {section === "brief" && (
              <ExecutiveBriefSection projectId={projectId} baselineId={baselineId} />
            )}
          </div>
        </>
      )}

      {/* Quick navigation to related tools */}
      <nav className="project-step-links" aria-label="Related project tools" style={{ marginTop: "24px" }}>
        <Link href={`/projects/${projectId}/delivery-intelligence`}>
          Open evidence assessment →
        </Link>
        <Link href={`/projects/${projectId}/evidence#traceability`}>
          Manage evidence links →
        </Link>
        <Link href={`/projects/${projectId}/risks`}>
          Review risks →
        </Link>
      </nav>
    </>
  );
}
