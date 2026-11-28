import { TIERS } from "@/lib/tiers";

import { MarkOnView } from "./mark-on-view";

/**
 * The page's one colour field: pine, wall to wall. The four risk tiers are set as a
 * ladder you read top to bottom (riskier going down), using the app's own wording.
 */
/** The tier the day story demonstrated (the 14:21 approval): the ladder marks it. */
const STORY_TIER = 2;

export function Trust() {
  const tiers = ([0, 1, 2, 3] as const).map((t) => ({ t, ...TIERS[t] }));
  return (
    <section aria-labelledby="trust" className="bg-drench text-on-drench">
      <div className="mx-auto grid max-w-6xl gap-12 px-5 py-24 sm:px-8 md:py-32 lg:px-12 xl:grid-cols-[minmax(0,26rem)_1fr] xl:gap-20">
        <div className="max-w-[40rem]">
          <h2 id="trust" className="text-[2.25rem] font-bold leading-[1.05] sm:text-[3rem]">
            It asks before it acts.
          </h2>
          <p className="mt-5 text-[1.1875rem] text-on-drench-muted">
            BudByte can act on your PC while you&rsquo;re out. Every action has a risk level, the risky ones wait for
            your OK on your phone, and everything lands in your activity log.
          </p>
        </div>
        <ol className="flex flex-col">
          {tiers.map(({ t, label, meaning }) => (
            <li
              key={t}
              className="grid grid-cols-[4.5rem_1fr] items-baseline gap-x-4 gap-y-1 border-t border-drench-line py-6 last:border-b sm:grid-cols-[5.5rem_minmax(0,14rem)_1fr]"
            >
              <span className="text-[0.9375rem] tabular-nums text-on-drench-muted">Tier {t}</span>
              <span className="font-display text-[1.75rem] font-bold leading-tight [font-variation-settings:'opsz'_96,'wdth'_85]">
                {t === STORY_TIER ? (
                  <MarkOnView delay={0.15} className="text-fg">
                    {label}
                  </MarkOnView>
                ) : (
                  label
                )}
              </span>
              <span className="col-start-2 text-[1.0625rem] text-on-drench-muted sm:col-start-3">
                {meaning}
                {t === STORY_TIER && <span className="mt-1 block text-balance text-on-drench">Like the viewing form at 14:21.</span>}
              </span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
