"use client";

import { useEffect, useRef, useState } from "react";
import { api, message } from "@/lib/api";
import type { components } from "@/lib/api-types";

type DocumentPage = components["schemas"]["DocumentPage"];
type SpanPage = components["schemas"]["SpanPage"];
type Version = components["schemas"]["RequirementVersionOut"];
type LoadedSpanPage = { projectId: string; versionId: string; page: number; response: SpanPage };
type SpanLoadError = { projectId: string; versionId: string; page: number; message: string };
type SpanTotal = { projectId: string; versionId: string; total: number };

export function RequirementEvidencePicker({ projectId, initial, namePrefix = "" }: {
  projectId: string; initial?: Version; namePrefix?: string;
}) {
  const [documents, setDocuments] = useState<DocumentPage | null>(null);
  const [spans, setSpans] = useState<LoadedSpanPage | null>(null);
  const [spanError, setSpanError] = useState<SpanLoadError | null>(null);
  const [spanTotal, setSpanTotal] = useState<SpanTotal | null>(null);
  const [documentPage, setDocumentPage] = useState(1);
  const [spanPage, setSpanPage] = useState(1);
  const [versionId, setVersionId] = useState(initial?.source_version_id ?? "");
  const [spanId, setSpanId] = useState(initial?.source_span_id ?? "");
  const [quote, setQuote] = useState(initial?.source_quote ?? "");
  const [error, setError] = useState("");
  const spanRequestId = useRef(0);
  useEffect(() => {
    const controller = new AbortController();
    api<DocumentPage>(`/projects/${projectId}/documents?page=${documentPage}`, { signal: controller.signal })
      .then(setDocuments).catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [projectId, documentPage]);
  useEffect(() => {
    if (!versionId) return;
    const controller = new AbortController();
    const requestId = ++spanRequestId.current;
    api<SpanPage>(`/projects/${projectId}/versions/${versionId}/spans?page=${spanPage}`, { signal: controller.signal })
      .then(response => {
        if (requestId !== spanRequestId.current) return;
        setSpans({ projectId, versionId, page: spanPage, response });
        setSpanTotal({ projectId, versionId, total: response.total });
      })
      .catch(e => {
        if (!controller.signal.aborted && requestId === spanRequestId.current) {
          setSpanError({ projectId, versionId, page: spanPage, message: message(e) });
        }
      });
    return () => {
      controller.abort();
      if (requestId === spanRequestId.current) spanRequestId.current += 1;
    };
  }, [projectId, versionId, spanPage]);
  const currentSpans = spans?.projectId === projectId && spans.versionId === versionId && spans.page === spanPage
    ? spans.response
    : null;
  const currentSpanError = spanError?.projectId === projectId && spanError.versionId === versionId && spanError.page === spanPage
    ? spanError.message
    : "";
  const currentSpanTotal = spanTotal?.projectId === projectId && spanTotal.versionId === versionId
    ? spanTotal.total
    : null;
  const spansLoading = Boolean(versionId && !currentSpans && !currentSpanError);
  return <fieldset className="stack"><legend>Source evidence</legend>
    {error && <p role="alert">{error}</p>}
    {currentSpanError && <p role="alert">{currentSpanError}</p>}
    <label>Document version<select name={`${namePrefix}source_version_id`} value={versionId} onChange={e => { setVersionId(e.target.value); setSpanId(""); setQuote(""); setSpans(null); setSpanError(null); setSpanTotal(null); setSpanPage(1); setError(""); }}>
      <option value="">Save without evidence</option>
      {versionId && !documents?.items.some(d => d.versions.some(v => v.id === versionId)) && <option value={versionId}>Current cited version</option>}
      {documents?.items.flatMap(d => d.versions.filter(v => v.status === "ready").map(v => <option key={v.id} value={v.id}>{d.title} · v{v.version_number}</option>))}
    </select></label>
    <div><button type="button" disabled={documentPage === 1} onClick={() => setDocumentPage(p => p - 1)}>Previous documents</button> Page {documentPage} <button type="button" disabled={!documents || documentPage * 25 >= documents.total} onClick={() => setDocumentPage(p => p + 1)}>Next documents</button></div>
    {versionId && <>
      <label>Source passage<select name={`${namePrefix}source_span_id`} required disabled={spansLoading || !currentSpans} value={spanId} onChange={e => { setSpanId(e.target.value); setQuote(currentSpans?.items.find(s => s.id === e.target.value)?.text.slice(0, 20000) ?? ""); }}>
        <option value="">Choose a passage</option>
        {spanId && !currentSpans?.items.some(s => s.id === spanId) && <option value={spanId}>Current cited passage</option>}
        {currentSpans?.items.map(s => <option key={s.id} value={s.id}>{s.locator} · {s.text.slice(0, 100)}</option>)}
      </select></label>
      {spansLoading && <p role="status">Loading passages for page {spanPage}…</p>}
        <div><button type="button" disabled={spanPage === 1} onClick={() => { setSpanError(null); setSpanPage(p => p - 1); }}>Previous passages</button> Page {spanPage} <button type="button" disabled={currentSpanTotal === null || spanPage * 25 >= currentSpanTotal} onClick={() => { setSpanError(null); setSpanPage(p => p + 1); }}>Next passages</button></div>
      <label>Exact quote<textarea name={`${namePrefix}source_quote`} required maxLength={20000} value={quote} onChange={e => setQuote(e.target.value)} /></label>
      <p>Select the exact portion that supports this requirement. The server checks it against the original passage.</p>
    </>}
  </fieldset>;
}
