import { Check } from "lucide-react";

import { Card } from "@/components/ui/primitives";
import { cn } from "@/lib/cn";
import type { Quota } from "@/lib/data/types";

import { SettingsSection } from "./section";

/** The degradation ladder (plan §5), in the order BudByte steps down. */
const LADDER: { mode: Quota["mode"]; label: string; meaning: string }[] = [
  { mode: "full", label: "Full speed", meaning: "The best free models answer you." },
  { mode: "small-models", label: "Lighter models", meaning: "Smaller models keep things going when the free limits get tight." },
  { mode: "no-llm", label: "Basic mode", meaning: "No AI: reminders, search and to-dos still work." },
  { mode: "queued", label: "Queued", meaning: "Messages wait in line and get answered when capacity is back." },
];

export function UsageSection({ quota }: { quota: Quota }) {
  const share = Math.min(1, quota.usedToday / quota.dailyLimit);
  const current = LADDER.findIndex((s) => s.mode === quota.mode);

  return (
    <SettingsSection
      id="usage"
      title="Usage today"
      description="BudByte runs on free AI providers shared by everyone, so each person gets a daily allowance. It resets at midnight UTC."
    >
      <Card>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="text-[1.1875rem] font-semibold">
            {quota.usedToday} of {quota.dailyLimit} messages used
          </p>
          <p className="text-[0.9375rem] text-fg-muted">{quota.dailyLimit - quota.usedToday} left today</p>
        </div>
        <div
          role="meter"
          aria-label="Messages used today"
          aria-valuemin={0}
          aria-valuemax={quota.dailyLimit}
          aria-valuenow={quota.usedToday}
          aria-valuetext={`${quota.usedToday} of ${quota.dailyLimit}`}
          className="mt-3 h-2.5 overflow-hidden rounded-full bg-surface-2"
        >
          <div
            className={cn("h-full origin-left rounded-full", share > 0.85 ? "bg-warning" : "bg-primary")}
            style={{ transform: `scaleX(${share})` }}
          />
        </div>

        <h3 className="mt-6 font-sans text-[1rem] font-semibold tracking-normal [font-variation-settings:normal]">
          When the free limits run low
        </h3>
        <ol className="mt-2 flex flex-col gap-2">
          {LADDER.map((step, i) => {
            const active = i === current;
            return (
              <li
                key={step.mode}
                aria-current={active ? "step" : undefined}
                className={cn(
                  "flex items-start gap-3 rounded-md px-3 py-2",
                  active ? "bg-primary-soft" : "text-fg-muted",
                )}
              >
                <span
                  className={cn(
                    "mt-0.5 grid size-6 shrink-0 place-items-center rounded-full border text-[0.8125rem] font-semibold",
                    active ? "border-primary bg-primary text-on-primary" : "border-border",
                  )}
                  aria-hidden="true"
                >
                  {active ? <Check className="size-3.5" strokeWidth={3} /> : i + 1}
                </span>
                <span>
                  <span className={cn("font-medium", active && "text-fg")}>{step.label}</span>
                  {active && <span className="text-fg"> (now)</span>}
                  <span className="block text-[0.9375rem]">{step.meaning}</span>
                </span>
              </li>
            );
          })}
        </ol>
        <p className="mt-4 text-[0.9375rem] text-fg-muted">
          Adding your own provider key (below) lifts your limit and puts your key first.
        </p>
      </Card>
    </SettingsSection>
  );
}
