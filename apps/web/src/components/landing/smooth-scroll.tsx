"use client";

import type Lenis from "lenis";
import { useEffect } from "react";

/**
 * Lenis smooth scrolling, landing page only (docs/agents/ui.md). Off under reduced
 * motion and on touch devices, where native scrolling already feels right. Lenis moves
 * the real window scroll, so GSAP ScrollTrigger and Motion's useInView keep working.
 */

let lenis: Lenis | null = null;

/** Scrolls the window to `y`, through Lenis when it runs (keeps its smoothing in sync). */
export function scrollToY(y: number, opts: { immediate?: boolean } = {}) {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (lenis) lenis.scrollTo(y, { immediate: opts.immediate || reduce, duration: 1.1 });
  else window.scrollTo({ top: y, behavior: opts.immediate || reduce ? "auto" : "smooth" });
}

export function SmoothScroll() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce), (pointer: coarse)").matches) return;
    let destroy = () => {};
    let cancelled = false;
    import("lenis").then(({ default: LenisCtor }) => {
      if (cancelled) return;
      const instance = new LenisCtor({ autoRaf: true, lerp: 0.11, anchors: true, allowNestedScroll: true });
      lenis = instance;
      document.documentElement.classList.add("lenis");
      destroy = () => {
        instance.destroy();
        if (lenis === instance) lenis = null;
        document.documentElement.classList.remove("lenis");
      };
    });
    return () => {
      cancelled = true;
      destroy();
    };
  }, []);
  return null;
}
