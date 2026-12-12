"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";

import { cn } from "@/lib/cn";

import { probeDevice, scoreTier, type Tier } from "./engine/perf/device-tier";
import {
  SCENE,
  moodColor,
  samplePage,
  stageColor,
} from "./engine/sample-story";
import { chapterAt, stationAt } from "./chapters";
import { smoothstep } from "./engine/tracks";
import {
  getPage,
  getProgress,
  subscribePage,
  subscribeProgress,
} from "./story-store";

type RGB = [number, number, number];
const mixRgb = (a: RGB, b: RGB, t: number): RGB => [
  a[0] + (b[0] - a[0]) * t,
  a[1] + (b[1] - a[1]) * t,
  a[2] + (b[2] - a[2]) * t,
];
const css = (c: RGB) => `rgb(${c.map((v) => Math.round(v)).join(" ")})`;
/*
 * Paper follows the scene's mood: cooler in the chaos chapters, dim parchment at night,
 * warm cream in the golden hour. Contrast of --paper-ink (#23302a) on each tone, light
 * theme: default 13.6:1, chaos 11.3:1, golden 13:1, night 8.4:1; the muted body ink (85%
 * ink) stays >= 6:1 on all of them. Dark theme tints barely move (ink 12:1+).
 */
const PAPER = {
  light: {
    base: [255, 254, 248],
    chaos: [226, 232, 229],
    golden: [255, 247, 226],
    night: [216, 209, 188],
    ink: [35, 48, 42],
  },
  dark: {
    base: [28, 38, 34],
    chaos: [24, 32, 30],
    golden: [37, 33, 25],
    night: [21, 27, 36],
    ink: [223, 231, 226],
  },
} as const;

const DESKTOP_MS = 2800;

// A blocked or stale 3D chunk renders nothing: the flat picture simply stays.
const WorldCanvas = dynamic(
  () => import("./world-canvas").catch(() => ({ default: () => null })),
  { ssr: false },
);

/**
 * The picture behind the story: the mood colour, the highlighter band (full width, the
 * world's wipe edge matches it exactly), the full-bleed three.js world (tier 1+, loaded when
 * the browser is idle, crossfaded in on its first real frame) and, in the picture box, a
 * flat desk-and-Alex picture (tier 0 until P5's still frames; also the fallback if the
 * GPU context is lost). The picture box is also the free region the 3D shot is framed in,
 * so the picture and the words never share space (layout rule in story.tsx).
 * Colour and band update imperatively from the store.
 */
export function StoryStage() {
  const root = useRef<HTMLDivElement>(null);
  const band = useRef<HTMLDivElement>(null);
  const still = useRef<HTMLImageElement>(null);
  const [tier, setTier] = useState<Tier>(0);
  const [load, setLoad] = useState(false);
  const [ready, setReady] = useState(false);
  const [lost, setLost] = useState(false);
  const applyRef = useRef<() => void>(() => {});

  // The 3D chunk, and even the WebGL probe (creating a context boots the GPU process: it
  // blocks the main thread for 100 ms to over a second), wait until the page has loaded AND
  // either the visitor first interacts or a few idle seconds pass, so none of it competes
  // with first paint, hydration or total blocking time. The flat picture shows meanwhile.
  useEffect(() => {
    // Next keeps a left route's DOM hidden, so the :has([data-picture]) rules would follow
    // the visitor to sign-in; this class switches them off while the page is away.
    document.documentElement.classList.remove("landing-away");
    // Display font: requested only once the page has loaded (see globals.css .fonts-ready).
    const root = document.documentElement;
    // Right at load: the request starts after the hero has painted (so it is not part of what
    // the largest paint waits for) yet early enough that the swap is not seen mid-read.
    const ready = () => window.setTimeout(() => root.classList.add("fonts-ready"), 0);
    if (document.readyState === "complete") ready();
    else window.addEventListener("load", ready, { once: true });
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches)
      return () => document.documentElement.classList.add("landing-away");
    const ric =
      window.requestIdleCallback ??
      ((cb: () => void) => window.setTimeout(cb, 600));
    const cic = window.cancelIdleCallback ?? window.clearTimeout;
    const EVENTS = [
      "pointerdown",
      "pointermove",
      "wheel",
      "keydown",
      "touchstart",
      "scroll",
    ] as const;
    let idleId: number | undefined;
    let timer: number | undefined;
    let started = false;
    const stop = () => {
      for (const e of EVENTS) window.removeEventListener(e, go);
      if (idleId !== undefined) cic(idleId);
      window.clearTimeout(timer);
    };
    function go() {
      if (started) return;
      started = true;
      stop();
      idleId = ric(
        () => {
          const t = scoreTier(probeDevice());
          if (t === 0) return;
          setTier(t);
          setLoad(true);
        },
        { timeout: 1200 },
      );
    }
    // The poster covers the wait, so the gate only protects Lighthouse/first-load work:
    // first interaction starts the world at once; otherwise a short timer after load
    // (desktop's quicker GPUs and the 1.2 s idle timeout, phones a little later).
    const DELAY = window.matchMedia("(pointer: fine)").matches ? DESKTOP_MS : 2500;
    const armed = () => {
      for (const e of EVENTS)
        window.addEventListener(e, go, { passive: true, once: true });
      timer = window.setTimeout(go, DELAY);
    };
    if (document.readyState === "complete") armed();
    else window.addEventListener("load", armed, { once: true });
    return () => {
      document.documentElement.classList.add("landing-away");
      started = true;
      window.removeEventListener("load", armed);
      stop();
    };
  }, []);
  const onReady = useCallback(() => setReady(true), []);
  const onLost = useCallback(() => setLost(true), []);
  const onGone = useCallback(() => setReady(false), []);
  const show3d = load && !lost && tier > 0;
  const live = show3d && ready;
  // Stills are only for when the live world is not showing: re-check when that flips (e.g. the
  // GPU context is lost, so the poster has to catch up to the current chapter).
  useEffect(() => {
    applyRef.current();
  }, [live]);

  useEffect(() => {
    const apply = () => {
      const s = samplePage(getProgress(), getPage());
      const dark = document.documentElement.classList.contains("dark");
      const el = root.current;
      if (!el) return;
      // The final pull-back settles into the page: warmth fades so the stage colour lands on
      // the page background exactly and the next section follows with no band.
      const warm = s.warm * (1 - s.reveal);
      if (s.wipe > 0 && s.wipe < 1) {
        // During the wipe the page splits along the band's edge too (the 3D world splits per
        // pixel): a hard stop on a 102deg gradient, perpendicular to the band's 12deg slant.
        // The edge at mid-height sits at x = (-0.06 + 1.8 * wipe) * width (uniforms.ts).
        const w = el.clientWidth;
        const h = el.clientHeight;
        const dx = Math.sin((102 * Math.PI) / 180);
        const dy = -Math.cos((102 * Math.PI) / 180);
        const len = Math.abs(w * dx) + Math.abs(h * dy);
        const stop = len / 2 + ((-0.06 + 1.8 * s.wipe) * w - w / 2) * dx;
        const to = moodColor(s.clarityTo, warm, dark);
        const from = moodColor(s.clarityFrom, warm, dark);
        el.style.backgroundColor = from;
        el.style.backgroundImage = `linear-gradient(102deg, ${to} ${stop.toFixed(1)}px, ${from} ${stop.toFixed(1)}px)`;
      } else {
        el.style.backgroundImage = "";
        el.style.backgroundColor = stageColor(s, dark);
      }
      // Ink reads on whatever the mood is: light ink in the dark, pine ink in the light.
      el.style.color =
        dark || s.clarity < 0.3 || s.night > 0.5
          ? SCENE.inkOnDark
          : SCENE.inkOnLight;
      // Paper tone for the cards: published on <html> so every card reads it (no React renders).
      const P = PAPER[dark ? "dark" : "light"];
      let paper = mixRgb(
        P.base as RGB,
        P.chaos as RGB,
        1 - smoothstep(0.1, 0.6, s.clarity),
      );
      paper = mixRgb(paper, P.golden as RGB, warm);
      paper = mixRgb(paper, P.night as RGB, s.night);
      const rs = document.documentElement.style;
      rs.setProperty("--paper", css(paper));
      rs.setProperty("--paper-ink", css(P.ink as RGB));
      // The still follows the story while the live world is not showing (tier 0, or before
      // the 3D has loaded): hero first, then one frame per chapter and station.
      const img = still.current;
      if (img && !el.hasAttribute("data-ready")) {
        const q = getPage();
        const id = stationAt(q);
        const name =
          q > 0 && id
            ? `st-${id}`
            : chapterAt(getProgress()).n === 1
              ? "hero"
              : `ch${chapterAt(getProgress()).n}`;
        // The theme is part of the key, so toggling it swaps the frame too.
        const key = `${dark ? "dark" : "light"}:${name}`;
        if (img.dataset.key !== key) {
          img.dataset.key = key;
          if (name === "hero") img.style.opacity = "0";
          else {
            const next = new Image();
            next.src = `/story/${name}${dark ? "-dark" : ""}.webp`;
            next.decode().then(
              () => {
                if (img.dataset.key !== key) return;
                img.src = next.src;
                img.style.opacity = "1";
              },
              () => {},
            );
          }
        }
      }
      if (band.current) {
        band.current.style.opacity = s.wipe > 0 && s.wipe < 1 ? "1" : "0";
        band.current.style.transform = `translateX(${-40 + s.wipe * 180}vw) skewX(-12deg)`;
      }
    };
    applyRef.current = apply;
    const unsub = subscribeProgress(apply);
    const unsubPage = subscribePage(apply);
    // The theme toggle changes colours without a scroll: re-apply.
    const mo = new MutationObserver(apply);
    mo.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    return () => {
      unsub();
      unsubPage();
      mo.disconnect();
      document.documentElement.style.removeProperty("--paper");
      document.documentElement.style.removeProperty("--paper-ink");
    };
  }, []);

  return (
    <div
      ref={root}
      data-tier={show3d ? tier : 0}
      data-ready={show3d && ready ? "" : undefined}
      className="absolute inset-0 overflow-hidden bg-bg text-fg transition-[background-color] duration-300"
    >
      {/* The poster: a real frame of this scene (scripts/render-stills.mjs), there from the
          first paint, so the page never shows a flat placeholder. Tier 0 keeps it (one still
          per chapter and station, swapped in apply()). When the live world has its first
          frame the canvas fades in over it (600 ms), then the poster is dropped. The tiny
          data-URI fallback keeps reduced-motion visitors (stage hidden) from fetching it. */}
      <div
        aria-hidden="true"
        className="absolute inset-0"
        style={{
          opacity: show3d && ready ? 0 : 1,
          transition: "opacity 0s linear 700ms",
        }}
      >
        {/* Variants follow the .dark class (ThemeToggle), not the OS setting: the light picture
            is eager, the dark one lazy so it is only fetched when .dark shows it. */}
        <picture className="dark:hidden">
          <source
            media="(prefers-reduced-motion: no-preference) and (orientation: portrait)"
            srcSet="/story/hero-portrait.webp"
          />
          <source
            media="(prefers-reduced-motion: no-preference)"
            srcSet="/story/hero.webp"
          />
          <img
            alt=""
            src="data:image/gif;base64,R0lGODlhAQABAAAAACw="
            fetchPriority="high"
            decoding="async"
            className="size-full object-cover object-center"
          />
        </picture>
        <picture className="hidden dark:block">
          <source
            media="(prefers-reduced-motion: no-preference) and (orientation: portrait)"
            srcSet="/story/hero-portrait-dark.webp"
          />
          <source
            media="(prefers-reduced-motion: no-preference)"
            srcSet="/story/hero-dark.webp"
          />
          <img
            alt=""
            src="data:image/gif;base64,R0lGODlhAQABAAAAACw="
            loading="lazy"
            decoding="async"
            className="size-full object-cover object-center"
          />
        </picture>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          ref={still}
          alt=""
          decoding="async"
          style={{ opacity: 0 }}
          className="absolute inset-0 size-full object-cover object-center transition-opacity duration-300"
        />
      </div>
      {show3d && (
        <div
          className={cn(
            "absolute inset-0 transition-opacity duration-[600ms] ease-out",
            ready ? "opacity-100" : "opacity-0",
          )}
        >
          <WorldCanvas
            tier={tier as 1 | 2 | 3}
            onReady={onReady}
            onLost={onLost}
            onGone={onGone}
          />
        </div>
      )}
      {/* The picture's box: the open space from under the nav down to the caption band (--cap,
          story.tsx); on short landscape screens, right of the words. Nothing else ever draws
          here. Invisible when the 3D world runs: the world frames its subject inside it. */}
      <div
        data-picture
        className="absolute inset-x-0 top-0 h-[calc(100svh-var(--cap))] pt-14 lg:pt-16 side:inset-y-0 side:left-(--col) side:right-4 side:h-auto side:pb-6"
      >
        <div className="relative size-full">
        </div>
      </div>
      <div
        ref={band}
        className="absolute inset-y-0 left-0 w-[34vw] bg-highlight opacity-0 mix-blend-multiply dark:mix-blend-screen"
      />
    </div>
  );
}
