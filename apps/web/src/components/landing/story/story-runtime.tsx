"use client";

import { useEffect, useState } from "react";

import { CHAPTERS } from "./chapters";
import { clockLabel, sampleStory } from "./engine/sample-story";
import { smoothstep } from "./engine/tracks";
import { getPage, getProgress, subscribePage, subscribeProgress, useProgress } from "./story-store";
import { seek, useStoryProgress } from "./use-story-progress";

/** Mounts the scroll timeline once; shows the pacing HUD with `?debug`. */
export function StoryRuntime() {
  useStoryProgress();
  useCardFader();
  const [debug, setDebug] = useState(false);
  useEffect(() => {
    const on = new URLSearchParams(location.search).has("debug");
    if (on) queueMicrotask(() => setDebug(true));
  }, []);
  return debug ? <DebugHud /> : null;
}

/**
 * One card at a time (legibility rule 1): each card is fully visible only during its own
 * share of the timeline and cross-fades at the edges, so a card leaving never overlaps the
 * one arriving. Story cards run on p (data-p0/p1), station cards on q (data-q0/q1); the
 * last story card also leaves as the first station arrives. Off under reduced motion (the
 * chapters just stack). A card holding keyboard focus stays visible while the story stays put,
 * so tabbing into a faded card shows it; faded cards ignore the pointer. It also publishes
 * the most visible story card's top edge (--bar-top) for the chapter control that sits on it.
 */
function useCardFader() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const make = (el: HTMLElement, a: string, b: string, axis: "p" | "q") => ({ el, axis, a: Number(el.dataset[a]), b: Number(el.dataset[b]) });
    const cards = [
      ...[...document.querySelectorAll<HTMLElement>("[data-card]")].map((el) => make(el, "p0", "p1", "p")),
      ...[...document.querySelectorAll<HTMLElement>("[data-qcard]")].map((el) => make(el, "q0", "q1", "q")),
    ];
    // Cards holding keyboard focus stay visible, but only while the story stays where it was
    // when focus arrived (the card's own range, or a hair around that point for a card tabbed
    // into out of turn). Scrolling on drops it, so a focused old card never overlaps the next.
    const focused = new Map<HTMLElement, [number, number]>();
    const cleanups: (() => void)[] = [];
    const NAV_CLEAR = 76; // px: nav pills (12 + ~44) + breathing room; cards fade out before this
    type Card = (typeof cards)[number];
    const axisValue = (c: Card) => (c.axis === "p" ? getProgress() : getPage());
    const paperOf = (c: Card) => (c.axis === "p" ? c.el : c.el.querySelector<HTMLElement>("[data-paper]"));
    const bar = document.querySelector<HTMLElement>("[data-chapter-bar]");
    let barTop = "";
    // The translateY last written to each paper, so its untransformed top can be recovered.
    const ty = new Map<HTMLElement, number>();
    const apply = () => {
      const p = getProgress();
      const q = getPage();
      // Phase 1 (pure maths): every card's fade and offset.
      const plan = cards.map((c) => {
        let fadeIn: number;
        let fadeOut: number;
        if (c.axis === "p") {
          const local = (p - c.a) / (c.b - c.a);
          fadeIn = c.a === 0 ? 1 : smoothstep(0, 0.12, local);
          // The closing card hands over to the first station's card.
          fadeOut = c.b >= 1 ? 1 - smoothstep(0, 0.012, q) : 1 - smoothstep(0.76, 0.9, local);
        } else {
          const local = (q - c.a) / (c.b - c.a);
          fadeIn = smoothstep(0.12, 0.24, local); // after the previous card has gone
          fadeOut = c.b >= 1 ? 1 : 1 - smoothstep(0.66, 0.8, local);
        }
        const hold = focused.get(c.el);
        if (hold) {
          const v = axisValue(c);
          if (v < hold[0] || v > hold[1]) focused.delete(c.el);
        }
        let o = focused.has(c.el) ? 1 : Math.min(fadeIn, fadeOut);
        if (o < 0.02) o = 0; // fully gone, no faint ghost lingering over the next shot
        return { c, fadeIn, fadeOut, o, paper: paperOf(c), top: 0, skew: 0 };
      });
      // Phase 2 (reads only): the untransformed top of each card that can be seen, so the
      // parallax we write never feeds back into what we measure (and no read follows a write).
      for (const x of plan) {
        if (!(x.o > 0 && x.paper)) continue;
        const r = x.paper.getBoundingClientRect();
        x.top = r.top - (ty.get(x.paper) ?? 0);
        // A tilted card's box is taller than the card: its top edge, mid-width, is this far down.
        x.skew = (r.height - x.paper.offsetHeight) / 2;
      }
      let best = 0;
      let edge: number | null = null;
      // Phase 3 (writes only).
      for (const { c, fadeIn, fadeOut, paper, top, skew, o: fade } of plan) {
        let o = fade;
        // Cards never slide under the nav pills: a card whose top has risen into the nav's
        // band fades out first (a pinned card sits at --hold, below it, and is untouched).
        if (o > 0 && paper && !focused.has(c.el)) o *= smoothstep(NAV_CLEAR - 36, NAV_CLEAR, top);
        c.el.style.opacity = o.toFixed(3);
        // Story cards: rise 12px into place and drift +-4px with progress (parallax; it must
        // stay inside the dock's 8px bottom margin, or the card runs off the screen). Station
        // elements are tall sections holding a sticky card, so only the card inside rises.
        const rise = (1 - fadeIn) * 12 - (1 - fadeOut) * 12;
        if (c.axis === "p") {
          const local = Math.min(1, Math.max(0, (p - c.a) / (c.b - c.a)));
          const y = rise + (0.5 - local) * 8;
          c.el.style.transform = `translateY(${y.toFixed(1)}px)`;
          ty.set(c.el, Number(y.toFixed(1)));
          if (o > best) {
            best = o;
            edge = top + skew + y;
          }
        } else if (paper) {
          paper.style.transform = `translateY(${rise.toFixed(1)}px)`;
          ty.set(paper, Number(rise.toFixed(1)));
        }
        // Opacity only (never visibility:hidden or display:none): screen readers still read
        // every card in order and headings stay focusable; a transparent card just can't be
        // clicked by accident.
        if (paper) paper.style.pointerEvents = o < 0.5 ? "none" : "";
        if (o > 0.6 && "pending" in c.el.dataset) delete c.el.dataset.pending;
      }
      // With every card faded (mid cross-fade) the control stays where it was.
      if (edge !== null && `${Math.round(edge)}px` !== barTop) {
        barTop = `${Math.round(edge)}px`;
        bar?.style.setProperty("--bar-top", barTop);
      }
    };
    // Cards also change size without any scrolling (fonts, chat bubbles, an opened answer).
    let raf = 0;
    const later = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(apply);
    };
    const sizes = new ResizeObserver(later);
    for (const c of cards) {
      const paper = paperOf(c);
      if (paper) sizes.observe(paper);
    }
    window.addEventListener("resize", later);
    for (const c of cards) {
      // A card's highlighter swipe waits until the card is actually shown (globals.css).
      c.el.dataset.pending = "";
      const on = (e: FocusEvent) => {
        // Pointer-driven focus (a click, or the rail moving focus to a heading) must not pin
        // the card: only keyboard focus does.
        if (!(e.target as Element).matches(":focus-visible")) return;
        const v = axisValue(c);
        focused.set(c.el, v >= c.a && v <= c.b ? [c.a, c.b] : [v - 0.005, v + 0.005]);
        apply();
      };
      const off = () => {
        focused.delete(c.el);
        apply();
      };
      c.el.addEventListener("focusin", on);
      c.el.addEventListener("focusout", off);
      cleanups.push(() => {
        c.el.removeEventListener("focusin", on);
        c.el.removeEventListener("focusout", off);
      });
    }
    const unsubP = subscribeProgress(apply);
    const unsubQ = subscribePage(apply);
    return () => {
      unsubP();
      unsubQ();
      cleanups.forEach((fn) => fn());
      sizes.disconnect();
      window.removeEventListener("resize", later);
      cancelAnimationFrame(raf);
      bar?.style.removeProperty("--bar-top");
      for (const c of cards) {
        c.el.style.opacity = "";
        c.el.style.transform = "";
        const paper = paperOf(c);
        paper?.style.removeProperty("transform");
        paper?.style.removeProperty("pointer-events");
        delete c.el.dataset.pending;
      }
    };
  }, []);
}

function DebugHud() {
  const p = useProgress();
  const s = sampleStory(p);
  const [fps, setFps] = useState(0);
  useEffect(() => {
    let frames = 0;
    let raf = 0;
    const tick = () => {
      frames++;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    const id = window.setInterval(() => {
      setFps(frames * 2);
      frames = 0;
    }, 500);
    return () => {
      cancelAnimationFrame(raf);
      window.clearInterval(id);
    };
  }, []);
  return (
    <div
      data-testid="story-hud"
      className="fixed bottom-3 left-3 z-50 w-[17rem] rounded-lg bg-surface/90 p-3 font-mono text-[0.75rem] leading-snug text-fg shadow-md"
    >
      <p>
        p {p.toFixed(3)} · ch{s.n} {CHAPTERS[s.n - 1].name}
      </p>
      <p>
        {clockLabel(s.clock)} · clarity {s.clarity.toFixed(2)} · wipe {s.wipe.toFixed(2)}
      </p>
      <p>
        lamp {s.lamp.toFixed(2)} · thoughts {s.thoughts.toFixed(2)} · {fps} fps
      </p>
      <label className="mt-2 block">
        <span className="sr-only">Scrub the story</span>
        <input
          type="range"
          min={0}
          max={1000}
          value={Math.round(p * 1000)}
          onChange={(e) => seek(Number(e.target.value) / 1000, { immediate: true })}
          className="w-full"
        />
      </label>
    </div>
  );
}
