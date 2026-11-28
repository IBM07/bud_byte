/**
 * Motion tokens. Source of truth: design-system/budbyte/MASTER.md section 5.
 * CSS mirrors live in src/styles/tokens.css. Never inline other durations or springs.
 */
import type { Transition } from "motion/react";

export const duration = {
  fast: 0.12,
  base: 0.2,
  slow: 0.32,
  swipe: 0.42,
} as const;

export const ease = {
  out: [0.22, 1, 0.36, 1],
  in: [0.4, 0, 1, 1],
} as const;

export const spring = {
  /** Buttons, toggles, the nav indicator. */
  snappy: { type: "spring", stiffness: 520, damping: 38 },
  /** Cards, list reorder, layout changes. */
  gentle: { type: "spring", stiffness: 260, damping: 30 },
  /** Celebrations only (commitment done). */
  bouncy: { type: "spring", stiffness: 420, damping: 18 },
} as const satisfies Record<string, Transition>;

/** Delay for item `i` in a staggered list enter: 40ms each, capped at 6 items. */
export const stagger = (i: number) => Math.min(i, 6) * 0.04;
