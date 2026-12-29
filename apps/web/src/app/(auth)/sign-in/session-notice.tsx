"use client";

import { useSearchParams } from "next/navigation";

/** Why the visitor landed here: their session ended, or they deleted their account. */
export function SessionNotice() {
  const params = useSearchParams();
  const deleted = params.has("deleted");
  if (!deleted && !params.has("expired")) return null;
  return (
    <p role="status" className="mt-4 rounded-md bg-surface-2 px-4 py-3 text-[0.9375rem] text-fg-muted">
      {deleted
        ? "Your account and everything in it is deleted. Signing in again starts a new, empty account."
        : "Your session ended, so please sign in again. Nothing was lost."}
    </p>
  );
}
