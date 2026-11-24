"use client";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return <main id="main-content" className="standalone-error"><h1>We couldn’t load this workspace.</h1><p>The service may be unavailable. Try again in a moment. If this continues, contact your workspace administrator.</p><button onClick={reset}>Try again</button></main>;
}
