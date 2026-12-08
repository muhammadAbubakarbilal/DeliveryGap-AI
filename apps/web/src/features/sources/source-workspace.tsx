"use client";
import { processingLabel } from "@/lib/utils/workflow-language";
import Link from "next/link";
import { WorkflowGuide } from "@/components/shared/workflow-guide";


import { Download, FileText, Plus } from "lucide-react";
import { SourceReader } from "./source-reader";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, message, type Project } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { useSession } from "@/components/layout/shell";

type Document = components["schemas"]["DocumentOut"];
type Documents = components["schemas"]["DocumentPage"];
type Spans = components["schemas"]["SpanPage"];
type Job = components["schemas"]["JobOut"];
type Upload = components["schemas"]["UploadOut"];

// ---------------------------------------------------------------------------
// Multimodal extraction metadata types and display
// ---------------------------------------------------------------------------

type TableInfo = {
  table_id: string;
  page_number?: number | null;
  row_count?: number;
  col_count?: number;
  locator?: string;
  extraction_confidence?: number | null;
};
type ImageInfo = {
  image_id: string;
  page_number?: number | null;
  byte_size?: number;
  mime_type?: string;
};
type ExtractionMetadata = {
  is_fully_processed?: boolean;
  partial_processing_reason?: string | null;
  table_count?: number;
  image_count?: number;
  ocr_applied?: boolean;
  processing_steps?: string[];
  total_latency_ms?: number;
  failed_pages?: number[];
  empty_pages?: number[];
  tables?: TableInfo[];
  images?: ImageInfo[];
  warnings?: Array<{ page?: number | string; reason?: string }>;
};

function ExtractionMetadataPanel({ metadata }: { metadata: ExtractionMetadata }) {
  const isPartial = metadata.is_fully_processed === false;

  return (
    <details className="extraction-metadata">
      <summary>
        Document extraction
        {isPartial && " — partial processing"}
        {!isPartial && metadata.is_fully_processed === true && " — complete"}
      </summary>

      {isPartial && metadata.partial_processing_reason && (
        <p className="workflow-notice" role="status">
          <strong>Partial processing:</strong> {metadata.partial_processing_reason}
        </p>
      )}

      <p>
        {metadata.table_count != null && (
          <span>Tables extracted: {metadata.table_count}{" · "}</span>
        )}
        {metadata.image_count != null && (
          <span>Images found: {metadata.image_count}{" · "}</span>
        )}
        {metadata.ocr_applied === false && (
          <span className="subtle">OCR not applied · </span>
        )}
        {metadata.total_latency_ms != null && (
          <small>Extraction: {metadata.total_latency_ms.toFixed(0)} ms</small>
        )}
      </p>

      {metadata.ocr_applied === false && (
        <p className="subtle">
          Visual interpretation and OCR have not been performed. Only text
          selectable by standard PDF/DOCX extraction is available.
        </p>
      )}

      {!!metadata.processing_steps?.length && (
        <p>
          <small>Steps: {metadata.processing_steps.join(" → ")}</small>
        </p>
      )}

      {!!metadata.failed_pages?.length && (
        <p className="alert" role="status">
          Pages with extraction failures: {metadata.failed_pages.join(", ")}
        </p>
      )}

      {!!metadata.tables?.length && (
        <details>
          <summary>Extracted tables ({metadata.tables.length})</summary>
          <p className="subtle">
            Table detection uses heuristic pattern matching on extracted text.
            Confidence reflects extraction method quality, not content accuracy.
          </p>
          <table>
            <thead>
              <tr>
                <th>Table ID</th>
                <th>Page</th>
                <th>Rows</th>
                <th>Columns</th>
                <th>Confidence</th>
              </tr>
            </thead>
            <tbody>
              {metadata.tables.map(t => (
                <tr key={t.table_id}>
                  <td><code>{t.table_id}</code></td>
                  <td>{t.page_number ?? "—"}</td>
                  <td>{t.row_count ?? "—"}</td>
                  <td>{t.col_count ?? "—"}</td>
                  <td>
                    {t.extraction_confidence != null
                      ? `${(t.extraction_confidence * 100).toFixed(0)}%`
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}

      {!!metadata.images?.length && (
        <details>
          <summary>
            Image metadata ({metadata.images.length} image
            {metadata.images.length !== 1 ? "s" : ""} detected)
          </summary>
          <p className="subtle">
            Image metadata includes page location and file size only.
            No visual content, descriptions, or OCR have been extracted.
          </p>
          <table>
            <thead>
              <tr>
                <th>Image ID</th>
                <th>Page</th>
                <th>Size</th>
              </tr>
            </thead>
            <tbody>
              {metadata.images.map(img => (
                <tr key={img.image_id}>
                  <td><code>{img.image_id}</code></td>
                  <td>{img.page_number ?? "—"}</td>
                  <td>
                    {img.byte_size != null
                      ? img.byte_size >= 1024
                        ? `${(img.byte_size / 1024).toFixed(1)} KB`
                        : `${img.byte_size} B`
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}

      {!!metadata.warnings?.length && (
        <details>
          <summary>Extraction warnings ({metadata.warnings.length})</summary>
          <ul>
            {metadata.warnings.map((w, i) => (
              <li key={i}>
                {w.page != null ? `Page ${w.page}: ` : ""}{w.reason ?? "Unknown warning"}
              </li>
            ))}
          </ul>
        </details>
      )}
    </details>
  );
}

export function SourceWorkspace({ projectId, documentId, initialVersionId, citationSpanId }: {
  projectId: string;
  documentId?: string;
  initialVersionId?: string;
  citationSpanId?: string;
}) {
  const session = useSession();
  const [project, setProject] = useState<Project | null>(null);
  const [documents, setDocuments] = useState<Documents | null>(null);
  const [document, setDocument] = useState<Document | null>(null);
  const [versionId, setVersionId] = useState("");
  const [spans, setSpans] = useState<Spans | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [manual, setManual] = useState(false);
  const [showUpload, setShowUpload] = useState(false);
  const keys = useRef(new Map<string, string>());
  const pending = useRef(false);
  const xhrRef = useRef<XMLHttpRequest | null>(null);
  const emptyPolls = useRef(0);
  const base = `/projects/${projectId}`;
  const version = document?.versions.find(v => v.id === versionId)
    ?? document?.versions.find(v => v.id === initialVersionId)
    ?? document?.versions[0];
  const canWrite = project?.status === "active" && (session.user.is_admin || project?.role === "lead" || project?.role === "member");
  useEffect(() => () => xhrRef.current?.abort(), []);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const p = await api<Project>(base, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setProject(p);
        let active = false;
        if (documentId) {
          const d = await api<Document>(`${base}/documents/${documentId}`, { signal: controller.signal });
          const selected = d.versions.find(v => v.id === versionId)
            ?? d.versions.find(v => v.id === initialVersionId)
            ?? d.versions[0];
          const [s, j] = await Promise.all([
            api<Spans>(`${base}/versions/${selected.id}/spans?page=${page}`, { signal: controller.signal }),
            api<Job>(`${base}/versions/${selected.id}/job`, { signal: controller.signal }),
          ]);
          if (controller.signal.aborted) return;
          setDocument(d); setSpans(s); setJob(j);
          // Parsing can finish between the document and job reads; refresh stale source data too.
          active = ["queued", "processing"].includes(selected.status) || ["queued", "running"].includes(j.status);
          if (!active && selected.status === "ready" && s.total === 0 && emptyPolls.current < 5) {
            emptyPolls.current += 1;
            active = true;
          } else if (s.total > 0) {
            emptyPolls.current = 0;
          }
        } else {
          const d = await api<Documents>(`${base}/documents?page=${page}`, { signal: controller.signal });
          if (controller.signal.aborted) return;
          setDocuments(d);
          active = d.items.some(item => item.versions.some(v => ["queued", "processing"].includes(v.status)));
        }
        if (active) timer = setTimeout(load, 2500);
      } catch (e) {
        if (!controller.signal.aborted) setError(message(e));
      }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [base, documentId, initialVersionId, page, reload, versionId]);
  useEffect(() => {
    if (!citationSpanId || !spans?.items.some(span => span.id === citationSpanId)) return;
    window.document.getElementById(`span-${citationSpanId}`)?.scrollIntoView({ block: "start" });
  }, [citationSpanId, spans]);

  function keyFor(body: string) {
    const key = keys.current.get(body) ?? crypto.randomUUID();
    keys.current.set(body, key);
    return key;
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    pending.current = true; setBusy(true); setError(""); setNotice(""); setProgress(0);
    const element = event.currentTarget;
    const fields = new FormData(element);
    const title = String(fields.get("title") ?? "").trim();
    const kind = String(fields.get("kind") ?? "scope");
    try {
      let result: Upload;
      if (manual) {
        const body = JSON.stringify({ title, kind, text: String(fields.get("text") ?? "") });
        result = await api<Upload>(`${base}/documents/manual${documentId ? `?document_id=${documentId}` : ""}`, {
          method: "POST", body, headers: { "Idempotency-Key": keyFor(body) },
        }, session.csrf_token);
      } else {
        const file = fields.get("file");
        if (!(file instanceof File) || file.size === 0) throw new Error("Select a non-empty file.");
        if (file.size > 10 * 1024 * 1024) throw new Error("Files must be at most 10 MB.");
        const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", await file.arrayBuffer())), n => n.toString(16).padStart(2, "0")).join("");
        const key = keyFor(JSON.stringify([title, kind, file.name, file.type, hash]));
        const params = new URLSearchParams({ title, kind, filename: file.name });
        if (documentId) params.set("document_id", documentId);
        result = await new Promise<Upload>((resolve, reject) => {
          const xhr = new XMLHttpRequest(); xhrRef.current = xhr;
          xhr.open("POST", `/api/v1${base}/documents?${params}`);
          xhr.setRequestHeader("Content-Type", file.type || "application/octet-stream");
          xhr.setRequestHeader("X-CSRF-Token", session.csrf_token);
          xhr.setRequestHeader("Idempotency-Key", key);
          xhr.timeout = 120000;
          xhr.upload.onprogress = e => { if (e.lengthComputable) setProgress(Math.round(100 * e.loaded / e.total)); };
          xhr.onerror = xhr.ontimeout = () => reject(new Error("Upload interrupted. Retry with the same file."));
          xhr.onabort = () => reject(new Error("Upload cancelled."));
          xhr.onload = () => {
            if (xhr.status === 401) window.location.replace("/login");
            try {
              const body = JSON.parse(xhr.responseText);
              if (xhr.status >= 200 && xhr.status < 300) resolve(body);
              else reject(new Error(body.error?.message ?? "Upload failed. Retry with the same file."));
            } catch { reject(new Error("Invalid upload response. Retry with the same file.")); }
          };
          xhr.send(file);
        });
      }
      keys.current.clear(); element.reset(); setShowUpload(false);
      setNotice(result.duplicate ? "Uploaded. Identical content already exists in this project; the new version is preserved." : "Uploaded privately. Parsing is queued.");
      setVersionId(result.version_id); setPage(1); setSpans(null); setReload(n => n + 1);
    } catch (e) { setError(message(e)); }
    finally { pending.current = false; setBusy(false); xhrRef.current = null; }
  }
  async function retry() {
    if (!version || pending.current) return;
    pending.current = true; setBusy(true); setError("");
    try {
      await api(`${base}/versions/${version.id}/retry`, { method: "POST", headers: { "Idempotency-Key": keyFor(`retry:${version.id}:${job?.attempts[0]?.number}`) } }, session.csrf_token);
      setReload(n => n + 1);
    } catch (e) { setError(message(e)); }
    finally { pending.current = false; setBusy(false); }
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">PROJECT SOURCES</div><h1>{document?.title ?? "Documents"}</h1><p>Keep the project brief, agreed scope, and later client requests here. Upload a brief or paste its text. After processing, open the source to check its contents, then continue to Requirements.</p></div></div>
    {error && <div className="alert" role="alert">{error} <button onClick={() => { setError(""); setReload(n => n + 1); }}>Refresh</button></div>}
    {notice && <div className="success" role="status">{notice}</div>}
    {!project && !error && <p role="status">Loading sources…</p>}
    {project && !canWrite && <p className="subtle">You can view and download sources. Uploading requires an active project and contributor access.</p>}
    {canWrite && documentId && <button className="source-version-toggle" disabled={busy} aria-expanded={showUpload} aria-controls="source-upload-form" onClick={() => setShowUpload(value => !value)}><Plus size={16} aria-hidden="true" />{showUpload ? "Close version upload" : "Add a new version"}</button>}
    {canWrite && (!documentId || showUpload) && <section id="source-upload-form" className="panel source-upload"><h2>{documentId ? "Add a new version" : "Add a document"}</h2>
      <p className="subtle">PDF, DOCX, UTF-8 TXT or Markdown · up to 10 MB. Originals are never replaced.</p>
      <label className="source-toggle"><input type="checkbox" checked={manual} disabled={busy} onChange={e => setManual(e.target.checked)} /> Enter manual text instead</label>
      <form onSubmit={submit}><fieldset disabled={busy}><div className="form-grid">
        <label>Document title<input name="title" required maxLength={200} defaultValue={document?.title ?? ""} /></label>
        <label>Document purpose<select name="kind" defaultValue={document?.kind ?? "scope"}><option value="scope">Scope</option><option value="change_request">Change request</option><option value="meeting_notes">Meeting notes</option><option value="other">Other</option></select></label>
      </div>{manual ? <label>Manually authored text<textarea name="text" required maxLength={100000} rows={8} /><small>Saved as a separate, explicitly labeled source version. It does not claim to be an exact extraction of the original.</small></label> : <label className="source-drop" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); const input = e.currentTarget.querySelector("input"); if (input && !busy) input.files = e.dataTransfer.files; }}>Source file<input name="file" type="file" accept=".pdf,.docx,.txt,.md" required /><small>Choose a file or drop it here.</small></label>}
      <button className="primary" type="submit">{busy ? "Uploading…" : manual ? "Save manual source" : "Upload source"}</button></fieldset></form>
      {busy && <div role="status"><progress max={100} value={progress} aria-label="Upload progress" /> {progress}% transferred; waiting for confirmation.</div>}
    </section>}
    {!documentId && documents && (documents.items.length > 0
      ? <WorkflowGuide title="Next: create source-backed requirements" prerequisite="Imported sources are evidence for drafting, not approved scope. A project lead reviews drafts and publishes the agreed scope." href={`${base}/requirements`} action={canWrite ? "Create requirement drafts" : "View requirements"}>
        Open an imported document below and confirm its text is readable. {canWrite ? "Then create requirement drafts from the agreed scope; AI extraction is optional and requires project consent." : "Then ask a project member to create requirement drafts from the agreed scope."}
      </WorkflowGuide>
      : <WorkflowGuide title="Start with the agreement" prerequisite="Use a text-based PDF, DOCX, TXT, or Markdown file, or paste text. Scanned images need a text version." href={`${base}/requirements`} action="Continue to requirements">Upload scope first. Open the saved document and check that its text is readable. Then turn that text into requirements. Label later requests as change requests so their purpose is clear.</WorkflowGuide>)}
    {!documentId && documents && <section className="panel"><h2>Document library</h2>{documents.items.length === 0 ? <p className="subtle">No documents yet. Add a source to begin.</p> : <ul className="source-list">{documents.items.map(d => <li key={d.id}><Link href={`${base}/documents/${d.id}`}>{d.title}</Link><span>{d.kind.replaceAll("_", " ")} · Version {d.versions[0].version_number} · {processingLabel(d.versions[0].status)}</span></li>)}</ul>}
      <div className="pagination"><button disabled={page === 1} onClick={() => setPage(p => p - 1)}>Previous</button><span>Page {page}</span><button disabled={page * 25 >= documents.total} onClick={() => setPage(p => p + 1)}>Next</button></div>
    </section>}
    {document && version && <section className="panel document-reader" id="document-reader" aria-labelledby="source-viewer-heading">
      <div className="document-reader-header">
        <div className="document-reader-title"><span className="document-file-icon"><FileText size={25} aria-hidden="true" /></span><div><span className="eyebrow">DOCUMENT WORKSPACE</span><h2 id="source-viewer-heading">Source viewer</h2><p>{version.filename}</p></div></div>
        <a className="reader-download" href={`/api/v1${base}/versions/${version.id}/download`}><Download size={16} aria-hidden="true" />Download original</a>
      </div>
      <div className="document-reader-meta"><span className={`badge ${version.status === "ready" ? "green" : ""}`}>{processingLabel(version.status)}</span><span>{version.byte_size >= 1048576 ? (version.byte_size / 1048576).toFixed(1) + " MB" : version.byte_size >= 1024 ? (version.byte_size / 1024).toFixed(1) + " KB" : version.byte_size + " bytes"}</span>{version.is_manual && <span>Manually authored</span>}<label>Version<select value={version.id} onChange={e => { setVersionId(e.target.value); setPage(1); setSpans(null); }}>{document.versions.map(v => <option key={v.id} value={v.id}>{v.version_number} / {v.filename}{v.is_manual ? " / Manually authored" : ""}</option>)}</select></label></div>
      {version.warning && <p className="reader-extraction-note" role="status">{version.warning}</p>}
      {(version.status === "ready" || version.status === "needs_manual_input") && version.extraction_metadata == null && (
        <p className="reader-extraction-note" role="status">
          Extraction metadata is not available for this version.
          Re-upload the document to generate table and image information.
        </p>
      )}
      {version.extraction_metadata != null && (
        <ExtractionMetadataPanel metadata={version.extraction_metadata as ExtractionMetadata} />
      )}
      {job?.error && <p className="alert" role="status">{job.error}</p>}
      {job?.status === "failed" && canWrite && <button disabled={busy} onClick={retry}>Retry parsing</button>}
      {["queued", "processing"].includes(version.status) && <p role="status">Parsing is {version.status}. This page updates automatically.</p>}
      {version.status === "ready" && Boolean(spans?.total) && <WorkflowGuide title="Next: create source-backed requirement drafts" prerequisite={canWrite ? "Create drafts manually or optionally extract them with AI. A lead reviews and publishes the agreed scope." : "A project member can draft requirements; a project lead reviews and publishes the agreed scope."} href={`${base}/requirements`} action={canWrite ? "Create requirement drafts" : "View requirements"}>
        This source is readable. Check its passages, then turn the agreed obligations into requirements. Imported documents do not approve scope by themselves.
      </WorkflowGuide>}
      <SourceReader key={version.id} spans={spans?.items ?? []} total={spans?.total ?? 0} loading={!spans} status={version.status} />
      {spans && spans.total > 25 && <div className="pagination"><button disabled={page === 1} onClick={() => { setSpans(null); setPage(p => p - 1); }}>Previous locations</button><span>Page {page}</span><button disabled={page * 25 >= spans.total} onClick={() => { setSpans(null); setPage(p => p + 1); }}>Next locations</button></div>}
      {job && <details><summary>Processing attempts ({job.attempts.length})</summary><ul>{job.attempts.map(a => <li key={a.number}>Attempt {a.number}: {a.status}</li>)}</ul></details>}
    </section>}
  </>;
}
