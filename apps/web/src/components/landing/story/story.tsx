import { Clock, Star } from "lucide-react";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { Highlight } from "@/components/ui/highlight";
import { cn } from "@/lib/cn";

import { GITHUB_URL } from "../links";
import { MarkedText } from "../mark-on-view";
import { AWAY, NUDGE, SAY_IT_ONCE, type Chat } from "../story-data";
import { ChapterRail } from "./chapter-rail";
import { CHAPTERS, STORY_LENGTH_SVH, panelRanges, type Chapter } from "./chapters";
import { StoryChat } from "./story-chat";
import { RestStill } from "./rest-still";
import { StoryRuntime } from "./story-runtime";
import { StoryStage } from "./story-stage";

/*
 * "The Day Alex Forgot" (spec: .scratch/landing-3d-story/spec.md). All copy is server
 * HTML in normal reading order: crawlable, screen-reader linear, complete with no JS or
 * WebGL. Each chapter is split into panels; a panel owns a share of the scroll and one
 * sticky paper card, and exactly one card shows at a time (story-runtime fades them).
 *
 * The rule: the scenery is open, the words are a caption bar docked at the bottom.
 *  - Every card sits in a "dock": a sticky box the height of the caption band (--cap) at
 *    the bottom of the screen, the card aligned to its bottom. Taller cards (chats, trust,
 *    FAQ, closer) overflow upward. The picture is framed in what is left above --cap.
 *  - Very short landscape screens (`side:`, 480px high or less): the words sit in a left
 *    column of width --col and the picture starts where the column ends.
 * Reduced motion: no pinning, the chapters simply stack.
 */

const CHATS: Record<"say-it-once" | "nudge" | "away", Chat> = { "say-it-once": SAY_IT_ONCE, nudge: NUDGE, away: AWAY };

/** Layout variables, set once on the story root and read by the stage, cards and chapter control. */
export const GEOMETRY = cn(
  // --cap: the caption band. --hold: where a dock pins (its bottom is the screen's bottom).
  "[--cap:30svh] max-md:portrait:[--cap:34svh] [--hold:calc(100dvh-var(--cap))] [--col:100%] [--edge:0.75rem] sm:[--edge:1rem]",
  // Short landscape: card column left, 27rem at most (narrow, so the subject lands right of centre).
  "side:[--edge:1rem] side:[--col:calc(var(--edge)+min(27rem,42vw)+1.25rem)] side:[--hold:max(5.25rem,15svh)]",
);

/**
 * The sticky caption band a card sits in. Only the card takes the pointer: the dock (and the
 * tall boxes around it, which overlap each other) never block a click.
 */
export const dock = cn(
  "flex flex-col items-center justify-end motion-safe:sticky motion-safe:top-(--hold) motion-safe:h-(--cap)",
  "motion-safe:pb-[max(0.5rem,env(safe-area-inset-bottom))] md:motion-safe:pb-3 side:items-start side:motion-safe:h-auto",
);

/** Fluid type: sized by viewport HEIGHT too, because the caption band is a share of it. */
const T = {
  h1: "text-[clamp(1.375rem,2.6svh+0.25rem,2rem)] md:text-[clamp(1.75rem,3.2svh+0.75rem,3rem)] side:text-[1.625rem]",
  h2: "text-[clamp(1.25rem,2.2svh+0.375rem,1.625rem)] md:text-[clamp(1.5rem,2.6svh+0.5rem,2.25rem)] side:text-[1.5rem]",
  // 16-17px at 1440x900, 1.4 leading, darker muted ink (AA on every paper tone).
  body: "text-[clamp(0.875rem,0.55svh+0.65rem,1.0625rem)] leading-[1.4] text-paper-muted",
  // Spacing scale eyebrow -> heading -> body -> action (shrinks on short screens).
  gapH: "mt-[clamp(0.25rem,1svh,0.625rem)]",
  gap: "mt-[clamp(0.375rem,1.2svh,0.75rem)]",
  gapCta: "mt-[clamp(0.5rem,1.6svh,1rem)]",
};

/** Two columns from md up: what it is on the left, the words and actions on the right. */
export const columns = "md:grid md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] md:items-center md:gap-x-10 side:block";

/** Deterministic per-card tilt (degrees): small, never more than 0.8. Stations pass their own seed. */
const TILTS = [-0.5, 0.4, -0.3, 0.7, -0.6, 0.3, -0.7, 0.6, -0.2, 0.5, -0.4, 0.8];
export const tilt = (seed: number) => ({ "--tilt": `${TILTS[seed % TILTS.length]}deg` }) as React.CSSProperties;

export const card = cn(
  "paper pointer-events-auto w-full max-w-[56rem] shrink-0 rounded-[1.1rem] side:max-w-[27rem]",
  // The top padding clears the chapter control, which sits on the card's top edge.
  "px-[clamp(0.875rem,2.4svh,1.75rem)] pb-[clamp(0.625rem,1.8svh,1.25rem)] pt-[clamp(1.2rem,2.6svh,1.625rem)] side:px-3 side:pb-3 side:pt-6",
  // A wide card tilts less (the same angle over 56rem reads crooked).
  "motion-safe:md:[rotate:calc(var(--tilt,0deg)*0.4)]",
);

function When({ c }: { c: Chapter }) {
  return (
    <p className="flex items-center gap-1.5 text-[0.75rem] font-semibold uppercase tracking-[0.07em] tabular-nums text-paper-muted">
      <Clock className="size-3.5" aria-hidden="true" />
      <span>
        <span className="sr-only">Chapter {c.n}, </span>
        {c.when.label}
      </span>
    </p>
  );
}

function Ctas({ where }: { where: "ch1" | "ch9" }) {
  return (
    <div className={cn(T.gapCta, "flex flex-wrap items-center gap-x-2 gap-y-2")}>
      <Link href="/sign-in" data-cta={`${where}-primary`} className={cn(buttonVariants({ size: "lg" }), "min-h-11 px-6")}>
        Try the preview
      </Link>
      <a
        href={GITHUB_URL}
        data-cta={`${where}-github`}
        aria-label="Star on GitHub"
        className={cn(buttonVariants({ variant: "ghost", size: "lg" }), "min-h-11 px-3")}
      >
        <Star aria-hidden="true" />
        <span>
          <span className="hidden sm:inline">Star on </span>GitHub
        </span>
      </a>
    </div>
  );
}

type Range = Record<string, string>;

const titleBase = "font-bold leading-[1.02] tracking-[-0.02em] [font-variation-settings:'opsz'_96,'wdth'_88] outline-none";

function MainCard({ c, range, seed }: { c: Chapter; range: Range; seed: number }) {
  return (
    <div {...range} className={cn(card, columns)} style={tilt(seed)}>
      <div>
        <When c={c} />
        {c.n === 1 ? (
          <h1 id="ch1-title" tabIndex={-1} className={cn(titleBase, T.gapH, T.h1, "md:max-w-[11ch]")}>
            You said you&rsquo;d <Highlight delay={0.45}>call Sam</Highlight>.
          </h1>
        ) : (
          <h2 id={`ch${c.n}-title`} tabIndex={-1} className={cn(titleBase, T.gapH, T.h2)}>
            <MarkedText text={c.title} mark={c.mark} delay={0.15} />
          </h2>
        )}
      </div>
      <div>
        <p className={cn(T.gap, T.body, "md:mt-0 side:mt-2")}>{c.body}</p>
        {c.proof && (
          <ul className={cn(T.gap, "flex flex-wrap gap-1.5 max-md:portrait:hidden")} aria-label="What's true today">
            {c.proof.map((x) => (
              <li key={x} className="rounded-full bg-primary-soft px-2.5 py-0.5 text-[0.8125rem] font-medium text-fg">
                {x}
              </li>
            ))}
          </ul>
        )}
        {c.demoNote && <p className="mt-1 text-[0.8125rem] text-paper-muted">{c.demoNote}</p>}
        {c.cta && <Ctas where={c.n === 1 ? "ch1" : "ch9"} />}
        {c.n === 1 && (
          <p className="mt-2 text-[0.875rem] text-paper-muted max-md:portrait:hidden side:[@media(max-height:430px)]:hidden">
            Free. No card. Open source.
          </p>
        )}
      </div>
    </div>
  );
}

function FeatureCard({ c, index, range, seed }: { c: Chapter; index: number; range: Range; seed: number }) {
  const f = c.features![index];
  const total = c.features!.length;
  return (
    <div {...range} className={cn(card, columns, "paper-fold")} style={tilt(seed)}>
      <div>
        <div className="flex items-center gap-1.5" aria-hidden="true">
          {Array.from({ length: total }, (_, i) => (
            <span key={i} className={cn("h-1.5 rounded-full", i === index ? "w-6 bg-primary" : "w-1.5 bg-paper-ink/35")} />
          ))}
        </div>
        <h3 className={cn(titleBase, T.gapH, T.h2)}>
          <span className="sr-only">
            What BudByte does, {index + 1} of {total}:{" "}
          </span>
          <MarkedText text={f.title} mark={f.title} delay={0.1} />
        </h3>
      </div>
      <p className={cn(T.gap, T.body, "md:mt-0 side:mt-2")}>{f.body}</p>
    </div>
  );
}

function BeatCard({ c, range, seed }: { c: Chapter; range: Range; seed: number }) {
  const b = c.beat!;
  return (
    <div {...range} className={cn(card, columns, seed % 2 === 0 && "paper-fold")} style={tilt(seed)}>
      <h3 className={cn(titleBase, T.h2)}>
        <MarkedText text={b.title} mark={b.mark} delay={0.15} />
      </h3>
      <p className={cn(T.gap, T.body, "md:mt-0 side:mt-2")}>{b.body}</p>
    </div>
  );
}

/**
 * Section heights line up with the timeline: progress p spans the story's height minus
 * one screen (ScrollTrigger "top top" -> "bottom bottom"), so chapter i starts at
 * start_i x (length - 100svh) and the last chapter carries the extra screen.
 */
const SCROLL_SVH = STORY_LENGTH_SVH - 100;

function ChapterSection({ c }: { c: Chapter }) {
  const seed = (i: number) => c.n * 3 + i;
  const len = (c.end - c.start) * SCROLL_SVH + (c.n === CHAPTERS.length ? 100 : 0);
  return (
    <section id={`ch${c.n}`} aria-labelledby={`ch${c.n}-title`} data-chapter={c.id} className="pointer-events-none relative z-10">
      <RestStill name={`ch${c.n}`} of="chapter" />
      <p className="sr-only">{c.alt}</p>
      {panelRanges(c).map(({ panel, p0, p1 }, i) => {
        const range = { "data-card": "", "data-p0": p0.toFixed(4), "data-p1": p1.toFixed(4) };
        const words = (
          <div data-dock="" className={dock}>
            {panel.kind === "main" && <MainCard c={c} range={range} seed={seed(i)} />}
            {panel.kind === "feature" && <FeatureCard c={c} index={panel.index} range={range} seed={seed(i)} />}
            {panel.kind === "beat" && <BeatCard c={c} range={range} seed={seed(i)} />}
            {panel.kind === "chat" && (
              <div {...range} data-tall="" className={cn(card, "max-w-[24rem] px-2 pb-2 sm:px-3 side:max-w-[24rem]")} style={tilt(seed(i))}>
                <StoryChat chat={CHATS[panel.chat]} p0={p0} p1={p1} interactive={panel.chat === "away"} />
              </div>
            )}
          </div>
        );
        const pad = "px-(--edge) motion-reduce:py-4 motion-safe:pt-(--hold) side:w-(--col) side:pr-5";
        const style = { "--ph": `${len * panel.share}svh` } as React.CSSProperties;
        // A dock stays pinned only inside its parent box. Each panel's box runs one screen
        // past its share (pulled back with a negative margin, so the page length and timeline
        // are unchanged): the card holds for the whole panel and the fader hides it as the
        // next one arrives.
        if (p1 < 1)
          return (
            <div key={i} className={cn("relative motion-safe:-mb-[100svh] motion-safe:h-[calc(var(--ph)+100svh)]", pad)} style={style}>
              {words}
            </div>
          );
        // The story's last panel: a negative margin here would collapse out of #story and
        // change its height, so the pinning box is out of flow instead. It runs 30svh over,
        // so the card is still docked while the first station takes over.
        return (
          <div key={i} className="relative motion-safe:h-(--ph)" style={style}>
            <div data-track="" className={cn("motion-safe:absolute motion-safe:inset-x-0 motion-safe:top-0 motion-safe:h-[calc(var(--ph)+30svh)]", pad)}>
              {words}
            </div>
          </div>
        );
      })}
    </section>
  );
}

export function Story() {
  return (
    <div id="story" className="relative">
      <a
        href="#after-story"
        className="sr-only z-50 rounded-md bg-surface px-4 py-2 font-medium text-fg shadow-md focus:not-sr-only focus:fixed focus:left-4 focus:top-20"
      >
        Skip the story
      </a>
      <StoryRuntime />
      <div aria-hidden="true" className="pointer-events-none fixed inset-x-0 top-0 z-0 h-lvh motion-reduce:hidden">
        <StoryStage />
      </div>
      <ChapterRail />
      {CHAPTERS.map((c) => (
        <ChapterSection key={c.id} c={c} />
      ))}
    </div>
  );
}
