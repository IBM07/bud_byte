import { ShieldAlert, ShieldCheck, ShieldOff, type LucideIcon } from "lucide-react";

import { Chip } from "@/components/ui/primitives";
import type { Tier } from "@/lib/data/types";
import { TIERS } from "@/lib/tiers";

const ICON: Record<Tier, LucideIcon> = { 0: ShieldCheck, 1: ShieldCheck, 2: ShieldAlert, 3: ShieldOff };

/** Risk tier as words + icon (never colour alone). */
export function TierBadge({ tier, className }: { tier: Tier; className?: string }) {
  const Icon = ICON[tier];
  return (
    <Chip tone={TIERS[tier].tone} className={className} title={TIERS[tier].meaning}>
      <Icon aria-hidden="true" />
      {TIERS[tier].label}
    </Chip>
  );
}
