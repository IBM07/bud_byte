import { cn } from "@/lib/cn";
import { TIERS } from "@/lib/tiers";

import { MarkOnView } from "./mark-on-view";
import { Station, stationScroll } from "./station";
import { card, tilt } from "./story/story";

/** The tier the story demonstrated (chapter 7, the viewing form): the ladder marks it. */
const STORY_TIER = 2;

/**
 * Station "trust": the pine card (signature drench) holding the four-tier risk ladder,
 * read top to bottom (riskier going down), in the app's own wording.
 */
export function Trust() {
  const tiers = ([0, 1, 2, 3] as const).map((t) => ({ t, ...TIERS[t] }));
  return (
    <Station id="trust" domId="after-story" aria-labelledby="trust-title" tabIndex={-1} className="outline-none">
      <div
        data-paper=""
        data-tall=""
        className={cn(card, stationScroll, "border-drench-line bg-drench bg-none text-on-drench [--paper-muted:var(--on-drench-muted)]")}
        style={tilt(1)}
      >
        <div className="md:grid md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] md:items-end md:gap-x-10 side:block">
          <h2 id="trust-title" className="station-rise text-[clamp(1.375rem,2.8svh+0.5rem,2.25rem)] font-bold leading-[1.05]">
            It asks before it acts.
          </h2>
          <p className="mt-2 text-[0.875rem] leading-snug text-on-drench-muted sm:hidden side:block">
            Risky actions wait for your OK on your phone, and everything lands in your activity log.
          </p>
          <p className="mt-2 text-[0.875rem] leading-snug text-on-drench-muted max-sm:hidden md:mt-0 side:hidden">
            BudByte can act on your PC while you&rsquo;re out. Every action has a risk level, the risky ones wait for
            your OK on your phone, and everything lands in your activity log.
          </p>
        </div>
        <ol className="mt-3 grid grid-cols-2 gap-x-4 lg:grid-cols-4 side:mt-2 side:grid-cols-[4fr_3fr]">
          {tiers.map(({ t, label, meaning }) => (
            <li key={t} className="flex flex-col border-t border-drench-line py-1.5 side:flex-row side:items-baseline side:gap-x-1.5 side:py-1">
              <span className="whitespace-nowrap text-[0.8125rem] font-semibold tabular-nums text-on-drench side:leading-tight">Tier {t}</span>
              <span className="font-display text-[1.0625rem] font-bold leading-tight side:text-[0.9375rem] [font-variation-settings:'opsz'_96,'wdth'_85]">
                {t === STORY_TIER ? (
                  <MarkOnView delay={0.15} className="text-fg [mix-blend-mode:normal]">
                    {label}
                  </MarkOnView>
                ) : (
                  label
                )}
              </span>
              <span className="text-[0.8125rem] leading-snug text-on-drench-muted max-sm:hidden side:hidden">
                {meaning}
                {t === STORY_TIER && <span className="mt-0.5 block text-balance text-on-drench">Like the viewing form in Alex’s story.</span>}
              </span>
            </li>
          ))}
        </ol>
      </div>
    </Station>
  );
}
