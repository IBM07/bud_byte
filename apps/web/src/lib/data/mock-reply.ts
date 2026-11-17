/**
 * Preview-only stand-in for BudByte's reply stream. Phase 2 replaces this with the
 * real streamed response from the API (same shape: text chunks, then captured chips).
 * Kept beside the data layer so screens never know which one they're talking to.
 */
import type { ChatChip } from "./types";

export interface ReplyPlan {
  text: string;
  chips: ChatChip[];
}

const id = () => Math.random().toString(36).slice(2, 9);

function tomorrowAt(hour: number) {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  d.setHours(hour, 0, 0, 0);
  return d.toISOString();
}

export function planReply(input: string): ReplyPlan {
  const text = input.trim();
  const lower = text.toLowerCase();

  if (/\b(remind|don'?t let me forget|need to|have to|should)\b/.test(lower)) {
    const task = text
      .replace(/^(please\s+)?(remind me to|don'?t let me forget to|i need to|i have to|i should)\s+/i, "")
      .replace(/[.!?]+$/, "");
    const title = task.charAt(0).toUpperCase() + task.slice(1);
    return {
      text: `Got it. I'll nudge you tomorrow at 10 am, inside your focus window. Tap the to-do if I got the time wrong.`,
      chips: [{ type: "commitment", id: id(), label: title, dueAt: tomorrowAt(10) }],
    };
  }

  if (/\b(where was i|what was i doing)\b/.test(lower)) {
    return {
      text: "You were working on the landing page copy in Figma. You'd picked the shorter headline but hadn't sent it to Priya yet. Want me to reopen Figma?",
      chips: [],
    };
  }

  if (lower.endsWith("?")) {
    return {
      text: "In the full app I'd search everything you've told me and answer from your memories. This preview can't look things up yet.",
      chips: [],
    };
  }

  return {
    text: "Noted. I'll remember that and bring it up when it's useful.",
    chips: [{ type: "memory", id: id(), label: text.length > 60 ? `${text.slice(0, 57)}…` : text }],
  };
}
