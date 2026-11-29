"use client";

import { AnimatePresence, motion, useInView } from "motion/react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { cn } from "@/lib/cn";
import { duration, ease, spring } from "@/lib/motion";

import { MarkedText } from "./mark-on-view";
import { Phone } from "./phone";
import { BEATS } from "./story-data";
import { SET_PIECE_QUERY, useMedia } from "./use-media";

const HEADING = "Here’s one forgetful day.";

/**
 * "One forgetful day". Desktop with motion: a GSAP-pinned section where scroll drives a
 * clock through five beats and the phone follows. Everywhere else: the same beats stacked,
 * each with its own phone, revealed as they scroll in. Same content, same order.
 */
const noop = () => () => {};

export function DayStory() {
  const pinned = useMedia(SET_PIECE_QUERY);
  const hydrated = useSyncExternalStore(noop, () => true, () => false);
  return (
    <section aria-labelledby="day-story" className="relative">
      {/* Before hydration the server's stacked layout is hidden where the pinned one will
          replace it (desktop, motion allowed), so it never flashes and then swaps. */}
      {pinned ? <PinnedStory /> : <StackedStory className={hydrated ? undefined : "lg:motion-safe:invisible"} />}
    </section>
  );
}

/** Rolls each character of the clock vertically when it changes. */
function Clock({ time }: { time: string }) {
  return (
    <span className="inline-flex overflow-hidden tabular-nums" aria-hidden="true">
      {time.split("").map((ch, i) => (
        <span key={i} className="relative inline-block">
          <AnimatePresence initial={false} mode="popLayout">
            <motion.span
              key={ch}
              className="inline-block"
              initial={{ y: "70%", opacity: 0 }}
              animate={{ y: 0, opacity: 1 }}
              exit={{ y: "-70%", opacity: 0, transition: { duration: duration.fast, ease: ease.in } }}
              transition={{ ...spring.snappy, delay: i * 0.03 }}
            >
              {ch}
            </motion.span>
          </AnimatePresence>
        </span>
      ))}
    </span>
  );
}

function PinnedStory() {
  const wrapRef = useRef<HTMLDivElement>(null);
  const pinRef = useRef<HTMLDivElement>(null);
  const [beat, setBeat] = useState(0);

  useEffect(() => {
    let revert = () => {};
    let cancelled = false;
    (async () => {
      const [{ gsap }, { ScrollTrigger }] = await Promise.all([import("gsap"), import("gsap/ScrollTrigger")]);
      if (cancelled || !pinRef.current) return;
      gsap.registerPlugin(ScrollTrigger);
      const n = BEATS.length;
      const ctx = gsap.context(() => {
        ScrollTrigger.create({
          trigger: pinRef.current,
          start: "top top",
          end: `+=${n * 85}%`,
          pin: true,
          scrub: true,
          // Settle on the middle of a beat, never between two.
          snap: {
            // Leave the ends free so scrolling into or out of the section is never pulled back.
            snapTo: (v: number) => (v < 0.5 / n || v > (n - 0.5) / n ? v : (Math.min(n - 1, Math.floor(v * n)) + 0.5) / n),
            duration: { min: 0.2, max: 0.5 },
            delay: 0.08,
            ease: "power2.out",
          },
          onUpdate: (self) => {
            pinRef.current?.style.setProperty("--story-p", self.progress.toFixed(4));
            setBeat(Math.min(n - 1, Math.floor(self.progress * n)));
          },
        });
      }, wrapRef);
      revert = () => ctx.revert();
    })();
    return () => {
      cancelled = true;
      revert();
    };
  }, []);

  const current = BEATS[beat];

  return (
    // The wrapper is React's; GSAP's pin-spacer only ever wraps the inner element.
    <div ref={wrapRef}>
      <div ref={pinRef} className="relative h-dvh overflow-hidden" style={{ "--story-p": 0 } as React.CSSProperties}>
        <div className="mx-auto grid h-full max-w-6xl grid-cols-[1fr_minmax(0,22rem)] items-center gap-16 px-12 py-16 xl:gap-24">
          <div className="flex h-full max-h-[44rem] flex-col justify-center">
            <h2 id="day-story" className="text-[1.75rem] font-bold text-fg-muted">
              {HEADING}
            </h2>
            <p className="mt-2 font-display text-[6rem] font-bold leading-none tracking-[-0.03em] [font-variation-settings:'opsz'_96,'wdth'_80]">
              <Clock time={current.time} />
              <span className="sr-only">{current.time}</span>
            </p>

            <div className="relative mt-8 flex gap-6">
              {/* Day rail: fills as the day passes. Transform only. */}
              <div className="relative w-0.5 shrink-0 rounded-full bg-border" aria-hidden="true">
                <div className="absolute inset-0 origin-top scale-y-(--story-p) rounded-full bg-primary" />
              </div>
              <ol className="flex flex-col gap-1.5">
                {BEATS.map((b, i) => (
                  <li
                    key={b.id}
                    aria-current={i === beat ? "step" : undefined}
                    className="flex items-baseline gap-4"
                  >
                    <span className="w-12 shrink-0 text-[0.9375rem] tabular-nums text-fg-muted">{b.time}</span>
                    {/* Past and future beats recede to the muted ink, which still passes 4.5:1 (axe). */}
                    <h3
                      className={cn(
                        "text-[1.4375rem] font-bold transition-colors duration-(--duration-base)",
                        i === beat ? "text-fg" : "text-fg-muted",
                      )}
                    >
                      {i === beat ? <MarkedText key={b.id} text={b.title} mark={b.mark} delay={0.1} active /> : b.title}
                    </h3>
                  </li>
                ))}
              </ol>
            </div>

            <div className="relative mt-8 min-h-[6.5rem] max-w-[34rem]" aria-live="polite">
              <AnimatePresence mode="wait" initial={false}>
                <motion.p
                  key={current.id}
                  initial={{ opacity: 0, y: 10, filter: "blur(4px)" }}
                  animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  exit={{ opacity: 0, y: -6, transition: { duration: duration.fast, ease: ease.in } }}
                  transition={{ duration: duration.slow, ease: ease.out }}
                  className="text-[1.1875rem] text-fg-muted"
                >
                  {current.body}
                </motion.p>
              </AnimatePresence>
            </div>
          </div>

          <Phone time={current.time} lines={current.chat} />
        </div>
      </div>
    </div>
  );
}

function StackedBeat({ beat, index }: { beat: (typeof BEATS)[number]; index: number }) {
  const ref = useRef<HTMLLIElement>(null);
  const inView = useInView(ref, { once: true, margin: "0px 0px -20% 0px" });
  return (
    <li ref={ref} className="grid gap-6 md:grid-cols-[1fr_20rem] md:items-center md:gap-12">
      <motion.div
        initial={false}
        animate={inView ? { opacity: 1, y: 0 } : { opacity: 0.001, y: 16 }}
        transition={{ duration: duration.slow, ease: ease.out }}
      >
        <p className="font-display text-[3rem] font-bold leading-none tabular-nums tracking-[-0.03em] text-fg-muted [font-variation-settings:'opsz'_96,'wdth'_80]">
          {beat.time}
        </p>
        <h3 className="mt-3 text-[1.75rem] font-bold">
          <MarkedText text={beat.title} mark={beat.mark} delay={0.2} />
        </h3>
        <p className="mt-2 max-w-[34rem] text-[1.0625rem] text-fg-muted">{beat.body}</p>
      </motion.div>
      <Phone compact time={beat.time} lines={inView ? beat.chat : []} className={cn(index % 2 === 1 && "md:order-first")} />
    </li>
  );
}

function StackedStory({ className }: { className?: string }) {
  return (
    <div className={cn("mx-auto max-w-5xl px-5 py-20 sm:px-8 md:py-28", className)}>
      <h2 id="day-story" className="text-[2.25rem] font-bold sm:text-[3rem]">
        {HEADING}
      </h2>
      <ol className="mt-12 flex flex-col gap-20 md:gap-24">
        {BEATS.map((b, i) => (
          <StackedBeat key={b.id} beat={b} index={i} />
        ))}
      </ol>
    </div>
  );
}
