"use client";

import { useCallback, useEffect, useRef } from "react";

import { edgeScrollArmed, edgeScrollSpeed, scrollStep } from "@/lib/edge-scroll";

type Point = { x: number; y: number };

/**
 * Scrolls the window while a drag pointer rests near the top or bottom edge (rules in
 * `lib/edge-scroll.ts`). Motion keeps the dragged card under the pointer as the page
 * moves, and fires `onDrag` on each scroll, so the caller's hover logic stays current.
 */
export function useEdgeScroll() {
  const frame = useRef<number | null>(null);
  const clientY = useRef(0);
  const startY = useRef<number | null>(null);
  const armed = useRef(false);
  const carry = useRef(0);

  /** Call when the drag ends: stops scrolling and resets for the next drag. */
  const stop = useCallback(() => {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
    startY.current = null;
    armed.current = false;
    carry.current = 0;
  }, []);

  /** Call on every drag move with the pointer's page position (Motion's `info.point`). */
  const update = useCallback((pagePoint: Point) => {
    const y = pagePoint.y - window.scrollY;
    clientY.current = y;
    startY.current ??= y;
    armed.current ||= edgeScrollArmed(startY.current, y, window.innerHeight);
    if (!armed.current || frame.current !== null || edgeScrollSpeed(y, window.innerHeight) === 0) return;

    const tick = () => {
      const speed = edgeScrollSpeed(clientY.current, window.innerHeight);
      const bottom = document.documentElement.scrollHeight - window.innerHeight;
      const atEnd = speed < 0 ? window.scrollY <= 0 : window.scrollY >= bottom - 1;
      if (speed === 0 || atEnd) {
        frame.current = null;
        carry.current = 0;
        return;
      }
      const next = scrollStep(carry.current, speed);
      carry.current = next.carry;
      if (next.step !== 0) window.scrollBy(0, next.step);
      frame.current = requestAnimationFrame(tick);
    };
    frame.current = requestAnimationFrame(tick);
  }, []);

  useEffect(() => stop, [stop]);
  return { update, stop };
}
