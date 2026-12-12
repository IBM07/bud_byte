"use client";

import { Check, ShieldAlert, Sparkles, Timer } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";

import { LogoMark } from "@/components/shell/logo";
import { Highlight } from "@/components/ui/highlight";
import { cn } from "@/lib/cn";
import { duration, ease, spring } from "@/lib/motion";

import type { ChatLine } from "./story-data";

const lineKey = (l: ChatLine) => `${l.kind}:${l.text}`;

/** Renders `text` with `mark` wrapped in the highlighter. */
function Marked({ text, mark, delay = 0.25 }: { text: string; mark?: string; delay?: number }) {
  if (!mark) return <>{text}</>;
  const i = text.indexOf(mark);
  if (i < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, i)}
      <Highlight delay={delay}>{mark}</Highlight>
      {text.slice(i + mark.length)}
    </>
  );
}

/** Makes the approval card's buttons real (landing story, chapter 7). */
export type ApprovalControl = {
  /** "approved-you": the visitor tapped Approve; "approved-auto": the story approved. */
  state: "pending" | "declined" | "approved-you" | "approved-auto";
  onApprove: () => void;
  onDecline: () => void;
};

const APPROVAL_RESULT: Record<ApprovalControl["state"], string> = {
  pending: "",
  declined: "Okay. Nothing gets typed without an OK. (In this demo, Alex says yes as you scroll on.)",
  "approved-you": "Approved. BudByte is filling in the form on Alex's PC.",
  "approved-auto": "Alex approved from the bus. BudByte fills in the form on the PC.",
};

function ApprovalActions({ line, control }: { line: Extract<ChatLine, { kind: "approval" }>; control?: ApprovalControl }) {
  if (!control) {
    return (
      <div className="grid grid-cols-2 gap-2 px-3 pb-3 text-[0.875rem] font-medium">
        <span className="flex min-h-9 items-center justify-center rounded-md bg-primary text-on-primary">{line.actions[0]}</span>
        <span className="flex min-h-9 items-center justify-center rounded-md border border-border">{line.actions[1]}</span>
      </div>
    );
  }
  const approved = control.state === "approved-you" || control.state === "approved-auto";
  return (
    <div className="px-3 pb-3">
      {!approved && (
        <div className="grid grid-cols-2 gap-2 text-[0.875rem] font-medium">
          <button
            type="button"
            onClick={control.onApprove}
            className="min-h-11 rounded-md bg-primary [@media(max-height:520px)]:min-h-9 text-on-primary transition-[transform,background-color] duration-150 hover:bg-primary/90 active:scale-[0.97]"
          >
            {line.actions[0]}
          </button>
          <button
            type="button"
            onClick={control.onDecline}
            aria-pressed={control.state === "declined"}
            className="min-h-11 rounded-md border border-border [@media(max-height:520px)]:min-h-9 transition-[transform,background-color] duration-150 hover:bg-surface-2 active:scale-[0.97]"
          >
            {line.actions[1]}
          </button>
        </div>
      )}
      <p role="status" aria-live="polite" className={cn("text-[0.875rem] leading-snug empty:hidden", approved ? "flex items-start gap-2 text-fg" : "mt-2 text-fg-muted")}>
        {approved && (
          <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-success text-surface">
            <Check className="size-3.5" strokeWidth={3} aria-hidden="true" />
          </span>
        )}
        {APPROVAL_RESULT[control.state]}
      </p>
    </div>
  );
}

function Line({ line, approval }: { line: ChatLine; approval?: ApprovalControl }) {
  switch (line.kind) {
    case "you":
      return (
        <p className="ml-auto max-w-[82%] rounded-[1.1rem] rounded-br-md bg-primary px-3.5 py-2 text-[0.9375rem] leading-snug text-on-primary">
          {line.text}
        </p>
      );
    case "bud":
      return (
        <p className="mr-auto max-w-[86%] rounded-[1.1rem] rounded-bl-md border border-border bg-surface px-3.5 py-2 text-[0.9375rem] leading-snug">
          <Marked text={line.text} mark={line.mark} />
        </p>
      );
    case "memory":
      return (
        <div className="mx-auto flex w-[92%] items-start gap-2.5 rounded-lg border border-dashed border-primary/40 bg-primary-soft px-3 py-2.5">
          <Sparkles className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
          <div className="min-w-0">
            <p className="text-[0.9375rem] font-medium leading-snug">{line.text}</p>
            <p className="text-[0.8125rem] text-fg-muted">{line.meta}</p>
          </div>
        </div>
      );
    case "nudge":
      return (
        <div className="mr-auto w-[92%] overflow-hidden rounded-[1.1rem] rounded-bl-md border border-border bg-surface shadow-md">
          <p className="px-3.5 pb-3 pt-2.5 text-[0.9375rem] leading-snug">
            <Marked text={line.text} mark={line.mark} delay={0.35} />
          </p>
          <div className="grid grid-cols-2 border-t border-border text-[0.875rem] font-medium">
            <span className="flex items-center justify-center gap-1.5 py-2.5 text-primary">
              <Timer className="size-4" aria-hidden="true" />
              {line.actions[0]}
            </span>
            <span className="flex items-center justify-center border-l border-border py-2.5 text-fg-muted">
              {line.actions[1]}
            </span>
          </div>
        </div>
      );
    case "approval":
      return (
        <div className="mr-auto w-[94%] overflow-hidden rounded-[1.1rem] rounded-bl-md border border-warning/40 bg-surface shadow-md">
          <div className="flex items-center gap-2 bg-warning-soft px-3.5 py-2 text-[0.8125rem] font-medium text-fg">
            <ShieldAlert className="size-4 text-warning" aria-hidden="true" />
            {line.tier}
            <span className="font-normal text-fg-muted [@media(max-height:520px)]:hidden">· {line.meaning}</span>
          </div>
          <p className="px-3.5 py-2.5 text-[0.9375rem] leading-snug [@media(max-height:520px)]:py-1.5">{line.text}</p>
          <ApprovalActions line={line} control={approval} />
        </div>
      );
    case "done":
      return (
        <div className="mx-auto flex w-[92%] items-center gap-3 rounded-lg border border-success/30 bg-success-soft px-3 py-2.5">
          <motion.span
            initial={{ scale: 0.4, rotate: -30 }}
            animate={{ scale: 1, rotate: 0 }}
            transition={{ ...spring.bouncy, delay: 0.25 }}
            className="grid size-7 shrink-0 place-items-center rounded-full bg-success text-surface"
          >
            <Check className="size-4" strokeWidth={3} aria-hidden="true" />
          </motion.span>
          <div className="min-w-0">
            <p className="text-[0.9375rem] font-medium leading-snug line-through decoration-success/60 decoration-2">
              {line.text}
            </p>
            <p className="text-[0.8125rem] text-fg-muted">{line.meta}</p>
          </div>
        </div>
      );
  }
}

/**
 * A phone showing BudByte's chat in Telegram, drawn in BudByte's own visual language.
 * Lines shared between beats stay put (keyed by content); new ones enter, old ones leave.
 */
export function Phone({
  time,
  lines,
  className,
  compact = false,
  fit = false,
  approval,
}: {
  time: string;
  lines: ChatLine[];
  className?: string;
  compact?: boolean;
  /** Only as tall as its lines (no reserved chat area). */
  fit?: boolean;
  /** Real Approve / Not now buttons on the approval card. */
  approval?: ApprovalControl;
}) {
  const reduce = useReducedMotion();
  return (
    <figure className={cn("relative", className)} aria-label={`Demo: BudByte chat at ${time}`}>
      <div
        className={cn(
          "relative mx-auto flex flex-col overflow-hidden border border-border bg-bg shadow-lg",
          compact
            ? "w-full max-w-[22rem] rounded-[1.75rem]"
            : "aspect-[9/18.5] h-[min(42rem,calc(100dvh-9rem))] rounded-[2.6rem] p-1.5",
        )}
      >
        <div
          className={cn(
            "flex flex-1 flex-col overflow-hidden bg-surface-2/60",
            compact ? "rounded-[1.6rem]" : "rounded-[2.2rem]",
          )}
        >
          {!compact && (
            <div className="flex items-center justify-between px-6 pb-1 pt-3 text-[0.75rem] font-semibold tabular-nums">
              <span>{time}</span>
              <span className="h-5 w-20 rounded-full bg-fg/90" aria-hidden="true" />
              <span className="text-fg-muted">5G</span>
            </div>
          )}
          <div className="flex items-center gap-2.5 border-b border-border bg-surface px-4 py-2.5">
            <LogoMark className="size-8" />
            <div className="leading-tight">
              <p className="text-[0.9375rem] font-semibold">BudByte</p>
              <p className="text-[0.75rem] text-fg-muted">bot · in Telegram</p>
            </div>
            {compact && <span className="ml-auto text-[0.8125rem] font-medium tabular-nums text-fg-muted">{time}</span>}
          </div>
          <div className={cn("flex flex-1 flex-col justify-end gap-2.5 px-3 py-4", compact && !fit && "min-h-[15.5rem]", fit && "py-3")}>
            <AnimatePresence initial={false} mode="popLayout">
              {lines.map((line) => (
                <motion.div
                  key={lineKey(line)}
                  layout={!reduce}
                  initial={reduce ? { opacity: 0 } : { opacity: 0, y: 14, scale: 0.97 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={
                    reduce
                      ? { opacity: 0, transition: { duration: duration.fast } }
                      : { opacity: 0, y: -10, scale: 0.98, transition: { duration: duration.fast, ease: ease.in } }
                  }
                  transition={reduce ? { duration: duration.fast } : spring.gentle}
                  className="flex"
                >
                  <Line line={line} approval={approval} />
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        </div>
      </div>
      <figcaption className="mt-3 text-center text-[0.8125rem] text-fg-muted">Demo. Scripted conversation.</figcaption>
    </figure>
  );
}
