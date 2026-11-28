/**
 * Preview data. Times are relative to `now`, so the UI always looks current.
 * Copy is written in BudByte's voice (see design-system MASTER.md §7).
 */
import type {
  ActivityEntry,
  Approval,
  ChatMessage,
  Commitment,
  Device,
  Episode,
  Memory,
  NudgePrefs,
  Profile,
  Provider,
  Quota,
  User,
} from "./types";

const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

export function seed(now: number) {
  const at = (offsetMs: number) => new Date(now + offsetMs).toISOString();
  const todayAt = (h: number, m = 0) => {
    const d = new Date(now);
    d.setHours(h, m, 0, 0);
    return d.toISOString();
  };

  const user: User = {
    id: "u_1",
    name: "Ibrahim",
    // Preview: use the machine's zone so seeded "today at 6 pm" times display as 6 pm.
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    telegramLinked: true,
    email: null,
  };

  const memories: Memory[] = [
    { id: "m1", kind: "person", content: "Sam's birthday is on 3 December. They like single-origin coffee.", source: "telegram", trust: "trusted", strength: 0.95, pinned: true, createdAt: at(-12 * DAY), lastRecalledAt: at(-2 * HOUR) },
    { id: "m2", kind: "preference", content: "You focus best between 10:00 and 13:00. Nudges outside that window can wait.", source: "web", trust: "trusted", strength: 0.88, pinned: true, createdAt: at(-30 * DAY), lastRecalledAt: at(-1 * DAY) },
    { id: "m3", kind: "fact", content: "Your passport expires in March 2027. Renewal takes about 6 weeks.", source: "telegram", trust: "trusted", strength: 0.72, pinned: false, createdAt: at(-20 * DAY), lastRecalledAt: null },
    { id: "m4", kind: "routine", content: "Rent goes out on the 1st. You pay it from the HDFC account.", source: "telegram", trust: "trusted", strength: 0.81, pinned: false, createdAt: at(-45 * DAY), lastRecalledAt: at(-16 * DAY) },
    { id: "m5", kind: "place", content: "The good printer is on the 2nd floor, next to the kitchen.", source: "desktop", trust: "trusted", strength: 0.41, pinned: false, createdAt: at(-60 * DAY), lastRecalledAt: null },
    { id: "m6", kind: "fact", content: "The BudByte repo lives at github.com/IBM07/bud_byte.", source: "web", trust: "trusted", strength: 0.66, pinned: false, createdAt: at(-3 * DAY), lastRecalledAt: at(-3 * HOUR) },
    { id: "m7", kind: "preference", content: "You prefer voice notes over long texts when you're walking.", source: "telegram", trust: "trusted", strength: 0.58, pinned: false, createdAt: at(-9 * DAY), lastRecalledAt: null },
    { id: "m8", kind: "fact", content: "A forwarded article said standing desks double productivity.", source: "telegram", trust: "untrusted", strength: 0.22, pinned: false, createdAt: at(-25 * DAY), lastRecalledAt: null },
    { id: "m9", kind: "person", content: "Priya from design reviews the landing page copy. Send drafts on Thursdays.", source: "web", trust: "trusted", strength: 0.77, pinned: false, createdAt: at(-1 * DAY), lastRecalledAt: null },
  ];

  const commitments: Commitment[] = [
    { id: "c1", title: "Call Sam about the weekend", context: "for Sam", dueAt: todayAt(18), status: "open", source: "telegram", quote: "remind me to call Sam this evening about the weekend", completedAt: null },
    { id: "c2", title: "Send landing page draft to Priya", context: "work", dueAt: todayAt(15, 30), status: "open", source: "web", quote: "I need to get the landing draft to Priya today", completedAt: null },
    { id: "c3", title: "Take the blue jacket to the dry cleaner", context: null, dueAt: todayAt(11), status: "open", source: "telegram", quote: "jacket to dry cleaner before lunch", completedAt: null },
    { id: "c4", title: "Book passport renewal appointment", context: "travel", dueAt: at(3 * DAY), status: "open", source: "telegram", quote: "should book the passport thing soon", completedAt: null },
    { id: "c5", title: "Buy coffee beans for Sam's birthday", context: "for Sam", dueAt: at(9 * DAY), status: "open", source: "web", quote: null, completedAt: null },
    { id: "c6", title: "Reply to the CodeRabbit review comments", context: "BudByte", dueAt: at(1 * DAY), status: "snoozed", source: "desktop", quote: "deal with the PR comments tomorrow", completedAt: null },
    { id: "c7", title: "Pay electricity bill", context: "home", dueAt: at(-1 * DAY), status: "done", source: "telegram", quote: null, completedAt: at(-20 * HOUR) },
    { id: "c8", title: "Water the plants", context: "home", dueAt: todayAt(9), status: "done", source: "telegram", quote: null, completedAt: at(-3 * HOUR) },
  ];

  const approvals: Approval[] = [
    { id: "a1", summary: "Open Figma and the landing page file", detail: "figma://file/budbyte-landing", tier: 1, device: "Desk PC", reason: "You asked: \"open the landing design so I can send it to Priya\"", requestedAt: at(-2 * MIN), expiresAt: at(13 * MIN) },
    { id: "a2", summary: "Install VLC media player", detail: "winget install --exact --id VideoLAN.VLC", tier: 2, device: "Desk PC", reason: "You asked: \"get me something that plays mkv files\"", requestedAt: at(-6 * MIN), expiresAt: at(9 * MIN) },
  ];

  const activity: ActivityEntry[] = [
    { id: "e1", at: at(-2 * MIN), kind: "approval", title: "Asked to open Figma", detail: "Waiting for your approval", channel: "telegram", tier: 1 },
    { id: "e2", at: at(-40 * MIN), kind: "memory", title: "Remembered: Priya reviews landing copy on Thursdays", detail: null, channel: "web" },
    { id: "e3", at: at(-2 * HOUR), kind: "nudge", title: "Nudged: water the plants", detail: "Gentle tone, 15 minutes early", channel: "telegram", outcome: "done" },
    { id: "e4", at: at(-3 * HOUR), kind: "action", title: "Opened github.com/IBM07/bud_byte/pull/1", detail: "Desk PC · approved from Telegram", channel: "desktop", tier: 1, outcome: "done" },
    { id: "e5", at: at(-5 * HOUR), kind: "chat", title: "Answered: \"when is Sam's birthday?\"", detail: "3 December", channel: "telegram" },
    { id: "e6", at: at(-26 * HOUR), kind: "action", title: "Ran winget upgrade --all", detail: "Denied by you", channel: "desktop", tier: 2, outcome: "denied" },
    { id: "e7", at: at(-27 * HOUR), kind: "nudge", title: "Nudged: pay electricity bill", detail: "Direct tone, on time", channel: "telegram", outcome: "done" },
    { id: "e8", at: at(-30 * HOUR), kind: "nudge", title: "Nudged: stretch break", detail: "Snoozed 30 minutes", channel: "desktop", outcome: "snoozed" },
    { id: "e9", at: at(-50 * HOUR), kind: "memory", title: "Remembered: passport expires March 2027", detail: null, channel: "telegram" },
  ];

  const episode: Episode = {
    id: "ep1",
    title: "Landing page copy",
    summary: "You were rewriting the hero headline for the landing page and comparing two versions in Figma. You'd settled on the shorter one but hadn't sent it to Priya.",
    startedAt: at(-3 * HOUR - 40 * MIN),
    endedAt: at(-2 * HOUR - 55 * MIN),
    openThreads: ["Send the shorter headline to Priya", "Export the hero image at 2x", "Decide on the CTA wording"],
    apps: ["Figma", "VS Code", "Chrome"],
  };

  const chat: ChatMessage[] = [
    { id: "t1", role: "user", text: "remind me to call Sam this evening about the weekend", at: at(-5 * HOUR), channel: "telegram" },
    { id: "t2", role: "buddy", text: "Got it. I'll nudge you at 6 pm to call Sam about the weekend.", at: at(-5 * HOUR + 4000), channel: "telegram", chips: [{ type: "commitment", id: "c1", label: "Call Sam about the weekend", dueAt: todayAt(18) }] },
    { id: "t3", role: "user", text: "when is Sam's birthday again?", at: at(-2 * HOUR), channel: "telegram" },
    { id: "t4", role: "buddy", text: "3 December. Last time you mentioned they like single-origin coffee, so beans could be a good gift. Want me to add that to your list?", at: at(-2 * HOUR + 5000), channel: "telegram", chips: [{ type: "memory", id: "m1", label: "Sam's birthday: 3 December" }] },
    { id: "t5", role: "user", text: "yes, a week before", at: at(-2 * HOUR + 60_000), channel: "telegram" },
    { id: "t6", role: "buddy", text: "Done. I'll remind you to buy coffee beans on 26 November.", at: at(-2 * HOUR + 64_000), channel: "telegram", chips: [{ type: "commitment", id: "c5", label: "Buy coffee beans for Sam's birthday", dueAt: at(9 * DAY) }] },
  ];

  const devices: Device[] = [
    { id: "d1", name: "Desk PC", status: "online", lastSeenAt: at(-1 * MIN), pairedAt: at(-14 * DAY) },
    { id: "d2", name: "Laptop", status: "offline", lastSeenAt: at(-2 * DAY), pairedAt: at(-40 * DAY) },
  ];

  const providers: Provider[] = [
    { id: "groq", name: "Groq", role: "Chat and routing", status: "healthy", byok: false },
    { id: "gemini", name: "Google Gemini", role: "Fallback, vision", status: "healthy", byok: false },
    { id: "mistral", name: "Mistral", role: "Fallback", status: "cooling-down", byok: false },
    { id: "openrouter", name: "OpenRouter (free models)", role: "Last resort", status: "healthy", byok: false },
  ];

  const quota: Quota = { usedToday: 37, dailyLimit: 120, mode: "full" };
  const nudges: NudgePrefs = { quietHours: { start: "22:30", end: "08:00" }, tone: "gentle", channel: "telegram", maxPerDay: 8 };

  const profileV1 = [
    "## About you",
    "- Name: Ibrahim",
    "- Works on: BudByte, a side project",
    "- Best focus: 10:00 to 13:00",
    "",
    "## People",
    "- Sam: close friend. Birthday 3 December. Likes single-origin coffee.",
    "- Priya: design. Reviews landing page copy.",
    "",
    "## How to nudge you",
    "- Gentle tone. Nothing after 22:30.",
    "- Voice notes when you're walking.",
  ].join("\n");
  const profileV0 = profileV1
    .replace("- Priya: design. Reviews landing page copy.\n", "")
    .replace("- Voice notes when you're walking.", "- Short texts.");
  const profile: Profile = {
    markdown: profileV1,
    updatedAt: at(-1 * DAY),
    proposal: {
      id: "pp1",
      createdAt: at(-40 * MIN),
      reason: "You told me Priya wants drafts on Thursdays, and you've snoozed the last three evening nudges.",
      after: profileV1
        .replace("- Priya: design. Reviews landing page copy.", "- Priya: design. Reviews landing page copy. Send drafts on Thursdays.")
        .replace("- Gentle tone. Nothing after 22:30.", "- Gentle tone. Nothing after 21:00."),
    },
    revisions: [
      { id: "pr2", at: at(-1 * DAY), author: "budbyte", summary: "Added Priya and your walking preference", before: profileV0, after: profileV1 },
      { id: "pr1", at: at(-14 * DAY), author: "you", summary: "Wrote your first profile during setup", before: "", after: profileV0 },
    ],
  };

  return { user, memories, commitments, approvals, activity, episode, chat, devices, providers, quota, nudges, profile };
}
