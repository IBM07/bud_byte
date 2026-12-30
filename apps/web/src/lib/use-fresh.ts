"use client";

import { useRouter } from "next/navigation";
import { useEffect, useEffectEvent, useRef } from "react";

const REFRESH_EVERY_MS = 30_000;

/**
 * Calls `take` when the server sent newer data than the page started with. Next keeps visited pages
 * alive, so `useState(initial)` alone would show old data on return. While `hold` is true (someone is
 * editing) the data waits.
 *
 * Returns `skip`: drops what is waiting. Call it after a save, whose answer is newer.
 */
export function useFresh<T>(initial: T, take: (fresh: T) => void, hold = false) {
  const taken = useRef(initial);
  const latest = useRef(initial);
  const onFresh = useEffectEvent(take);
  useEffect(() => {
    latest.current = initial;
    // Effects also run again when a hidden page comes back, still with the old data.
    if (hold || taken.current === initial) return;
    taken.current = initial;
    onFresh(initial);
  }, [initial, hold]);
  return () => {
    taken.current = latest.current;
  };
}

/** Asks the server again when the user comes back to this window, at most every 30 seconds. */
export function useFocusRefresh() {
  const router = useRouter();
  const last = useRef(0);
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState !== "visible" || Date.now() - last.current < REFRESH_EVERY_MS) return;
      last.current = Date.now();
      router.refresh();
    };
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [router]);
}
