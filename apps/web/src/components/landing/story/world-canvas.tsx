"use client";

import { useEffect, useRef } from "react";

import { createWorld, type WorldStats } from "./engine/create-world";
import { getApproval, getMotion, setLive, subscribeApproval, subscribeMotion, subscribePage, subscribeProgress } from "./story-store";

declare global {
  interface Window {
    __world?: { stats: () => WorldStats };
  }
}

/**
 * Mounts the full-bleed three.js world into the fixed stage layer. Loaded lazily (next/dynamic, ssr:false)
 * only on tier 1+ devices; feeds it story progress and theme changes; reports the first
 * real frame (the stage then crossfades from its flat picture) and context loss.
 */
export default function WorldCanvas({
  tier,
  onReady,
  onLost,
}: {
  tier: 1 | 2 | 3;
  onReady: () => void;
  onLost: () => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const cb = useRef({ onReady, onLost });
  useEffect(() => {
    cb.current = { onReady, onLost };
  }, [onReady, onLost]);

  useEffect(() => {
    if (!host.current) return;
    const world = createWorld(host.current, {
      tier,
      // The picture box's content box (inside the nav clearance padding) is the free region.
      frame: () => document.querySelector("[data-picture] > div")?.getBoundingClientRect() ?? null,
      reducedShake: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
      onReady: () => {
        setLive(true);
        cb.current.onReady();
      },
      onLost: () => {
        setLive(false);
        cb.current.onLost();
      },
    });
    const unsub = subscribeProgress((p) => world.setProgress(p));
    const unsubPage = subscribePage((q) => world.setPage(q));
    world.setPaused(getMotion().paused);
    const unsubMotion = subscribeMotion(() => world.setPaused(getMotion().paused));
    world.setApproved(getApproval() === "approved");
    const unsubApproval = subscribeApproval(() => world.setApproved(getApproval() === "approved"));
    const mo = new MutationObserver(() => world.setTheme());
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    document.fonts.ready.then(() => world.setTheme());
    if (new URLSearchParams(location.search).has("debug")) window.__world = { stats: world.stats };
    return () => {
      unsub();
      unsubPage();
      unsubMotion();
      unsubApproval();
      setLive(false);
      mo.disconnect();
      world.dispose();
      delete window.__world;
    };
  }, [tier]);

  return <div ref={host} className="absolute inset-0" />;
}
