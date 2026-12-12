"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/**
 * Saves the browser's time zone on the account when it differs from the saved one, then
 * re-renders so every time on the page uses it. The api also uses it to tell the buddy which
 * messages were sent "today". Renders nothing; a failure just leaves the old zone in place.
 */
export function TimezoneSync({ saved }: { saved: string }) {
  const router = useRouter();

  useEffect(() => {
    let zone: string;
    try {
      zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    } catch {
      return;
    }
    if (!zone || zone === saved) return;
    const ctl = new AbortController();
    void (async () => {
      try {
        const res = await fetch("/api/me", {
          method: "PATCH",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ timezone: zone }),
          signal: ctl.signal,
        });
        if (res.ok) router.refresh();
      } catch {
        // Offline or aborted: try again on the next page load.
      }
    })();
    return () => ctl.abort();
  }, [saved, router]);

  return null;
}
