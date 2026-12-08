"use client";

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function ProviderObservations({ result }: { result: Record<string, unknown> }) {
  const calls = Array.isArray(result.provider_observations) ? result.provider_observations.filter(record) : [];
  const metadata = record(result.model_metadata) ? result.model_metadata : null;
  const provider = typeof result.provider === "string" ? result.provider : metadata?.provider;
  return <details className="panel"><summary>Provider attempts, usage and failures</summary>
    {provider === "demo_fixture" && <p role="status" className="workflow-notice">
      Simulated AI inference using synthetic fixtures only. This is not a live model response.
    </p>}
    <p>Cost: unknown unless a verified charge is recorded. Missing token usage is unknown, not zero.</p>
    {record(result.failure) && <p role="status">{String(result.failure.category ?? "Provider failure")} · {String(result.failure.message ?? "Inspect the operation error")} · Retryable: {String(result.failure.retryable ?? "unknown")}</p>}
    {!calls.length && <p>No provider attempt observations were recorded for this run.</p>}
    {calls.length > 0 && <div className="table-scroll"><table>
      <caption>Recorded physical provider attempts; retries may consume usage</caption>
      <thead><tr><th scope="col">Attempt</th><th scope="col">Model</th><th scope="col">HTTP status</th><th scope="col">Latency ms</th><th scope="col">Retry delay s</th><th scope="col">Reported usage</th></tr></thead>
      <tbody>{calls.map((call, index) => <tr key={index}><td>{String(call.attempt ?? "unknown")}</td><td>{String(call.model ?? "See run model")}</td><td>{String(call.status ?? "No response")}</td><td>{String(call.elapsed_ms ?? "unknown")}</td><td>{String(call.retry_delay_seconds ?? "Not retried")}</td><td>{record(call.usage) ? JSON.stringify(call.usage) : "Unknown"}</td></tr>)}</tbody>
    </table></div>}
  </details>;
}
