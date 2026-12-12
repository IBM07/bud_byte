import "server-only";

import { cookies } from "next/headers";

// Cold-starting Render free can take 30-60 s; server renders wait for it inside <Suspense>.
const TIMEOUT_MS = 45_000;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    path: string,
  ) {
    super(`API ${path} answered ${status}`);
    this.name = "ApiError";
  }
}

/**
 * GET a JSON endpoint of the BudByte API with the visitor's session cookie forwarded.
 * Returns null on 401 (no or expired session) so callers can send the user to sign in;
 * any other failure throws an ApiError (or a network error) for the error boundary.
 */
export async function apiGet<T>(path: string): Promise<T | null> {
  const base = (process.env.API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");
  const cookie = (await cookies()).toString();
  const res = await fetch(`${base}${path}`, {
    cache: "no-store",
    headers: cookie ? { cookie } : {},
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (res.status === 401) return null;
  if (!res.ok) throw new ApiError(res.status, path);
  return (await res.json()) as T;
}
