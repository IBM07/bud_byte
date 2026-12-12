import { Check } from "lucide-react";

import { LlmTierBadge } from "@/components/ui/llm-tier-badge";
import { Card } from "@/components/ui/primitives";
import { cn } from "@/lib/cn";
import type { LlmTier, Usage } from "@/lib/data/types";
import { LLM_TIERS } from "@/lib/llm-tier";

import { SettingsSection } from "./section";

/** The degradation ladder, in the order BudByte steps down. Copy lives in lib/llm-tier.ts. */
const LADDER: LlmTier[] = ["full", "small", "no_llm", "queued"];

export function UsageSection({ usage }: { usage: Usage }) {
  const { credits_used: used, credits_limit: limit } = usage;
  const capped = !usage.byok && limit > 0;
  const share = capped ? Math.min(1, used / limit) : 0;
  const current = LADDER.indexOf(usage.tier);

  return (
    <SettingsSection
      id="usage"
      title="Usage today"
      description="BudByte runs on free AI providers shared by everyone, so each person gets a daily allowance of credits. It resets at midnight UTC."
    >
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-[1.1875rem] font-semibold">
            {capped ? `${used} of ${limit} credits used` : `${used} credits used today`}
          </p>
          <LlmTierBadge tier={usage.tier} />
        </div>
        {capped && (
          <>
            <div
              role="meter"
              aria-label="Credits used today"
              aria-valuemin={0}
              aria-valuemax={limit}
              aria-valuenow={Math.min(used, limit)}
              aria-valuetext={`${used} of ${limit}`}
              className="mt-3 h-2.5 overflow-hidden rounded-full bg-surface-2"
            >
              <div
                className={cn("h-full origin-left rounded-full", share > 0.85 ? "bg-warning" : "bg-primary")}
                style={{ transform: `scaleX(${share})` }}
              />
            </div>
            <p className="mt-2 text-[0.9375rem] text-fg-muted">{Math.max(0, limit - used)} left today</p>
          </>
        )}
        {usage.byok && (
          <p className="mt-3 rounded-md bg-primary-soft px-3 py-2 text-[0.9375rem]">
            You&apos;re using your own key, so the daily allowance doesn&apos;t apply to you.
          </p>
        )}

        <h3 className="mt-6 font-sans text-[1rem] font-semibold tracking-normal [font-variation-settings:normal]">
          When the free limits run low
        </h3>
        <ol className="mt-2 flex flex-col gap-2">
          {LADDER.map((tier, i) => {
            const step = LLM_TIERS[tier];
            const active = i === current;
            return (
              <li
                key={tier}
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
        {!usage.byok && (
          <p className="mt-4 text-[0.9375rem] text-fg-muted">
            Adding your own provider key (below) lifts your limit and puts your key first.
          </p>
        )}
      </Card>
    </SettingsSection>
  );
}
