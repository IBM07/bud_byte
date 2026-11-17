"use client";

import { motion } from "motion/react";

import { cn } from "@/lib/cn";
import { duration, ease } from "@/lib/motion";

/**
 * BudByte's signature: a highlighter mark that swipes in from the left behind text.
 * Use it only for things BudByte remembered or the one thing that needs attention.
 * The mark sits behind the text (z-index), so contrast is fg-on-highlight (>= 8:1).
 */
export function Highlight({
  children,
  className,
  delay = 0,
  animate = true,
}: {
  children: React.ReactNode;
  className?: string;
  delay?: number;
  /** Set false to show the mark without the swipe (e.g. lists re-rendering). */
  animate?: boolean;
}) {
  return (
    <span className={cn("relative isolate inline", className)}>
      <motion.span
        aria-hidden="true"
        className="absolute -inset-x-1 inset-y-[0.08em] -z-10 origin-left rounded-[0.35em_0.2em_0.4em_0.25em] bg-highlight"
        initial={animate ? { scaleX: 0, opacity: 0.6 } : false}
        animate={{ scaleX: 1, opacity: 1 }}
        transition={{ duration: duration.swipe, ease: ease.out, delay }}
      />
      {children}
    </span>
  );
}
