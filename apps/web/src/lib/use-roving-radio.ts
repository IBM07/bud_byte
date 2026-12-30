"use client";

import { useRef, type KeyboardEvent } from "react";

/**
 * Keyboard of a radio group made of buttons: one tab stop, arrow keys (and Home/End) move and
 * select. `select` gets the new index and the button that now has focus.
 */
export function useRovingRadio(count: number, select: (index: number, el: HTMLButtonElement | null) => void) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  return (index: number, active: boolean) => ({
    ref: (el: HTMLButtonElement | null) => {
      refs.current[index] = el;
    },
    tabIndex: active ? 0 : -1,
    onKeyDown: (e: KeyboardEvent) => {
      const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
      const jump = e.key === "Home" ? 0 : e.key === "End" ? count - 1 : null;
      if (!step && jump === null) return;
      e.preventDefault();
      const next = jump ?? (index + step + count) % count;
      const el = refs.current[next];
      select(next, el);
      el?.focus();
    },
  });
}
