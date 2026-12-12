"use client";

import { useSearchParams } from "next/navigation";

/** Shown when a page sent the visitor here because their session ended. */
export function SessionNotice() {
  const expired = useSearchParams().has("expired");
  if (!expired) return null;
  return (
    <p role="status" className="mt-4 rounded-md bg-surface-2 px-4 py-3 text-[0.9375rem] text-fg-muted">
      Your session ended, so please sign in again. Nothing was lost.
    </p>
  );
}
