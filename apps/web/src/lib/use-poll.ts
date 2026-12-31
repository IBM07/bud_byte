"use client";

import { useEffect, useEffectEvent } from "react";

import { ACTIVITY, POLL_ACTIVE_MS, pollWait } from "./poll";

/** Runs `ask` on the shared schedule while the page is visible, and at once when someone comes back. */
export function usePoll(ask: () => Promise<void>) {
  const onDue = useEffectEvent(ask);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    let dueAt: number | null = null;
    let asking = false;
    let ended = false;
    let lastActivity = Date.now();

    const cancel = () => {
      clearTimeout(timer);
      dueAt = null;
    };
    const schedule = () => {
      cancel();
      const wait = pollWait(Date.now() - lastActivity);
      if (ended || document.visibilityState !== "visible" || wait === null) return;
      dueAt = Date.now() + wait;
      timer = setTimeout(() => void tick(), wait);
    };
    const tick = async () => {
      if (asking) return;
      cancel();
      asking = true;
      await onDue();
      asking = false;
      schedule();
    };
    const active = () => {
      lastActivity = Date.now();
      if (!asking && (dueAt === null || dueAt - Date.now() > POLL_ACTIVE_MS)) schedule();
    };
    const back = () => {
      if (document.visibilityState !== "visible") return cancel();
      lastActivity = Date.now();
      void tick();
    };

    window.addEventListener("focus", back);
    document.addEventListener("visibilitychange", back);
    for (const name of ACTIVITY) window.addEventListener(name, active, { passive: true });
    schedule();
    return () => {
      ended = true;
      cancel();
      window.removeEventListener("focus", back);
      document.removeEventListener("visibilitychange", back);
      for (const name of ACTIVITY) window.removeEventListener(name, active);
    };
  }, []);
}
