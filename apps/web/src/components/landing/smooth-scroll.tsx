"use client";

import { useEffect } from "react";

/**
 * Lenis smooth scrolling, landing page only (docs/agents/ui.md). Off under reduced
 * motion and on touch devices, where native scrolling already feels right. Lenis moves
 * the real window scroll, so GSAP ScrollTrigger and Motion's useInView keep working.
 */
export function SmoothScroll() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce), (pointer: coarse)").matches) return;
    let destroy = () => {};
    let cancelled = false;
    import("lenis").then(({ default: Lenis }) => {
      if (cancelled) return;
      const lenis = new Lenis({ autoRaf: true, lerp: 0.11, anchors: true });
      document.documentElement.classList.add("lenis");
      destroy = () => {
        lenis.destroy();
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
