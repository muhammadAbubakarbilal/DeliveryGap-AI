"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { CheckCircle2, FileText, MessageCircle, Send, Sparkles } from "lucide-react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";
import { ProviderObservations } from "@/components/shared/provider-observations";

type Operation = components["schemas"]["OperationOut"];
type Baseline = components["schemas"]["BaselineOut"];
type Statement = Record<string, unknown> & {
  text: string;
  record_id: string;
  quote: string;
};

function record(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function statementsOf(value: unknown): Statement[] {
  if (!record(value) || !Array.isArray(value.statements)) return [];
  return value.statements.filter(
    (item): item is Statement =>
      record(item) &&
      typeof item.text === "string" &&
      typeof item.record_id === "string" &&
      typeof item.quote === "string",
  );
}

function resultOf(operation: Operation | null): Record<string, unknown> {
  return operation?.result ?? {};
}

function statusLabel(operation: Operation): string {
  if (operation.status === "queued" || operation.status === "running") return "Generating answer";
  if (operation.status === "succeeded") return "Answer ready";
  if (operation.status === "cancelled") return "Cancelled";
  return operation.display_status;
}

export function ProjectAssistant({ projectId }: { projectId: string }) {
  const session = useSession();
  const [jobs, setJobs] = useState<Operation[]>([]);
  const [baselines, setBaselines] = useState<Baseline[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [baseline, setBaseline] = useState("");
  const [question, setQuestion] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [activeJob, setActiveJob] = useState<Operation | null>(null);
  const keys = useRef(new Map<string, string>());
  const answerRef = useRef<HTMLElement>(null);
  const base = `/projects/${projectId}`;
  const scrollToAnswer = () => {
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    requestAnimationFrame(() =>
      answerRef.current?.scrollIntoView({
        behavior: reducedMotion ? "auto" : "smooth",
        block: "start",
      }),
    );
  };

  useEffect(() => {
    const abort = new AbortController();
    Promise.all([
      api<Project>(base, { signal: abort.signal }),
      api<Baseline[]>(base + "/baselines", { signal: abort.signal }),
    ])
      .then(([projectRow, rows]) => {
        setProject(projectRow);
        setBaselines(rows);
      })
      .catch(error => {
        if (!abort.signal.aborted) setError(message(error));
      });
    return () => abort.abort();
  }, [base]);

  useEffect(() => {
    const abort = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const rows = await api<Operation[]>(`${base}/operations?kind=assistant&page=${page}`, {
          signal: abort.signal,
        });
        if (abort.signal.aborted) return;
        setJobs(rows);
        const current = activeJobId ? rows.find(row => row.id === activeJobId) : rows[0];
        if (current) {
          setActiveJob(current);
          if (!activeJobId) setActiveJobId(current.id);
        }
        if (rows.some(row => row.status === "queued" || row.status === "running")) {
          timer = setTimeout(() => void load(), 3000);
        }
      } catch (error) {
        if (!abort.signal.aborted) setError(message(error));
      }
    }

    void load();
    return () => {
      abort.abort();
      clearTimeout(timer);
    };
  }, [activeJobId, base, page, refresh]);

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");

    const submittedQuestion = question.trim();
    const body = JSON.stringify({ question: submittedQuestion, baseline_id: baseline });
    const key = keys.current.get(body) ?? crypto.randomUUID();
    keys.current.set(body, key);

    try {
      const operation = await api<Operation>(
        base + "/assistant",
        { method: "POST", body, headers: { "Idempotency-Key": key } },
        session.csrf_token,
      );
      keys.current.delete(body);
      setActiveJob({
        ...operation,
        result: { ...(operation.result ?? {}), question: submittedQuestion },
      });
      setActiveJobId(operation.id);
      setQuestion("");
      setPage(1);
      setRefresh(value => value + 1);
      scrollToAnswer();
    } catch (requestError) {
      setError(message(requestError));
    } finally {
      setBusy(false);
    }
  }

  function showSavedAnswer(operation: Operation) {
    setActiveJob(operation);
    setActiveJobId(operation.id);
    scrollToAnswer();
  }

  const allowed =
    project?.status === "active" &&
    project.external_ai_consent &&
    (session.user.is_admin || ["lead", "member"].includes(project.role));
  const canManage = session.user.is_admin || project?.role === "lead";
  const disabledReason = !project
    ? "Loading project permissions."
    : project.status !== "active"
      ? project.status === "completed"
        ? "This project is completed/delivered and read-only. A project lead or admin must reopen it before you can ask questions."
        : "This project is archived. A project lead or admin must restore it before you can ask questions."
      : !session.user.is_admin && !["lead", "member"].includes(project.role)
        ? "Your project role is read-only. Ask a project lead to grant contributor access."
        : !project.external_ai_consent
          ? "External AI processing is off. A project lead or admin must enable it before project context can be sent to the configured provider."
          : "";

  const result = resultOf(activeJob);
  const answer = record(result.answer) ? result.answer : null;
  const statements = statementsOf(answer);
  const sources = Array.isArray(result.records) ? result.records.filter(record) : [];
  const processing =
    activeJob?.status === "queued" || activeJob?.status === "running";
  const failed =
    activeJob?.status === "failed" || activeJob?.status === "cancelled";
  const history = jobs.filter(job => job.id !== activeJobId);
  const suggestions = [
    {
      title: "Understand approved scope",
      question: "Which requirements are included in the selected baseline?",
      icon: FileText,
    },
    {
      title: "Review proposed changes",
      question: "Which proposed changes need review?",
      icon: MessageCircle,
    },
    {
      title: "Check delivery evidence",
      question: "What delivery evidence supports the current scope?",
      icon: CheckCircle2,
    },
  ];

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">READ-ONLY PROJECT INTELLIGENCE</div>
          <h1>Project AI Assistant</h1>
          <p>Questions and cited context are limited to this project. For cross-project questions, use Portfolio AI.</p>
        </div>
      </div>

      {error && (
        <div role="alert" className="alert">
          {error}
          <button
            onClick={() => {
              setError("");
              setRefresh(value => value + 1);
            }}
          >
            Refresh history
          </button>
        </div>
      )}

      <section className="panel assistant-composer" aria-labelledby="assistant-composer-heading">
        <div className="assistant-section-heading">
          <div>
            <div className="assistant-composer-kicker"><Sparkles size={15} aria-hidden="true" /> PROJECT ASSISTANT</div>
            <h2 id="assistant-composer-heading">Ask about this project</h2>
            <p>
              Answers are based on the selected baseline and retrieved project records.
              They are read-only proposals, not approvals or changes.
            </p>
          </div>
        </div>

        {!project && <p role="status">Loading project access…</p>}
        {project && !allowed && (
          <div className="workflow-notice" role="status">
            <p>{disabledReason}</p>
            {project.status === "active" && !project.external_ai_consent &&
              (canManage ? (
                <Link href={base}>Open project overview to enable AI</Link>
              ) : (
                <p>Contact a project lead or admin to enable external AI processing.</p>
              ))}
          </div>
        )}

        {!baselines.length && project && (
          <p className="assistant-inline-notice">
            Publish reviewed requirements before asking about approved scope.{" "}
            <Link href={base + "/requirements#baselines"}>Go to scope baselines</Link>
          </p>
        )}

        <form className="assistant-form" onSubmit={ask}>
          <label>
            Approved scope baseline
            <select
              required
              value={baseline}
              onChange={event => setBaseline(event.target.value)}
            >
              <option value="">Select a baseline</option>
              {baselines.map(row => (
                <option value={row.id} key={row.id}>
                  Baseline {row.number}
                </option>
              ))}
            </select>
          </label>
          <label>
            Your question
            <textarea
              required
              minLength={3}
              maxLength={2000}
              value={question}
              onChange={event => setQuestion(event.target.value)}
              placeholder="Ask a specific question about scope, changes, or delivery evidence."
            />
          </label>
          <div className="assistant-form-footer">
            <span className="subtle">Answers include links to the records they reference.</span>
            <button className="primary assistant-submit" disabled={busy || !allowed || !baseline}>
              {!busy && <Send size={15} aria-hidden="true" />}
              {busy ? "Sending…" : "Ask AI"}
            </button>
          </div>
        </form>

        <div className="assistant-suggestions" aria-label="Suggested questions">
          <div className="assistant-suggestions-heading">
            <span className="assistant-suggestions-label">Not sure where to start?</span>
            <span className="assistant-suggestions-hint">Choose a question to fill the prompt</span>
          </div>
          <div className="assistant-suggestion-grid">
          {suggestions.map(({ title, question: suggestion, icon: Icon }) => (
            <button
              key={title}
              type="button"
              className="assistant-suggestion"
              onClick={() => setQuestion(suggestion)}
              disabled={!allowed}
            >
              <span className="assistant-suggestion-icon"><Icon size={17} aria-hidden="true" /></span>
              <span className="assistant-suggestion-copy">
                <strong>{title}</strong>
                <small>{suggestion}</small>
              </span>
            </button>
          ))}
          </div>
        </div>
      </section>

      {activeJob && (
        <section
          className="assistant-answer panel"
          aria-label="Latest answer"
          aria-live="polite"
          ref={answerRef}
        >
          <div className="assistant-answer-heading">
            <div>
              <div className="eyebrow">PROJECT RESPONSE</div>
              <h2>Answer</h2>
            </div>
            <span
              className={`badge ${processing ? "assistant-status-processing" : ""}`}
              role={processing ? "status" : undefined}
            >
              {processing && <span className="assistant-status-dot" aria-hidden="true" />}
              {statusLabel(activeJob)}
            </span>
          </div>

          <p className="assistant-question">{String(result.question ?? "Your question")}</p>

          {processing && (
            <div className="assistant-processing" role="status">
              <span className="assistant-spinner" aria-hidden="true" />
              <div>
                <strong>Checking project records</strong>
                <p>Your answer will appear here as soon as the analysis is complete.</p>
              </div>
            </div>
          )}

          {failed && (
            <div className="assistant-answer-error" role="alert">
              <strong>We couldn’t generate an answer.</strong>
              <p>{activeJob.error ?? "The operation did not complete. Check provider availability and try again."}</p>
            </div>
          )}

          {!processing && !failed && answer?.insufficient_evidence === true && (
            <div className="assistant-insufficient">
              <h3>Not enough project evidence yet</h3>
              <p>
                The available records do not support a reliable answer. Add or clarify
                project evidence, then ask again.
              </p>
            </div>
          )}

          {!processing && statements.length > 0 && (
            <div className="assistant-statements">
              {statements.map((statement, index) => {
                const source = sources.find(row => row.id === statement.record_id);
                return (
                  <article className="assistant-statement" key={`${statement.record_id}-${index}`}>
                    <span className="eyebrow">SUPPORTED ANSWER · {index + 1}</span><p className="assistant-statement-text">{statement.text}</p>
                    <div className="assistant-citation">
                      <span className="assistant-citation-label">Source excerpt</span>
                      <blockquote>{statement.quote}</blockquote>
                      {source && (
                        <Link className="assistant-source-link" href={String(source.href)}>
                          View {String(source.code)}: {String(source.title)}
                        </Link>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          )}

          {!processing && !failed && !answer?.insufficient_evidence && statements.length === 0 && (
            <div className="assistant-insufficient">
              <h3>No answer was returned</h3>
              <p>The operation completed without a supported answer. Please try again.</p>
            </div>
          )}

          <details className="assistant-provenance">
            <summary>AI and retrieval details</summary>
            <p>
              Provider: {String(result.provider ?? "Pending")} · Model:{" "}
              {String(result.model ?? "Pending")}
            </p>
            <p>
              Retrieval: {String(result.retrieval ?? "Pending")} · Inference:{" "}
              {String(result.inference_provenance ?? "Pending")}
            </p>
            {result.processing_time_ms != null && (
              <p>Processing time: {String(result.processing_time_ms)} ms</p>
            )}
            <ProviderObservations result={result} />
          </details>
        </section>
      )}

      <section className="panel assistant-history" aria-labelledby="assistant-history-heading">
        <div className="assistant-section-heading">
          <div>
            <h2 id="assistant-history-heading">Question history</h2>
            <p>Open a previous response to review its saved answer and cited records.</p>
          </div>
        </div>
        {!jobs.length && <p className="assistant-empty">Your questions and answers will appear here.</p>}
        {history.length > 0 && (
          <ul className="assistant-history-list">
            {history.map(job => {
              const savedResult = resultOf(job);
              return (
                <li key={job.id}>
                  <button type="button" onClick={() => showSavedAnswer(job)}>
                    <span className="assistant-history-question">
                      {String(savedResult.question ?? "Project question")}
                    </span>
                    <span className="assistant-history-meta">
                      <span className="badge">{statusLabel(job)}</span>
                      <time dateTime={job.created_at}>
                        {new Date(job.created_at).toLocaleString()}
                      </time>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        <div className="pagination">
          <button disabled={page === 1} onClick={() => setPage(value => value - 1)}>
            Previous questions
          </button>
          <span>Page {page}</span>
          <button
            disabled={jobs.length < 25}
            onClick={() => setPage(value => value + 1)}
          >
            Next questions
          </button>
        </div>
      </section>
    </>
  );
}
