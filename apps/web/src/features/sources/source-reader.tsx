"use client";

import { useState } from "react";
import { BookOpen, FileText, Hash } from "lucide-react";
import type { components } from "@/lib/api-types";
import { readingBlocks } from "./source-reading";

type Span = components["schemas"]["SpanOut"];

export function SourceReader({ spans, total, loading, status }: {
  spans: Span[]; total: number; loading: boolean; status: string;
}) {
  const [exact, setExact] = useState(false);
  if (loading) return <p role="status" className="reader-empty">Loading source locations…</p>;
  if (!spans.length) return <div className="reader-empty"><FileText size={28} aria-hidden="true" /><h3>No extracted text to display yet</h3><p>{["queued", "processing"].includes(status) ? "The document is being processed. Source locations will appear here when ready." : status === "ready" || status === "needs_manual_input" ? "No readable passages were extracted. Upload a text-based copy or enter the source text manually before drafting requirements." : "Check the processing status above, or download the original document."}</p></div>;
  return <>
    <div className="reader-toolbar">
      <div><BookOpen size={18} aria-hidden="true" /><strong>Document reader</strong><span>{total} source {total === 1 ? "location" : "locations"}</span></div>
      <div role="group" aria-label="Text display" className="reader-modes"><button type="button" aria-pressed={!exact} onClick={() => setExact(false)}>Reading layout</button><button type="button" aria-pressed={exact} onClick={() => setExact(true)}>Exact text</button></div>
    </div>
    <p className="reader-mode-note">{exact ? "Original extracted spacing and line breaks. Use this view to verify an exact quote." : "Line wrapping is adjusted for reading. Switch to Exact text to verify spacing and citations; no source content is rewritten."}</p>
    <div className="reader-layout">
      <nav aria-label="Source locations" className="reader-outline"><span className="eyebrow">IN THIS DOCUMENT</span><p>{spans.length < total ? "Locations on this results page" : "Jump to a source location"}</p>{spans.map(span => <a key={span.id} href={`#span-${span.id}`}><FileText size={15} aria-hidden="true" /><span>{span.locator}</span></a>)}</nav>
      <div className="reader-pages">{spans.map(span => <article className="reader-page" id={`span-${span.id}`} key={span.id} aria-labelledby={`heading-${span.id}`}>
        <header><div><span className="eyebrow">SOURCE LOCATION</span><h3 id={`heading-${span.id}`}>{span.locator}</h3></div><a className="reader-permalink" href={`#span-${span.id}`} aria-label={`Link to ${span.locator}`}><Hash size={17} aria-hidden="true" /></a></header>
        {exact ? <pre className="reader-exact">{span.text || "No text at this location."}</pre> : <div className="reader-prose">{readingBlocks(span.text || "No text at this location.").map((block, index) => block.heading ? <h4 key={index}>{block.text}</h4> : <p key={index}>{block.text}</p>)}</div>}
        <footer><details><summary>Citation details</summary><p>Characters {span.char_start}–{span.char_end} within this source location. The original source text and its citation anchors are preserved.</p></details><a href="#document-reader">Back to reader controls ↑</a></footer>
      </article>)}</div>
    </div>
  </>;
}
