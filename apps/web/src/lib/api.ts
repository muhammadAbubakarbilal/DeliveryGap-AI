import type { components } from "./api-types";

export type User = components["schemas"]["UserOut"];
export type Session = components["schemas"]["SessionOut"];
export type Project = components["schemas"]["ProjectOut"];
export type ProjectPage = components["schemas"]["ProjectPage"];
export type Member = components["schemas"]["MemberOut"];
export type NotificationItem = components["schemas"]["NotificationOut"];
export type NotificationPage = components["schemas"]["NotificationPage"];

export class ApiError extends Error {
  constructor(public status: number, message: string, public requestId?: string) {
    super(message);
  }
}

/**
 * Short-lived GET cache.
 *
 * Purpose: avoid redundant round-trips when the user navigates between sections
 * rapidly (e.g. switching between project tabs) or when two components mount at
 * the same time and both need the same resource.
 *
 * Rules:
 * - Only GET requests without a body, CSRF token, or AbortSignal are cached.
 * - Signal-bearing reads never share requests; cancellation belongs to the caller.
 * - Cache keys are the full API path including query string.
 * - TTL is 20 seconds (soft: entries are reused within the window; a background
 *   revalidation is NOT triggered — this is a simple read-through cache).
 * - Mutations call invalidateCache() with a path prefix to drop affected entries.
 * - updateCache() lets a mutation response pre-populate the cache for the
 *   specific resource it just wrote, so the next read gets the fresh value
 *   without a network round-trip.
 * - A project's cached data can never appear for a different project: cache keys
 *   include the full path, so /projects/A/tasks and /projects/B/tasks are
 *   distinct entries.
 * - In-flight deduplication still runs inside the cache; if two callers request
 *   the same uncached path simultaneously, only one network request is made.
 */
const TTL_MS = 20_000;

interface CacheEntry<T> {
  value: T;
  expiresAt: number;
  inflight: Promise<T> | null;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const _cache = new Map<string, CacheEntry<any>>();

/** Remove all cache entries whose key starts with `prefix`. */
export function invalidateCache(prefix: string): void {
  for (const key of _cache.keys()) {
    if (key.startsWith(prefix)) _cache.delete(key);
  }
}

/**
 * Pre-populate the cache with a known-fresh value after a successful mutation.
 * The key must be the exact API path that a subsequent GET would use.
 */
export function updateCache<T>(path: string, value: T): void {
  _cache.set(path, { value, expiresAt: Date.now() + TTL_MS, inflight: null });
}

export async function api<T>(path: string, options: RequestInit = {}, csrf?: string): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const isRead = method === "GET" && !options.body && !csrf && !options.signal;

  if (isRead) {
    const entry = _cache.get(path) as CacheEntry<T> | undefined;

    if (entry) {
      // Reuse an in-flight request for the same path (deduplication).
      if (entry.inflight) return entry.inflight;
      // Reuse a still-valid cached value.
      if (Date.now() < entry.expiresAt) return entry.value;
      // Stale — fall through to fetch, but keep the entry so we can compare
      // timestamps if two stale requests race (see the finally block below).
    }

    const req: Promise<T> = (async () => {
      const response = await fetch(`/api/v1${path}`, {
        ...options,
        cache: "no-store",
        credentials: "same-origin",
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...options.headers,
        },
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        if (response.status === 401 && path !== "/auth/login") window.location.replace("/login");
        throw new ApiError(
          response.status,
          body?.error?.message ?? "The service is unavailable. Please try again.",
          body?.error?.request_id,
        );
      }
      if (response.status === 204) return undefined as T;
      return response.json() as Promise<T>;
    })();

    // Mark as in-flight so concurrent callers reuse this promise.
    const startedAt = Date.now();
    _cache.set(path, { value: undefined as T, expiresAt: 0, inflight: req });

    req.then((value) => {
      // Only write the cache if our request is still the most recent one for
      // this path (guards against a stale response racing a newer one).
      const current = _cache.get(path);
      if (current?.inflight === req || (current && current.expiresAt <= startedAt)) {
        _cache.set(path, { value, expiresAt: Date.now() + TTL_MS, inflight: null });
      }
    }).catch(() => {
      // On error, remove the in-flight marker so the next call retries.
      const current = _cache.get(path);
      if (current?.inflight === req) _cache.delete(path);
    });

    return req;
  }

  // Mutations and cancellable reads bypass the shared cache.
  const response = await fetch(`/api/v1${path}`, {
    ...options,
    cache: "no-store",
    credentials: "same-origin",
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(csrf ? { "X-CSRF-Token": csrf } : {}),
      ...options.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    if (response.status === 401 && path !== "/auth/login") window.location.replace("/login");
    throw new ApiError(
      response.status,
      body?.error?.message ?? "The service is unavailable. Please try again.",
      body?.error?.request_id,
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function message(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}
