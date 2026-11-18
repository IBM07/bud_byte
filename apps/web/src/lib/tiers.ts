/**
 * Plain-language names for desktop action risk tiers (plan §6). Shared by the
 * approvals inbox, the activity log and (later) Telegram approval messages.
 */
import type { Tier } from "@/lib/data/types";

export const TIERS: Record<
  Tier,
  { label: string; tone: "neutral" | "info" | "warning" | "danger"; meaning: string }
> = {
  0: { label: "Automatic", tone: "neutral", meaning: "Only looks. Runs without asking and is logged." },
  1: { label: "Low risk", tone: "info", meaning: "Opens or focuses something. Nothing is changed or deleted." },
  2: { label: "Review carefully", tone: "warning", meaning: "Changes your computer, like installing software or typing for you." },
  3: { label: "Blocked", tone: "danger", meaning: "Deleting, sending or paying. Turned off in this version." },
};
