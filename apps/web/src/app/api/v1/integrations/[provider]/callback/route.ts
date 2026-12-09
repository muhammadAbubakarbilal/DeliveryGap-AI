import type { NextRequest } from "next/server";

// Keep OAuth codes out of the generic rewrite proxy's connection-error logs.
// All authorization/state/token behavior remains in FastAPI.
export async function GET(request: NextRequest, { params }: { params: Promise<{ provider: string }> }) {
  const { provider } = await params;
  const headers = { "Cache-Control": "no-store", "Referrer-Policy": "no-referrer" };
  if (provider !== "jira" && provider !== "drive") {
    return Response.json({ detail: "Integration not found" }, { status: 404, headers });
  }
  const target = new URL(`/api/v1/integrations/${provider}/callback`, process.env.INTERNAL_API_URL ?? "http://127.0.0.1:8000");
  for (const name of ["state", "code", "error"]) {
    const value = request.nextUrl.searchParams.get(name);
    if (value !== null) target.searchParams.set(name, value);
  }
  try {
    const upstream = await fetch(target, {
      headers: { Cookie: request.headers.get("cookie") ?? "" },
      redirect: "manual", cache: "no-store", signal: AbortSignal.timeout(30_000),
    });
    const location = upstream.headers.get("location");
    if (location?.startsWith("/projects/")) {
      const redirectHeaders = new Headers(headers);
      const redirectUrl = new URL(location, request.url);
      redirectUrl.searchParams.set("connected", provider);
      redirectHeaders.set("Location", redirectUrl.toString());
      return new Response(null, { status: 303, headers: redirectHeaders });
    }
    console.error("integration_callback_upstream", {
      provider,
      status: upstream.status,
      hasLocation: Boolean(location),
    });
    const responseHeaders = new Headers(headers);
    responseHeaders.set("Content-Type", upstream.headers.get("content-type") ?? "application/json");
    return new Response(await upstream.text(), { status: upstream.status, headers: responseHeaders });
  } catch {
    return Response.json({ detail: "Authorization callback is unavailable. Return to Integrations and reconnect." }, { status: 503, headers });
  }
}
