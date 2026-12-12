"use client";

import { useEffect, useState } from "react";

import { cn } from "@/lib/cn";

import { Phone, type ApprovalControl } from "../phone";
import type { Chat, ChatLine } from "../story-data";
import { labelAt } from "./chapters";
import { setApproval, subscribeProgress, useApproval, useFallback } from "./story-store";

/** Roughly how many short bubbles tall a line is. */
const weight = (l: ChatLine) =>
  l.kind === "approval" ? 3 : l.kind === "nudge" || (l.kind === "bud" && l.text.length > 60) ? 2 : 1;

/** Height budget in bubbles: less on short screens (landscape phones, small phones). */
const budget = () =>
  window.matchMedia("(max-height: 520px)").matches ? 2 : window.matchMedia("(max-height: 700px)").matches ? 3 : 4;

/** Fits the 45% band: the phone's frame, header and thread each give way to the one below. */
const FIXED_THREAD = cn(
  "flex h-[min(calc(45svh-3rem),23rem)] flex-col side:h-auto",
  "[&>div]:min-h-0 [&>div]:w-full [&>div]:flex-1 [&>div>div]:min-h-0 [&>div>div>div:last-child]:min-h-0",
  "[&>div>div>div:last-child]:overflow-hidden [&>figcaption]:mt-1",
  // Short phones: smaller type and buttons, so a whole approval (warning header first) fits.
  "[@media(max-height:700px)]:[&_p]:text-[0.8125rem] [@media(max-height:700px)]:[&_button]:min-h-9",
  "[@media(max-height:700px)]:[&>div>div>div]:py-1.5",
  "[@media(max-height:700px)]:[&_.bg-warning-soft]:py-1 [@media(max-height:700px)]:[&_.bg-warning-soft+p]:py-1 [@media(max-height:700px)]:[&_div:has(>div>button)]:pb-2",
);

/** The newest lines that fit the budget; the newest one always shows. */
export function visibleLines(lines: ChatLine[], shown: number, max: number) {
  const out: ChatLine[] = [];
  let used = 0;
  for (let i = shown - 1; i >= 0; i--) {
    const w = weight(lines[i]);
    if (out.length > 0 && used + w > max) break;
    out.unshift(lines[i]);
    used += w;
  }
  return out;
}

/**
 * A scripted chat that builds as you scroll through its panel (p0..p1): line i arrives at
 * an even step, and only the newest lines that fit a height budget stay, so the card stays short enough to sit beside
 * or below the picture. Server HTML and reduced motion show every line.
 */
export function StoryChat({ chat, p0, p1, interactive = false }: { chat: Chat; p0: number; p1: number; interactive?: boolean }) {
  const total = chat.lines.length;
  // Lines reached so far and how many to keep; null until mounted (server: every line).
  const [view, setView] = useState<{ shown: number; keep: number } | null>(null);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const keep = budget();
    return subscribeProgress((p) => {
      const local = (p - p0) / (p1 - p0);
      // First line on arrival, the last by 30% of the panel, then hold: the finished
      // conversation stays up long enough to read (and ch7's Approve, to tap).
      const n = Math.max(1, Math.min(total, 1 + Math.floor((local / 0.3) * (total - 1) + 0.0001)));
      setView((prev) => (prev?.shown === n && prev.keep === keep ? prev : { shown: n, keep }));
    });
  }, [p0, p1, total]);

  const fallback = useFallback();
  const scripted = fallback ? null : view;
  const lines = scripted === null ? chat.lines : visibleLines(chat.lines, scripted.shown, scripted.keep);
  const approval = useApprovalControl(interactive);
  // Once it is scripted by scroll, the phone has a fixed height: the thread fills it from the
  // bottom, so the newest message is always in view and the card never changes height under
  // the reader. Server HTML and reduced motion (every line) keep their natural height, as do
  // short landscape screens, where the card sits beside the picture.
  return <Phone time={chat.time} lines={lines} compact fit approval={approval} className={scripted === null ? undefined : FIXED_THREAD} />;
}

/** The visitor's choice, or the story's: past ch7.approve, Alex has approved. */
function useApprovalControl(on: boolean): ApprovalControl | undefined {
  const chosen = useApproval();
  const [passed, setPassed] = useState(false);
  useEffect(() => {
    if (!on) return;
    const at = labelAt("ch7.approve");
    return subscribeProgress((p) => setPassed(p >= at));
  }, [on]);
  if (!on) return undefined;
  return {
    state: chosen === "approved" ? "approved-you" : passed ? "approved-auto" : chosen === "declined" ? "declined" : "pending",
    onApprove: () => setApproval("approved"),
    onDecline: () => setApproval("declined"),
  };
}
