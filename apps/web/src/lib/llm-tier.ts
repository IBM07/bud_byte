import type { LlmTier } from "@/lib/data/types";

/** Plain-language names for the gateway degradation ladder (spec: Quota and BYOK). */
export const LLM_TIERS: Record<LlmTier, { label: string; tone: "success" | "info" | "warning"; meaning: string }> = {
  full: { label: "Full speed", tone: "success", meaning: "The best free models answer you." },
  small: {
    label: "Running lean",
    tone: "info",
    meaning: "Smaller models keep things going when the free limits get tight. Replies may be simpler.",
  },
  no_llm: {
    label: "Budget mode",
    tone: "warning",
    meaning: "No AI for now: BudByte still logs your messages and replies with basics until the allowance resets.",
  },
  queued: { label: "Queued", tone: "warning", meaning: "Messages wait in line and get answered when capacity is back." },
};
