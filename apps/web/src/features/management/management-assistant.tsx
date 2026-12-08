"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, ArrowUpRight, Check, Layers3, MessageSquareText, Plus, Sparkles } from "lucide-react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

type ProjectOption = components["schemas"]["ManagementProjectOption"];
type Access = components["schemas"]["ManagementProjectsOut"];
type HistoryItem = components["schemas"]["ManagementHistoryItem"];
type Operation = components["schemas"]["ManagementOperationOut"];
type Finding = components["schemas"]["ManagementFinding"];
type Inspector = components["schemas"]["ManagementInspectorOut"];
type Conversation = components["schemas"]["ManagementConversationOut"];
type ConversationDetail = components["schemas"]["ManagementConversationDetail"];
type Scope = "all" | "selected" | "single";
const PROJECT_PAGE_SIZE = 100;

const examples = [
  "Across all authorized projects, what should I be concerned about today?",
  "Which projects have overdue tasks, open blockers, or requirements without delivery evidence?",
  "Which recorded tasks are overdue, and what blockers or dependencies are documented?",
  "Compare delivery risks and pending scope decisions across the selected projects.",
];

function citations(finding: Finding) {
  return (
    <ul className="management-citations" aria-label="Supporting project records">
      {finding.citations.map((citation, index) => (
        <li key={`${citation.project_id}-${citation.href}-${index}`}>
          <Link href={citation.href}>{citation.project_name} · {citation.title}</Link>
          <blockquote>{citation.quote}</blockquote>
        </li>
      ))}
    </ul>
  );
}

export function ManagementAssistant() {
  const session = useSession();
  const [projects, setProjects] = useState<ProjectOption[]>([]);
  const [projectCatalog, setProjectCatalog] = useState<ProjectOption[]>([]);
  const [projectTotal, setProjectTotal] = useState(0);
  const [consentedTotal, setConsentedTotal] = useState(0);
  const [projectPage, setProjectPage] = useState(0);
  const [projectPageLoading, setProjectPageLoading] = useState(false);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState("");
  const [thread, setThread] = useState<HistoryItem[]>([]);
  const [scope, setScope] = useState<Scope>("all");
  const [selected, setSelected] = useState<string[]>([]);
  const [single, setSingle] = useState("");
  const [maxProjects, setMaxProjects] = useState(20);
  const [question, setQuestion] = useState("");
  const [active, setActive] = useState<HistoryItem | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const answerRef = useRef<HTMLElement | null>(null);
  const pendingScrollId = useRef<string | null>(null);

  useEffect(() => {
    const abort = new AbortController();
    api<Access>(
      `/management-assistant/projects?offset=${projectPage * PROJECT_PAGE_SIZE}&page_size=${PROJECT_PAGE_SIZE}`,
      { signal: abort.signal },
    )
      .then(access => {
        setProjects(access.items);
        setProjectCatalog(current => {
          const byId = new Map(current.map(item => [item.id, item]));
          access.items.forEach(item => byId.set(item.id, item));
          return [...byId.values()];
        });
        setProjectTotal(access.total);
        setConsentedTotal(access.consented_total);
        setMaxProjects(access.max_projects_per_query);
        if (projectPage === 0 && !access.total) setError("No projects are available in your authorized portfolio.");
      })
      .catch(cause => {
        if (!abort.signal.aborted) setError(message(cause));
      })
      .finally(() => {
        if (!abort.signal.aborted) {
          setLoading(false);
          setProjectPageLoading(false);
        }
      });
    return () => abort.abort();
  }, [projectPage]);

  useEffect(() => {
    const abort = new AbortController();
    api<Conversation[]>("/management-assistant/conversations", { signal: abort.signal })
      .then(conversationRows => {
        setConversations(conversationRows);
        setConversationId(conversationRows[0]?.id ?? "");
      })
      .catch(cause => {
        if (!abort.signal.aborted) setError(message(cause));
      });
    return () => abort.abort();
  }, []);

  useEffect(() => {
    if (!conversationId) {
      return;
    }
    const abort = new AbortController();
    api<ConversationDetail>(
      `/management-assistant/conversations/${conversationId}`,
      { signal: abort.signal },
    )
      .then(detail => {
        setThread(detail.messages);
        setScope(detail.conversation.scope);
        setSelected(detail.conversation.scope === "selected" ? detail.conversation.project_ids : []);
        setSingle(
          detail.conversation.scope === "single"
            ? detail.conversation.project_ids[0] ?? ""
            : "",
        );
        const pending = [...detail.messages].reverse().find(row => row.status === "queued" || row.status === "running");
        setActive(current => current?.conversation_id === conversationId
          ? current
          : pending ?? detail.messages.at(-1) ?? null);
      })
      .catch(cause => {
        if (!abort.signal.aborted) setError(message(cause));
      });
    return () => abort.abort();
  }, [conversationId]);

  const activeId = active?.id;
  const activeStatus = active?.status;
  const activeRef = useRef(active);
  useEffect(() => {
    activeRef.current = active;
  }, [active]);
  useEffect(() => {
    if (!activeId || !activeStatus || !["queued", "running"].includes(activeStatus)) return;
    const abort = new AbortController();
    let polling = false;
    const poll = async () => {
      if (polling) return;
      polling = true;
      try {
        const operation = await api<Operation>(
          `/management-assistant/investigations/${activeId}`,
          { signal: abort.signal },
        );
        const current = activeRef.current;
        if (!current || current.id !== activeId) return;
        const updated: HistoryItem = {
          ...current,
          status: operation.status,
          error: operation.error,
          result: operation.result ?? null,
        };
        activeRef.current = updated;
        setActive(updated);
        setThread(rows => rows.map(row => row.id === updated.id ? updated : row));
        if (["succeeded", "failed", "cancelled"].includes(updated.status)) {
          const conversations = await api<Conversation[]>("/management-assistant/conversations", {
            signal: abort.signal,
          });
          setConversations(conversations);
        }
      } catch (cause) {
        if (!abort.signal.aborted) setError(message(cause));
      } finally {
        polling = false;
      }
    };
    void poll();
    const timer = setInterval(poll, 1200);
    return () => {
      abort.abort();
      clearInterval(timer);
    };
  }, [activeId, activeStatus]);

  useEffect(() => {
    if (
      !active ||
      active.id !== pendingScrollId.current ||
      !["succeeded", "failed", "cancelled"].includes(active.status)
    ) return;
    pendingScrollId.current = null;
    const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches
      ? "auto"
      : "smooth";
    requestAnimationFrame(() => answerRef.current?.scrollIntoView({ behavior, block: "start" }));
  }, [active]);

  const scopeProjects = useMemo(() => {
    if (scope === "all") return projectCatalog;
    const ids = scope === "single" ? [single] : selected;
    return projectCatalog.filter(project => ids.includes(project.id));
  }, [projectCatalog, scope, selected, single]);
  const consentReady = scope === "all"
    ? projectTotal > 0 && consentedTotal === projectTotal
    : scopeProjects.length > 0 && scopeProjects.every(project => project.external_ai_consent);
  const projectLimitExceeded = scope === "selected" && selected.length > maxProjects;

  function changeProjectPage(nextPage: number) {
    setProjectPageLoading(true);
    setProjectPage(nextPage);
  }

  async function ask(event?: FormEvent<HTMLFormElement>, submitted?: string) {
    event?.preventDefault();
    const value = (submitted ?? question).trim();
    if (value.length < 3 || submitting || !consentReady) return;
    setSubmitting(true);
    setError("");
    try {
      const body = {
        question: value,
        scope,
        project_ids: scope === "all" ? [] : scope === "single" ? [single] : selected,
        ...(conversationId ? { conversation_id: conversationId } : {}),
      };
      const operation = await api<Operation>(
        "/management-assistant/investigations",
        {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify(body),
        },
        session.csrf_token,
      );
      const item: HistoryItem = {
        id: operation.id,
        conversation_id: operation.conversation_id ?? null,
        question: value,
        scope,
        status: operation.status,
        error: operation.error,
        result: operation.result ?? null,
        created_at: operation.created_at,
      };
      pendingScrollId.current = operation.id;
      setThread(rows => [...rows, item]);
      if (operation.conversation_id) setConversationId(operation.conversation_id);
      setActive(item);
      setQuestion("");
      try {
        const currentConversations = await api<Conversation[]>("/management-assistant/conversations");
        setConversations(currentConversations);
      } catch (cause) {
        setError(message(cause));
      }
    } catch (cause) {
      setError(message(cause));
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) return <p role="status">Loading authorized project scope…</p>;

  return (
    <div className="management-assistant">
      <div className="page-heading">
        <div>
          <div className="eyebrow">PORTFOLIO MANAGEMENT</div>
          <h1>Portfolio AI Assistant</h1>
          <p>Ask across all authorized projects, a selected group, or one project. This read-only assistant uses recorded facts and does not change project data.</p>
        </div>
        <div className="management-assistant-badge"><Sparkles size={16} aria-hidden="true" /> Grounded project insights</div>
      </div>

      <section className="panel management-scope-panel" aria-labelledby="management-scope-heading">
        <div className="management-section-heading">
          <span className="management-section-icon"><Layers3 size={18} aria-hidden="true" /></span>
          <div>
            <h2 id="management-scope-heading">What should I look at?</h2>
            <p>Choose the project context for your question.</p>
          </div>
        </div>
        <fieldset className="management-scope-options">
          <legend>Choose which authorized projects to examine</legend>
          <label className="management-scope-card">
            <input type="radio" name="scope" value="all" checked={scope === "all"} disabled={!projectTotal} onChange={() => setScope("all")} />
            <span className="management-scope-copy"><strong>All projects</strong><small>Ask about portfolio-wide risks, gaps, or comparisons.</small></span>
            <span className="management-scope-count">{projectTotal}</span>
          </label>
          <label className="management-scope-card">
            <input type="radio" name="scope" value="selected" checked={scope === "selected"} onChange={() => setScope("selected")} />
            <span className="management-scope-copy"><strong>Selected projects</strong><small>Focus on a group of projects.</small></span>
            <span className="management-scope-count"><Check size={14} aria-hidden="true" /></span>
          </label>
          <label className="management-scope-card">
            <input type="radio" name="scope" value="single" checked={scope === "single"} onChange={() => setScope("single")} />
            <span className="management-scope-copy"><strong>One project</strong><small>Investigate a project&apos;s progress in depth.</small></span>
            <span className="management-scope-count"><ArrowUpRight size={14} aria-hidden="true" /></span>
          </label>
        </fieldset>
        {scope === "all" && (
          <p role="status">
            Detailed AI review examines up to {maxProjects} projects per question and reports any omitted coverage.
            {!consentReady && " Portfolio counts are calculated directly; detailed AI review requires consent for every project."}
          </p>
        )}
        {scope === "selected" && (
          <fieldset className="management-project-picker">
            <legend>Choose projects <span>{selected.length} of {maxProjects} selected</span></legend>
            {projects.map(project => (
              <label className="management-project-option" key={project.id}>
                <input
                  type="checkbox"
                  checked={selected.includes(project.id)}
                  disabled={!selected.includes(project.id) && selected.length >= maxProjects}
                  onChange={event => setSelected(ids => event.target.checked
                    ? [...ids, project.id]
                    : ids.filter(id => id !== project.id))}
                />
                <span><strong>{project.name}</strong><small>{project.status}</small></span>
              </label>
            ))}
            <div className="management-project-pagination">
              <button type="button" className="secondary" disabled={projectPage === 0 || projectPageLoading} onClick={() => changeProjectPage(projectPage - 1)}><ArrowLeft size={14} /> Previous</button>
              <span>Projects {projectTotal ? projectPage * PROJECT_PAGE_SIZE + 1 : 0}–{Math.min((projectPage + 1) * PROJECT_PAGE_SIZE, projectTotal)} of {projectTotal}</span>
              <button type="button" className="secondary" disabled={(projectPage + 1) * PROJECT_PAGE_SIZE >= projectTotal || projectPageLoading} onClick={() => changeProjectPage(projectPage + 1)}>Next <ArrowRight size={14} /></button>
            </div>
          </fieldset>
        )}
        {scope === "single" && (
          <>
            <label className="management-single-project">Project
              <select value={single} onChange={event => setSingle(event.target.value)}>
                <option value="">Choose a project</option>
                {projectCatalog.map(project => <option key={project.id} value={project.id}>{project.name} · {project.status}</option>)}
              </select>
            </label>
            <div className="management-project-pagination">
              <button type="button" className="secondary" disabled={projectPage === 0 || projectPageLoading} onClick={() => changeProjectPage(projectPage - 1)}><ArrowLeft size={14} /> Previous</button>
              <span>Projects {projectTotal ? projectPage * PROJECT_PAGE_SIZE + 1 : 0}–{Math.min((projectPage + 1) * PROJECT_PAGE_SIZE, projectTotal)} of {projectTotal}</span>
              <button type="button" className="secondary" disabled={(projectPage + 1) * PROJECT_PAGE_SIZE >= projectTotal || projectPageLoading} onClick={() => changeProjectPage(projectPage + 1)}>Next <ArrowRight size={14} /></button>
            </div>
          </>
        )}
        {scope !== "all" && !!scopeProjects.length && !consentReady && (
          <p role="status">External AI consent is not enabled for every project in this scope. Ask each project lead to enable it or select only consented projects.</p>
        )}
      </section>

      <section className="panel management-conversation-panel" aria-label="Conversation">
        <label htmlFor="management-conversation">Conversation</label>
        <div className="management-conversation-controls">
          <select
            id="management-conversation"
            value={conversationId}
            onChange={event => setConversationId(event.target.value)}
          >
            <option value="">New conversation</option>
            {conversations.map(conversation => (
              <option key={conversation.id} value={conversation.id}>
                {conversation.title} · {conversation.turn_count} {conversation.turn_count === 1 ? "turn" : "turns"}
              </option>
            ))}
          </select>
          <button type="button" className="secondary" onClick={() => {
            setConversationId("");
            setActive(null);
            setThread([]);
            setQuestion("");
          }}><Plus size={15} /> New conversation</button>
        </div>
        {!!thread.length && (
          <nav className="management-thread" aria-label="Messages in this conversation">
            {thread.map((item, index) => (
              <button
                type="button"
                key={item.id}
                aria-current={active?.id === item.id ? "true" : undefined}
                onClick={() => setActive(item)}
              >
                <span>Question {index + 1}</span>{item.question}
              </button>
            ))}
          </nav>
        )}
      </section>

      <section className="panel management-question-panel" aria-labelledby="management-question-heading">
        <div className="management-section-heading">
          <span className="management-section-icon"><MessageSquareText size={18} aria-hidden="true" /></span>
          <div>
            <h2 id="management-question-heading">Ask anything about delivery</h2>
            <p>Get answers grounded in authorized project records.</p>
          </div>
        </div>
        <form className="management-question-form" onSubmit={ask}>
          <label htmlFor="management-question">Your question</label>
          <textarea id="management-question" value={question} maxLength={2000} required minLength={3} placeholder="For example, which projects have overdue tasks or missing delivery evidence?" onChange={event => setQuestion(event.target.value)} />
          <div className="management-question-footer">
            <p>Questions are sent to the configured AI provider only when every project in scope has consented.</p>
            <button className="primary management-submit" type="submit" disabled={submitting || (scope !== "all" && !consentReady) || (scope === "all" && !projectTotal) || projectLimitExceeded || question.trim().length < 3}>
              {submitting ? <><span className="management-spinner" aria-hidden="true" /> Investigating…</> : <><Sparkles size={16} aria-hidden="true" /> Ask AI</>}
            </button>
          </div>
        </form>
        <div className="management-suggestions" aria-label="Example questions">
          {examples.map(example => <button key={example} type="button" className="management-suggestion" onClick={() => setQuestion(example)}>{example}</button>)}
        </div>
      </section>

      {error && <div role="alert" className="alert">{error}<button type="button" onClick={() => setError("")}>Dismiss</button></div>}

      {active && (
        <section ref={answerRef} className="panel management-answer" aria-live="polite" aria-labelledby="management-answer-heading">
          <h2 id="management-answer-heading">Investigation</h2>
          <p><strong>Question:</strong> {active.question}</p>
          <p><strong>Status:</strong> {active.status === "queued" || active.status === "running" ? "Investigating authorized records…" : active.status}</p>
          {active.error && <div className="alert" role="alert">{active.error}. No project records were changed.</div>}
          {active.result?.failure && <div className="alert" role="alert">AI investigation unavailable ({active.result.failure.category ?? "provider error"}). {active.result.failure.message} The system did not generate an unsupported answer.</div>}
          {active.result?.message && <div className="management-fallback-note" role="status">{active.result.message}</div>}
          {active.result?.projects_examined && (
            <p><strong>Projects examined:</strong> {active.result.projects_examined.map(project => project.name).join(", ")}</p>
          )}
          {active.result?.coverage && (
            <p role="status"><strong>Coverage:</strong> {active.result.coverage.projects_examined} of {active.result.coverage.total_projects} projects examined in detail{active.result.coverage.complete ? " (complete)" : `; ${active.result.coverage.omitted_project_count} not examined in detail`}.</p>
          )}
          {active.result?.answer && (
            <>
              <div className="management-answer-kind"><strong>{active.result.provider === "deterministic" ? "Deterministic portfolio count" : active.result.citation_validation === "passed_exact_quote_and_project_scope_fallback" ? "Deterministic summary of recorded project metrics" : "AI interpretation grounded in cited records"}</strong></div>
              <p>{active.result.provider === "deterministic" ? "This count was calculated directly from authorized project records; no external AI provider was used." : active.result.citation_validation === "passed_exact_quote_and_project_scope_fallback" ? "The answer uses recorded counts and exact project-summary citations; it does not infer overall project health or causes." : "Source quotes and project links are mechanically checked. That check does not prove a quote semantically supports every interpretation; review findings before making decisions."}</p>
              <article className="management-finding">
                <h3>Executive summary</h3>
                <p>{active.result.answer.executive_summary.text}</p>
                {citations(active.result.answer.executive_summary)}
              </article>
              {active.result.answer.findings.map((finding, index) => (
                <article className="management-finding" key={`${finding.text}-${index}`}>
                  <h3>Finding {index + 1}</h3>
                  <p>{finding.text}</p>
                  {citations(finding)}
                </article>
              ))}
              {!!active.result.answer.uncertainties.length && <div><h3>Uncertainties and missing data</h3><ul>{active.result.answer.uncertainties.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul></div>}
              {!!active.result.answer.recommended_actions.length && <div><h3>Recommended management actions</h3><ul>{active.result.answer.recommended_actions.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul></div>}
              {!!active.result.answer.follow_up_questions.length && <div><h3>Useful follow-up questions</h3><ul>{active.result.answer.follow_up_questions.map((item, index) => <li key={`${item}-${index}`}><button type="button" className="text-button" onClick={() => setQuestion(item)}>{item}</button></li>)}</ul></div>}
            </>
          )}
          {!!active.result?.comparison_metrics?.length && (
            <div className="table-scroll">
              <h3>Comparable recorded metrics</h3>
              <p>Counts use the same stored definitions for each examined project; no progress percentages or productivity estimates are inferred.</p>
              <table>
                <caption>Recorded counts; approved requirement counts use the latest published baseline when one exists</caption>
                <thead><tr><th scope="col">Project</th><th scope="col">Status</th><th scope="col">Latest baseline</th><th scope="col">Approved requirements</th><th scope="col">Pending changes</th><th scope="col">Open risks</th><th scope="col">Overdue planned tasks</th><th scope="col">Recorded tasks</th><th scope="col">Completed tasks</th><th scope="col">Draft requirements</th><th scope="col">Proposed evidence links</th><th scope="col">Draft recovery proposals</th><th scope="col">Saved scenarios</th></tr></thead>
                <tbody>{active.result.comparison_metrics.map(row => <tr key={row.project_id}><th scope="row"><Link href={`/projects/${row.project_id}`}>{row.project_name}</Link></th><td>{row.status}</td><td>{row.baseline_id ? "Recorded" : "None"}</td><td>{row.approved_baseline_requirements}</td><td>{row.pending_change_decisions}</td><td>{row.open_risks}</td><td>{row.overdue_planned_tasks}</td><td>{row.recorded_tasks}</td><td>{row.completed_recorded_tasks}</td><td>{row.draft_requirements}</td><td>{row.proposed_evidence_links}</td><td>{row.pending_recovery_plans}</td><td>{row.saved_scenarios}</td></tr>)}</tbody>
              </table>
            </div>
          )}
          {active.result && (
            <details>
              <summary>AI Inspector details</summary>
              <ManagementInspector operationId={active.id} />
            </details>
          )}
        </section>
      )}

      {!thread.length && !active && <section className="panel" role="status"><h2>No investigations yet</h2><p>Your private conversation history will appear here after your first question.</p></section>}

    </div>
  );
}

function ManagementInspector({ operationId }: { operationId: string }) {
  const [details, setDetails] = useState<Inspector | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    api<Inspector>(`/management-assistant/investigations/${operationId}/inspector`, { signal: abort.signal })
      .then(setDetails)
      .catch(cause => { if (!abort.signal.aborted) setError(message(cause)); });
    return () => abort.abort();
  }, [operationId]);
  if (error) return <p role="alert">{error}</p>;
  if (!details) return <p role="status">Loading sanitized technical provenance…</p>;
  return <>
    <dl>
      <dt>Provider / model</dt><dd>{details.provider ?? "unavailable"} / {details.model ?? "unavailable"}</dd>
      <dt>Prompt version / SHA-256</dt><dd>{details.prompt_version ?? "unavailable"} / {details.prompt_sha256 ?? "unavailable"}</dd>
      <dt>Retrieval method</dt><dd>{details.retrieval_method ?? "unavailable"}</dd>
      <dt>Candidate count</dt><dd>{details.candidate_count ?? "unavailable"}</dd>
      <dt>Citation validation</dt><dd>{details.citation_validation ?? "pending"}</dd>
      <dt>Failure category</dt><dd>{details.failure_category ?? "none"}</dd>
    </dl>
    {!!details.stage_timings_ms && (
      <>
        <h3>Execution stages (milliseconds)</h3>
        <ul>{Object.entries(details.stage_timings_ms).map(([stage, duration]) => <li key={stage}>{stage}: {duration}</li>)}</ul>
      </>
    )}
    {!!details.provider_attempts.length && (
      <>
        <h3>Provider attempts</h3>
        <ul>{details.provider_attempts.map((attempt, index) => (
          <li key={index}>
            Attempt {String(attempt.attempt ?? index + 1)} · status {String(attempt.status ?? "unknown")}
            {attempt.failure_category ? ` · ${String(attempt.failure_category)}` : ""}
            {attempt.elapsed_ms ? ` · ${String(attempt.elapsed_ms)} ms` : ""}
          </li>
        ))}</ul>
      </>
    )}
  </>;
}
