"use client";

import { useState } from "react";

export function QuotedPassage({ text, sourceHref }: { text: string; sourceHref?: string }) {
  const [exact, setExact] = useState(false);
  return <figure className="quoted-passage">
    <figcaption><span>Quoted passage</span>{sourceHref && <a href={sourceHref}>Open cited source evidence</a>}<button type="button" aria-pressed={exact} onClick={() => setExact(value => !value)}>{exact ? "Use reading layout" : "Show exact line breaks"}</button></figcaption>
    <blockquote className={exact ? "quote-exact" : "quote-reading"}>{text}</blockquote>
  </figure>;
}
