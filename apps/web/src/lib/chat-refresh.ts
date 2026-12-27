/**
 * Keeps an open Chat page in step with the server, so turns from Telegram (or another tab) show up
 * without a reload. Polling, not push: the free hosts have no cheap always-open connection.
 * Schedule (docs/status/decisions.md, 2026-12-09): every 5 s while someone is using the page,
 * every 30 s after 2 idle minutes, stop after 15; at once when the tab or window comes back.
 */
import { useEffect, useLayoutEffect, useRef } from "react";

import { type ApiChatMessage, mapChatMessage } from "@/lib/data/map";
import type { ChatChip, ChatMessage, LlmTier } from "@/lib/data/types";

export interface ChatHistory {
  messages: ChatMessage[];
  tier: LlmTier;
}

export const POLL_ACTIVE_MS = 5_000;
export const POLL_IDLE_MS = 30_000;
const ACTIVE_FOR_MS = 2 * 60_000;
const STOP_AFTER_MS = 15 * 60_000;

/** The conversation as the server has it, "unauthorized" on 401, null on any other failure. */
export async function fetchHistory(signal?: AbortSignal): Promise<ChatHistory | "unauthorized" | null> {
  try {
    const res = await fetch("/api/chat/messages?limit=50", { cache: "no-store", signal });
    if (res.status === 401) return "unauthorized";
    if (!res.ok) return null;
    const body = (await res.json()) as { messages: ApiChatMessage[]; tier: LlmTier };
    return { messages: body.messages.map(mapChatMessage), tier: body.tier };
  } catch {
    return null;
  }
}

/** An optimistic message the server doesn't list yet is kept this long (its save may be in flight). */
const KEEP_UNSAVED_MS = 60_000;

/** Messages this page added itself before the server confirmed them (see ChatThread.send). */
const isOptimistic = (m: ChatMessage) => m.id.startsWith("u-") || m.id.startsWith("b-");

/** Same message: same text, or a reply the browser lost mid-stream that the server finished. */
const sameTurn = (local: ChatMessage, server: ChatMessage) =>
  local.role === server.role &&
  (local.text === server.text || (local.role === "buddy" && local.text !== "" && server.text.startsWith(local.text)));

function withChips(m: ChatMessage, chips: ChatChip[] | undefined): ChatMessage {
  const key = (list: ChatChip[] | undefined) => JSON.stringify((list ?? []).map((c) => [c.id, c.label, c.dueAt && Date.parse(c.dueAt), c.dueKind]));
  return key(m.chips) === key(chips) ? m : { ...m, chips };
}

/**
 * The server's list is the truth, but local message objects are reused wherever they match, so
 * React keys and the highlight on a fresh reply survive. Chips always follow the server: a to-do can be
 * added after the reply, or changed on Telegram.
 * Older local messages the server's 50-message window no longer covers are kept, so the page never
 * shrinks from the top. Returns `local` itself when nothing changed, so a quiet poll never re-renders.
 */
export function mergeHistory(local: ChatMessage[], server: ChatMessage[], now: number): ChatMessage[] {
  const byId = new Map(local.map((m) => [m.id, m]));
  const used = new Set<ChatMessage>();
  const out: (ChatMessage | undefined)[] = server.map((s) => {
    const same = byId.get(s.id);
    if (!same || used.has(same)) return undefined;
    used.add(same);
    return same;
  });

  // The page's own unconfirmed messages are the newest, so match them from the end. No time window:
  // the browser's and the server's clocks can differ by minutes.
  const pending = local.filter((l) => isOptimistic(l) && !used.has(l));
  for (let i = server.length - 1; i >= 0 && pending.length > 0; i--) {
    if (out[i]) continue;
    const s = server[i];
    const k = pending.findLastIndex((l) => sameTurn(l, s));
    if (k < 0) continue;
    const [l] = pending.splice(k, 1);
    used.add(l);
    out[i] = l.text === s.text ? l : { ...l, text: s.text };
  }
  const merged = out.map((m, i) => (m ? withChips(m, server[i].chips) : server[i]));

  const first = merged[0] ? local.findIndex((l) => l.id === merged[0].id) : -1;
  const older = first > 0 ? local.slice(0, first).filter((l) => !used.has(l)) : [];
  const unsaved = pending.filter((l) => now - Date.parse(l.at) < KEEP_UNSAVED_MS);
  const result = [...older, ...merged, ...unsaved];
  return result.length === local.length && result.every((m, i) => m === local[i]) ? local : result;
}

/**
 * Polls the conversation on the schedule above. `enabled: false` pauses it (a reply is streaming).
 * Returns `nudge`, to call when the user did something on the page (e.g. a send finished).
 */
export function useChatRefresh({
  enabled,
  onHistory,
  onUnauthorized,
}: {
  enabled: boolean;
  onHistory: (history: ChatHistory) => void;
  onUnauthorized: () => void;
}): () => void {
  const enabledRef = useRef(enabled);
  const onHistoryRef = useRef(onHistory);
  const onUnauthorizedRef = useRef(onUnauthorized);
  const nudgeRef = useRef<() => void>(() => {});
  const resumeRef = useRef<() => void>(() => {});

  // Layout effect: in place before the browser can deliver the next event (a focus right after a
  // reply finishes must not still see "streaming").
  useLayoutEffect(() => {
    const was = enabledRef.current;
    enabledRef.current = enabled;
    onHistoryRef.current = onHistory;
    onUnauthorizedRef.current = onUnauthorized;
    if (enabled && !was) resumeRef.current();
  });

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    let dueAt: number | null = null;
    let inflight: AbortController | null = null;
    let again = false; // asked to refresh while a request was running: its answer may be stale
    let startedAt = 0;
    let deferred = false; // a refresh came due while a reply was streaming: run it when it ends
    let lastActivity = Date.now();
    let lastSeen: string | null = null;
    let disposed = false;

    const hidden = () => document.visibilityState === "hidden";

    const cancel = () => {
      clearTimeout(timer);
      timer = undefined;
      dueAt = null;
    };

    const schedule = () => {
      cancel();
      if (disposed || hidden()) return;
      const idle = Date.now() - lastActivity;
      if (idle >= STOP_AFTER_MS) return; // stopped until the next activity
      const wait = idle >= ACTIVE_FOR_MS ? POLL_IDLE_MS : POLL_ACTIVE_MS;
      dueAt = Date.now() + wait;
      timer = setTimeout(() => void tick(), wait);
    };

    const tick = async () => {
      cancel();
      if (disposed || hidden()) return;
      if (!enabledRef.current) deferred = true;
      if (inflight || !enabledRef.current) return schedule();
      deferred = false;
      const controller = new AbortController();
      inflight = controller;
      again = false;
      startedAt = Date.now();
      const history = await fetchHistory(controller.signal);
      inflight = null;
      if (disposed) return;
      if (history === "unauthorized") return onUnauthorizedRef.current();
      if (again) return void tick();
      if (history && !enabledRef.current) {
        // A reply started streaming meanwhile: this list may predate it, and the stream owns the
        // end of the list. Try again when the reply ends.
        deferred = true;
      } else if (history) {
        const seen = history.messages.map((m) => m.id).join(",");
        if (lastSeen !== null && seen !== lastSeen) lastActivity = Date.now(); // a conversation is going on
        lastSeen = seen;
        onHistoryRef.current(history);
      }
      schedule();
    };

    /** Activity: poll quickly again, without resetting a quick poll that is already due. */
    const nudge = () => {
      lastActivity = Date.now();
      if (!inflight && (dueAt === null || dueAt - Date.now() > POLL_ACTIVE_MS)) schedule();
    };
    nudgeRef.current = nudge;
    resumeRef.current = () => {
      if (deferred) void tick();
    };

    /** Coming back (from Telegram, another tab): refresh at once. */
    const comeBack = () => {
      lastActivity = Date.now();
      // Returning to a tab fires visibilitychange and focus together: one request is enough.
      if (inflight) again ||= Date.now() - startedAt > 1_000;
      else void tick();
    };
    const onVisibility = () => (hidden() ? cancel() : comeBack());

    // Any sign of someone at the screen counts, including just moving the mouse or scrolling:
    // a window that never lost focus gets no focus event when they come back to it.
    const activity = ["pointerdown", "pointermove", "keydown", "wheel", "scroll"] as const;
    window.addEventListener("focus", comeBack);
    document.addEventListener("visibilitychange", onVisibility);
    for (const name of activity) window.addEventListener(name, nudge, { passive: true });
    schedule();

    return () => {
      disposed = true;
      cancel();
      inflight?.abort();
      window.removeEventListener("focus", comeBack);
      document.removeEventListener("visibilitychange", onVisibility);
      for (const name of activity) window.removeEventListener(name, nudge);
    };
  }, []);

  return () => nudgeRef.current();
}
