"use client";

import { useEffect, useRef } from "react";

import { edgeSpeed } from "@/lib/edge-scroll";

/**
 * Scrolls the page while something is held near the top or bottom of the window. Call `hold`
 * with the pointer's place in the window on every move, and `release` when it is let go.
 * Motion keeps a dragged element under the pointer while the window scrolls.
 */
export function useEdgeScroll() {
  const y = useRef(0);
  const frame = useRef(0);

  const release = () => {
    cancelAnimationFrame(frame.current);
    frame.current = 0;
  };

  const hold = (clientY: number) => {
    y.current = clientY;
    if (frame.current || !edgeSpeed(clientY, window.innerHeight)) return;
    let last = performance.now();
    const step = (now: number) => {
      const speed = edgeSpeed(y.current, window.innerHeight);
      if (!speed) return release();
      window.scrollBy({ top: (speed * Math.min(now - last, 50)) / 1000, behavior: "instant" });
      last = now;
      frame.current = requestAnimationFrame(step);
    };
    frame.current = requestAnimationFrame(step);
  };

  useEffect(() => release, []);

  return { hold, release };
}
