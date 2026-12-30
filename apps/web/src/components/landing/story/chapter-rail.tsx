"use client";

import { ChevronLeft, ChevronRight, Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { cn } from "@/lib/cn";

import { CHAPTERS } from "./chapters";
import { setPaused, useChapterN, useInEpilogue, useMotion } from "./story-store";
import { seekChapter } from "./use-story-progress";

/**
 * Chapter navigation (spec §7), shown only while the story is on screen: one horizontal
 * control sitting on the visible card's top edge (--bar-top, published by the card fader):
 * previous, the chapters, next, pause.
 *  - The chapters are nine dots, the active one marked with aria-current="step". Roving
 *    focus: Tab lands on the active chapter, arrows move, Home/End jump to the ends;
 *    Enter/click scrolls there and focuses its heading.
 *  - Narrow screens show "5 / 9" instead of the dots.
 * Reduced motion: the cards scroll by, so it is a solid strip on the bottom edge (a floating
 * pill would lie on their text).
 */
export function ChapterRail() {
  const active = useChapterN();
  const { paused, live } = useMotion();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const [inStory, setInStory] = useState(true);
  // The epilogue (stations after the story) is not a chapter: the rail steps aside, and
  // `hidden` takes it out of the accessibility tree, so no chapter is left marked current.
  const epilogue = useInEpilogue();
  useEffect(() => {
    const story = document.getElementById("story");
    if (!story) return;
    const io = new IntersectionObserver(([e]) => setInStory(e.isIntersecting), { rootMargin: "-40% 0px -40% 0px" });
    io.observe(story);
    return () => io.disconnect();
  }, []);

  const onKey = (e: React.KeyboardEvent, i: number) => {
    const last = CHAPTERS.length - 1;
    const next =
      e.key === "ArrowDown" || e.key === "ArrowRight"
        ? Math.min(last, i + 1)
        : e.key === "ArrowUp" || e.key === "ArrowLeft"
          ? Math.max(0, i - 1)
          : e.key === "Home"
            ? 0
            : e.key === "End"
              ? last
              : null;
    if (next === null) return;
    e.preventDefault();
    refs.current[next]?.focus();
  };

  const prev = CHAPTERS[active - 2];
  const next = CHAPTERS[active];
  const stepBtn =
    "side:size-9 grid size-11 shrink-0 place-items-center rounded-full text-paper-ink transition-colors duration-150 hover:bg-paper-ink/10 disabled:opacity-35";

  return (
    <nav aria-label="Story chapters" hidden={!inStory || epilogue} className="relative z-30">
      <div
        data-chapter-bar=""
        className={cn(
          "fixed left-1/2 top-(--bar-top,calc(100dvh-var(--cap))) z-30 flex -translate-x-1/2 -translate-y-[65%] items-center rounded-full bg-paper/90 px-0.5 text-paper-ink shadow-md ring-1 ring-paper-ink/15 backdrop-blur-md",
          // Short landscape: centred on the card column, not the screen.
          "side:left-[calc(var(--edge)+(var(--col)-var(--edge)-1.25rem)/2)] side:-translate-y-1/2",
          "motion-reduce:inset-x-0 motion-reduce:bottom-0 motion-reduce:top-auto motion-reduce:translate-0 motion-reduce:justify-center",
          "motion-reduce:rounded-none motion-reduce:bg-paper motion-reduce:pb-[env(safe-area-inset-bottom)]",
          // Beside the pictures, not over them.
          "side:motion-reduce:right-auto side:motion-reduce:left-0 side:motion-reduce:w-(--col) side:motion-reduce:translate-0",
        )}
      >
        <button
          type="button"
          className={stepBtn}
          disabled={!prev}
          aria-label={prev ? `Previous chapter: ${prev.n}. ${prev.name}` : "Previous chapter"}
          onClick={() => prev && seekChapter(prev.n)}
        >
          <ChevronLeft className="size-5" aria-hidden="true" />
        </button>
        <span className="min-w-12 text-center text-[0.875rem] font-medium tabular-nums sm:hidden side:block">
          <span className="sr-only">Chapter </span>
          {active} / {CHAPTERS.length}
        </span>
        <ol className="flex max-sm:hidden side:hidden">
          {CHAPTERS.map((c, i) => {
            const on = c.n === active;
            return (
              <li key={c.id}>
                <button
                  ref={(el) => {
                    refs.current[i] = el;
                  }}
                  type="button"
                  tabIndex={on ? 0 : -1}
                  aria-current={on ? "step" : undefined}
                  aria-label={`${c.n}. ${c.name}, ${c.when.label}`}
                  onClick={() => seekChapter(c.n)}
                  onKeyDown={(e) => onKey(e, i)}
                  className="group relative grid h-11 w-6 place-items-center rounded-full"
                >
                  <span
                    aria-hidden="true"
                    className={cn(
                      "block rounded-full transition-[width,background-color] duration-200 ease-out",
                      on ? "h-2 w-4 bg-highlight ring-2 ring-primary" : "size-2 bg-paper-ink/60 group-hover:bg-paper-ink",
                    )}
                  />
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute bottom-[calc(100%+0.25rem)] left-1/2 hidden -translate-x-1/2 whitespace-nowrap rounded-md bg-paper-ink px-2.5 py-1 text-[0.8125rem] font-medium text-paper shadow-md group-hover:block group-focus-visible:block"
                  >
                    <span className="tabular-nums">{c.when.time}</span> &middot; {c.name}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
        <button
          type="button"
          className={stepBtn}
          disabled={!next}
          aria-label={next ? `Next chapter: ${next.n}. ${next.name}` : "Next chapter"}
          onClick={() => next && seekChapter(next.n)}
        >
          <ChevronRight className="size-5" aria-hidden="true" />
        </button>
        {live && <PauseButton paused={paused} className={stepBtn} />}
      </div>
    </nav>
  );
}

/** Pauses the world's idle motion (WCAG 2.2.2); scrolling still moves the story. */
function PauseButton({ paused, className }: { paused: boolean; className?: string }) {
  const Icon = paused ? Play : Pause;
  return (
    <button
      type="button"
      aria-pressed={paused}
      aria-label="Pause animation"
      title={paused ? "Play animation" : "Pause animation"}
      onClick={() => setPaused(!paused)}
      className={cn("grid place-items-center rounded-full text-paper-muted transition-colors duration-150 hover:text-paper-ink", className)}
    >
      <Icon className="size-4" aria-hidden="true" />
    </button>
  );
}
