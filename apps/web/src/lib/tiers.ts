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
  1: { label: "Low risk", tone: "info", meaning: "Locks, plays, mutes or opens something. Nothing is deleted." },
  2: { label: "Review carefully", tone: "warning", meaning: "Sends you something from your PC or puts it to sleep. Asked every time." },
  3: { label: "Blocked", tone: "danger", meaning: "Deleting, paying or sending to other people. Turned off in this version." },
};
