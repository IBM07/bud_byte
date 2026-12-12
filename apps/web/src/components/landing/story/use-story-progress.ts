"use client";

import { useEffect } from "react";

import { scrollToY } from "../smooth-scroll";
import {
  CHAPTERS,
  chapterInView,
  ENTRY_LINE,
  EPILOGUE,
  LABELS,
  labelAt,
  pageProgress,
  type MeasuredStation,
  type StationId,
} from "./chapters";
import { samplePage, type StoryState } from "./engine/sample-story";
import { getPage, getProgress, setFallback, setPage, setProgress } from "./story-store";
import { whenSettled } from "./when-settled";

/*
 * The master timeline (spec §5): ONE ScrollTrigger over #story, scrubbed, writing p into
 * the store. GSAP owns only p and the chapter labels; nothing else is tweened here.
 * GSAP is imported dynamically so it never sits on the landing's first-load path.
 */

type Bounds = { start: number; end: number };
let bounds: Bounds | null = null;

const reduced = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/*
 * Reduced motion stacks the sections at their natural heights, so scroll progress no longer
 * matches the timeline's shares: p is the rest point of the chapter on screen instead.
 */
function storyProgress(scrolled: number) {
  if (!reduced()) return scrolled;
  const tops = CHAPTERS.map((c) => document.getElementById(`ch${c.n}`)?.getBoundingClientRect().top ?? Infinity);
  return CHAPTERS[chapterInView(tops, window.innerHeight / 2)].rest;
}

/** Window scroll position for story progress p (needs the trigger's measured bounds). */
function yFor(p: number) {
  if (!bounds) return null;
  return bounds.start + p * (bounds.end - bounds.start);
}

/*
 * Page progress q over the stations (chapters.ts EPILOGUE): measured `[data-station]`
 * elements, re-measured on every ScrollTrigger refresh (resize, fonts, layout shifts).
 */
let stations: MeasuredStation[] = [];

function measureStations() {
  const y = window.scrollY;
  stations = [...document.querySelectorAll<HTMLElement>("[data-station]")]
    .map((el) => ({
      index: EPILOGUE.findIndex((s) => s.id === el.dataset.station),
      top: el.getBoundingClientRect().top + y,
      height: el.offsetHeight,
    }))
    .filter((m) => m.index >= 0)
    .sort((a, b) => a.top - b.top);
}

/** q for a scroll position; the last station ends exactly at the page's max scroll. */
function pageQ(y: number, maxScroll: number) {
  return pageProgress(y, stations, {
    entry: ENTRY_LINE * window.innerHeight,
    maxScroll,
  });
}

/** Scrolls to the middle of a station (its beat is on screen there). */
export function seekStation(id: StationId, opts: { immediate?: boolean } = {}) {
  const index = EPILOGUE.findIndex((s) => s.id === id);
  const m = stations.find((x) => x.index === index);
  // Mid-hold: the shot has arrived (f ~0.55) and the card is pinned.
  if (m)
    scrollToY(m.top - ENTRY_LINE * window.innerHeight + m.height * 0.55, opts);
}

/** Jumps to a label ("ch6", "ch7.approve") or a raw progress value. */
export function seek(
  target: string | number,
  opts: { immediate?: boolean } = {},
) {
  const p = typeof target === "number" ? target : labelAt(target);
  const y = yFor(p);
  if (y !== null) scrollToY(y, opts);
}

/**
 * Moves to chapter n. With motion: its rest point on the timeline. Reduced motion (stacked
 * layout, no scrub): the section itself. Focus goes to the chapter heading either way.
 */
export function seekChapter(n: number) {
  const ch = CHAPTERS[n - 1];
  const heading = document.getElementById(`ch${n}-title`);
  heading?.focus({ preventScroll: true });
  const section = document.getElementById(`ch${n}`);
  if (reduced() || !bounds) {
    if (section)
      scrollToY(section.getBoundingClientRect().top + window.scrollY - 64);
    return;
  }
  seek(ch.rest);
}

declare global {
  interface Window {
    __story?: {
      seek: typeof seek;
      seekChapter: typeof seekChapter;
      seekStation: typeof seekStation;
      sample: typeof samplePage;
      q: () => number;
      state: () => StoryState;
      labels: typeof LABELS;
    };
  }
}

export function useStoryProgress() {
  useEffect(() => {
    let cancelled = false;
    let kill = () => {};
    // ScrollTrigger measures the whole page (a forced layout) the moment it starts, so it
    // waits for the page to settle; the first scroll starts it at once.
    const cancelStart = whenSettled(
      () =>
        void Promise.all([import("gsap"), import("gsap/ScrollTrigger")])
          .then(
          ([{ gsap }, { ScrollTrigger }]) => {
            if (cancelled) return;
            gsap.registerPlugin(ScrollTrigger);
            measureStations();
            // One more trigger over the whole page writes q; it rides the same scroll updates.
            const qt = ScrollTrigger.create({
              start: 0,
              end: () => ScrollTrigger.maxScroll(window),
              onUpdate: (self) => setPage(pageQ(self.scroll(), self.end)),
              onRefresh: (self) => {
                measureStations();
                setPage(pageQ(self.scroll(), self.end));
              },
            });
            setPage(pageQ(window.scrollY, ScrollTrigger.maxScroll(window)));
            const st = ScrollTrigger.create({
              trigger: "#story",
              start: "top top",
              end: "bottom bottom",
              onUpdate: (self) => setProgress(storyProgress(self.progress)),
              onRefresh: (self) => {
                bounds = { start: self.start, end: self.end };
                setProgress(storyProgress(self.progress));
              },
            });
            bounds = { start: st.start, end: st.end };
            setProgress(storyProgress(st.progress));
            // Fonts change heights after hydration; re-measure once they are in.
            document.fonts.ready.then(
              () => !cancelled && ScrollTrigger.refresh(),
            );
            kill = () => {
              st.kill();
              qt.kill();
              bounds = null;
              stations = [];
              setPage(0);
            };
          },
          )
          // The timeline never started (chunk blocked or failed): without it every card past
          // p=0 would stay faded out. globals.css .story-fallback shows the story stacked.
          .catch(() => {
            document.documentElement.classList.add("story-fallback");
            setFallback(true);
          }),
    );

    const debug =
      new URLSearchParams(location.search).has("debug") ||
      process.env.NEXT_PUBLIC_STORY_DEBUG === "1";
    if (debug) {
      window.__story = {
        seek,
        seekChapter,
        seekStation,
        sample: samplePage,
        q: getPage,
        state: () => samplePage(getProgress(), getPage()),
        labels: LABELS,
      };
    }
    return () => {
      cancelled = true;
      cancelStart();
      kill();
      document.documentElement.classList.remove("story-fallback");
      setFallback(false);
      if (debug) delete window.__story;
    };
  }, []);
}
