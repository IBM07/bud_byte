import type { NudgePrefs } from "@/lib/data/types";

/** Shared by Settings and onboarding so the two never drift apart. */
export const TONES: { value: NudgePrefs["tone"]; label: string; sample: string }[] = [
  { value: "gentle", label: "Gentle", sample: "Whenever you're ready: call Sam about the weekend." },
  { value: "direct", label: "Direct", sample: "Call Sam about the weekend. Due at 6 pm." },
  { value: "playful", label: "Playful", sample: "Sam's weekend plans won't make themselves. Quick call?" },
];

/** The desktop app joins in Phase 6; the API does not accept it before then. */
export const CHANNELS: { value: NudgePrefs["channel"]; label: string }[] = [
  { value: "telegram", label: "Telegram" },
  { value: "web", label: "Web chat" },
];

/** A selectable card or pill built on a native radio input. Checked and focus states come from :has(). */
export const radioCard =
  "flex cursor-pointer gap-3 rounded-md border border-border bg-surface p-3.5 transition-colors duration-(--duration-fast) hover:bg-surface-2 has-[:checked]:border-primary has-[:checked]:bg-primary-soft has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-primary";
