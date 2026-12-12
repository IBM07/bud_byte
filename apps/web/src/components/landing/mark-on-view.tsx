"use client";

import { useInView } from "motion/react";
import { useRef } from "react";

import { cn } from "@/lib/cn";

/**
 * The highlighter swipe, started when the mark scrolls into view (the app's
 * <Highlight> swipes on mount, which is right for screens but not for a long page).
 */
export function MarkOnView({
  children,
  delay = 0,
  className,
  active,
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
  /** Force the state instead of watching the viewport (pinned story). */
  active?: boolean;
}) {
  const ref = useRef<HTMLElement>(null);
  // No bottom margin: story cards dock at the foot of the screen and would never count as in
  // view. A faded card's swipe is held back by [data-pending] (globals.css).
  const inView = useInView(ref, { once: true });
  const on = active ?? inView;
  return (
    <mark
      ref={ref}
      className={cn("highlight", on ? "highlight-animate" : "highlight-off", className)}
      style={{ "--highlight-delay": `${delay}s` } as React.CSSProperties}
    >
      {children}
    </mark>
  );
}

/** Splits `text` around `mark` and highlights that part. */
export function MarkedText({ text, mark, delay, active }: { text: string; mark: string; delay?: number; active?: boolean }) {
  const i = text.indexOf(mark);
  if (i < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, i)}
      <MarkOnView delay={delay} active={active}>
        {mark}
      </MarkOnView>
      {text.slice(i + mark.length)}
    </>
  );
}
