import { cn } from "@/lib/cn";

import { MarkOnView } from "./mark-on-view";
import { Station } from "./station";
import { card, columns, tilt } from "./story/story";

const STEPS = [
  { title: "Tell it once.", body: "Type it to BudByte on the web or in Telegram, the way you'd text a friend. No forms, no lists." },
  { title: "It remembers and follows up.", body: "BudByte keeps the promise and sends one kind nudge when it's time, with the smallest next step." },
  {
    title: "It helps get it done.",
    body: "It offers to do the chore for you, and asks before anything touches your computer.",
  },
];

/** The story's mechanism, said plainly: three stations, one card per step. */
export function HowItWorks() {
  return (
    <section aria-labelledby="how">
      <ol>
        {STEPS.map((s, i) => (
          <Station key={s.title} as="li" id={`how-${i + 1}`}>
            <div data-paper="" className={cn(card, columns, i === 1 && "paper-fold")} style={tilt(i + 4)}>
              <div>
                {i === 0 && (
                  <h2 id="how" className="station-rise mb-1.5 text-[clamp(1.25rem,2.4svh+0.375rem,2.25rem)] font-bold leading-[1.05] md:mb-3">
                    How it <MarkOnView>works</MarkOnView>
                  </h2>
                )}
                <span className="text-[0.75rem] font-semibold uppercase tracking-[0.07em] tabular-nums text-paper-muted">Step {i + 1}</span>
                <h3 className="mt-1 font-display text-[clamp(1.125rem,2.2svh+0.25rem,1.75rem)] font-bold leading-snug">{s.title}</h3>
              </div>
              <p className="mt-2 text-[clamp(0.875rem,0.55svh+0.65rem,1.0625rem)] leading-[1.4] text-paper-muted md:mt-0 side:mt-2">{s.body}</p>
            </div>
          </Station>
        ))}
      </ol>
    </section>
  );
}
