/**
 * "One forgetful day": the five beats of the landing story. Scripted demo content,
 * labelled as a demo on the page. Tier wording mirrors src/lib/tiers.ts.
 */

export type ChatLine =
  | { kind: "you"; text: string }
  | { kind: "bud"; text: string; mark?: string }
  | { kind: "memory"; text: string; meta: string }
  | { kind: "nudge"; text: string; mark?: string; actions: [string, string] }
  | { kind: "approval"; text: string; tier: string; meaning: string; actions: [string, string] }
  | { kind: "done"; text: string; meta: string };

export type Beat = {
  id: string;
  time: string;
  title: string;
  /** Words in the title that get the highlighter mark. */
  mark: string;
  body: string;
  chat: ChatLine[];
};

const MENTION: ChatLine = { kind: "you", text: "need to call sam about the flat at some point today" };
const GOT_IT: ChatLine = {
  kind: "bud",
  text: "Got it: call Sam about the flat, today. After lunch work for you?",
  mark: "call Sam about the flat",
};
const YA: ChatLine = { kind: "you", text: "ya" };
const REMEMBERED: ChatLine = { kind: "memory", text: "Call Sam about the flat", meta: "Remembered · today, after lunch" };
const NUDGE: ChatLine = {
  kind: "nudge",
  text: "You said you'd call Sam about the flat today. Want me to set a 10-minute timer?",
  mark: "call Sam about the flat",
  actions: ["Start timer", "Later today"],
};
const BOOK: ChatLine = { kind: "you", text: "sam says book a viewing on the agency site" };

export const BEATS: Beat[] = [
  {
    id: "mention",
    time: "08:12",
    title: "Mention it once.",
    mark: "once",
    body: "On the bus, half awake, you tell BudByte in Telegram. No app to open, no list to keep. That's the whole system.",
    chat: [MENTION, GOT_IT, YA],
  },
  {
    id: "forget",
    time: "11:40",
    title: "Then the day happens.",
    mark: "happens",
    body: "Stand-up runs long, the dentist moves, Priya needs that invoice. Sam is gone from your head. Not from BudByte's.",
    chat: [MENTION, GOT_IT, YA, REMEMBERED],
  },
  {
    id: "nudge",
    time: "14:05",
    title: "A nudge, not a nag.",
    mark: "not a nag",
    body: "Right after lunch, one kind message with the smallest next step. No red badges, no guilt.",
    chat: [YA, REMEMBERED, NUDGE],
  },
  {
    id: "away",
    time: "14:21",
    title: "Away from your desk? Still fine.",
    mark: "Still fine",
    body: "Sam wants a viewing slot, and the agency's form is open on your PC at home. BudByte asks before it touches anything, and you answer from your phone.",
    chat: [
      NUDGE,
      BOOK,
      {
        kind: "approval",
        text: "Fill in the viewing form on your PC with your name and Thursday 6pm?",
        tier: "Review carefully",
        meaning: "Types for you on your computer.",
        actions: ["Approve", "Not now"],
      },
    ],
  },
  {
    id: "done",
    time: "16:30",
    title: "Done. Actually done.",
    mark: "Actually done",
    body: "Call made, viewing booked, nothing dropped. BudByte ticks it off and lets it go, so you can too.",
    chat: [
      BOOK,
      { kind: "bud", text: "Viewing form filled. Thursday 6pm is booked.", mark: "Thursday 6pm" },
      { kind: "done", text: "Call Sam about the flat", meta: "Done · 1 of 3 today" },
    ],
  },
];
