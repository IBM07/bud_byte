import { Gauge } from "lucide-react";

import { Chip } from "@/components/ui/primitives";
import type { LlmTier } from "@/lib/data/types";
import { LLM_TIERS } from "@/lib/llm-tier";

/** Where BudByte is on the degradation ladder, as words + icon (never colour alone). */
export function LlmTierBadge({ tier, className }: { tier: LlmTier; className?: string }) {
  const t = LLM_TIERS[tier];
  return (
    <Chip tone={t.tone} className={className} title={t.meaning}>
      <Gauge aria-hidden="true" />
      {t.label}
    </Chip>
  );
}
