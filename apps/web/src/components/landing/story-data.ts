/**
 * The scripted Telegram chats shown in "The Day Alex Forgot" (chapters 5 and 7). Demo
 * content, labelled as a demo on the page. Tier wording mirrors src/lib/tiers.ts.
 */
import { TIERS } from "@/lib/tiers";

export type ChatLine =
  | { kind: "you"; text: string }
  | { kind: "bud"; text: string; mark?: string }
  | { kind: "memory"; text: string; meta: string }
  | { kind: "nudge"; text: string; mark?: string; actions: [string, string] }
  | { kind: "approval"; text: string; tier: string; meaning: string; actions: [string, string] }
  | { kind: "done"; text: string; meta: string };

export type Chat = { time: string; lines: ChatLine[] };

/** Chapter 5, Monday 18:10: Alex says it once. */
export const SAY_IT_ONCE: Chat = {
  time: "18:10",
  lines: [
    { kind: "you", text: "need to call sam about the flat tomorrow" },
    { kind: "bud", text: "Got it: call Sam about the flat, tomorrow. After lunch work for you?", mark: "call Sam about the flat" },
    { kind: "you", text: "ya" },
    { kind: "memory", text: "Call Sam about the flat", meta: "Remembered · Tuesday, after lunch" },
  ],
};

/** Chapter 7, Tuesday 14:05: the nudge. */
export const NUDGE: Chat = {
  time: "14:05",
  lines: [
    {
      kind: "nudge",
      text: "You said you'd call Sam about the flat today. Want me to set a 10-minute timer?",
      mark: "call Sam about the flat",
      actions: ["Start timer", "Later today"],
    },
  ],
};

/** Chapter 7, Tuesday 14:21: away from the desk, BudByte asks first. */
export const AWAY: Chat = {
  time: "14:21",
  lines: [
    { kind: "you", text: "sam says book a viewing on the agency site" },
    {
      kind: "approval",
      text: "Fill in the viewing form on your PC with your name and Thursday 6pm?",
      tier: TIERS[2].label,
      meaning: "Types for you on your computer.",
      actions: ["Approve", "Not now"],
    },
  ],
};
