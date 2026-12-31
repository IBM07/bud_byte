/**
 * UI-facing domain types. They mirror the planned data model (plan §3) and will be
 * replaced by the generated @budbyte/api-client types as Phases 2-4 land.
 */

export type Channel = "telegram" | "web" | "desktop";
export type ISODate = string;

export type MemoryKind = "fact" | "preference" | "person" | "place" | "routine";

export interface Memory {
  id: string;
  kind: MemoryKind;
  content: string;
  source: Channel;
  /** Untrusted = came from forwarded or web content; never used to authorise actions. */
  trust: "trusted" | "untrusted";
  /** 0..1, decays over time unless pinned or recalled. Rendered as opacity. */
  strength: number;
  pinned: boolean;
  createdAt: ISODate;
  lastRecalledAt: ISODate | null;
}

export type CommitmentStatus = "open" | "done" | "snoozed";

/** How a to-do repeats, exactly as the API stores it. Days: 0 is Monday. */
export interface RepeatRule {
  freq: "daily" | "weekdays" | "weekly" | "monthly";
  days?: number[] | null;
  day_of_month?: number | null;
  /** "HH:MM" local time; none for a date-only to-do. */
  time?: string | null;
}

export type DueKind = "none" | "date" | "datetime";

export interface Commitment {
  id: string;
  title: string;
  /** Who or what it's for, in the user's words ("for Sam", "rent"). */
  context: string | null;
  dueAt: ISODate | null;
  /** "date": due that day with no time; dueAt is then the day's start in the user's zone. */
  dueKind: DueKind;
  status: CommitmentStatus;
  snoozedUntil: ISODate | null;
  recurrence: RepeatRule | null;
  source: Channel;
  /** The message it was extracted from, so the user can check BudByte got it right. */
  quote: string | null;
  completedAt: ISODate | null;
}

/** Desktop action risk tiers (plan §6). */
export type Tier = 0 | 1 | 2 | 3;

export interface Approval {
  id: string;
  /** Plain-language summary of what will happen. */
  summary: string;
  /** Exact action, e.g. the app path or URL. */
  detail: string;
  tier: Tier;
  device: string;
  /** Why BudByte wants to do this (the request it came from). */
  reason: string;
  requestedAt: ISODate;
  expiresAt: ISODate;
}

export type ActivityKind = "memory" | "nudge" | "action" | "approval" | "chat";

export interface ActivityEntry {
  id: string;
  at: ISODate;
  kind: ActivityKind;
  title: string;
  detail: string | null;
  channel: Channel;
  tier?: Tier;
  outcome?: "done" | "denied" | "expired" | "snoozed" | "ignored";
}

/** "Where was I?" snapshot (plan §4 context_restore). */
export interface Episode {
  id: string;
  title: string;
  /** Null until the conversation has been summarised; show the title and time only. */
  summary: string | null;
  startedAt: ISODate;
  endedAt: ISODate;
  /** Loose ends BudByte noticed in that session. */
  openThreads: string[];
  /** Desktop apps (Phase 6). Empty until the desktop app joins episodes. */
  apps: string[];
}

/** A to-do a message added; `id` is the to-do's own id. */
export interface ChatChip {
  type: "commitment";
  id: string;
  label: string;
  dueAt: ISODate | null;
  dueKind: DueKind;
}

/** A button under a buddy reply. Only "forget" exists; the user confirms it. */
export interface ChatAction {
  type: "forget";
  memoryId: string;
  label: string;
  /** The memory is gone already: say so instead of offering the button again. */
  done: boolean;
}

/** A button under a buddy reply that opens a page of the app. */
export interface ChatLink {
  href: string;
  label: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "buddy";
  text: string;
  at: ISODate;
  channel: Channel;
  /** Buttons for what BudByte just saved ("Forget: ..."). */
  actions?: ChatAction[];
  /** What BudByte captured from this message; editable in the UI. */
  chips?: ChatChip[];
  /** Pages the reply points to. */
  links?: ChatLink[];
}

export interface Device {
  id: string;
  name: string;
  status: "online" | "offline" | "paused";
  /** null until it connects for the first time. */
  lastSeenAt: ISODate | null;
  pairedAt: ISODate;
  /** What runs on it without asking ("Always allow"). */
  always: string[];
}

// TODO(gen): the Phase 2 types below mirror the spec (Auth API, Quota and BYOK, Chat API).
// Replace them with @budbyte/api-client types once the client is regenerated.

/** Gateway degradation ladder. `small` = lighter models, `no_llm` = template replies. */
export type LlmTier = "full" | "small" | "no_llm" | "queued";

export interface Identity {
  kind: string;
  username: string | null;
}

/** GET /me. */
export interface Me {
  id: string;
  display_name: string;
  timezone: string;
  /** False until a browser or Telegram set the zone; times are read as UTC until then. */
  timezone_confirmed: boolean;
  is_admin: boolean;
  identities: Identity[];
}

/** GET /settings/providers. Never contains the key itself. */
export interface Provider {
  id: string;
  label: string;
  shared_available: boolean;
  byok: { last4: string } | null;
}

/** GET /usage/today. */
export interface Usage {
  tier: LlmTier;
  credits_used: number;
  credits_limit: number;
  byok: boolean;
}

export interface NudgePrefs {
  quietHours: { start: string; end: string };
  tone: "gentle" | "direct" | "playful";
  channel: "telegram" | "web";
  maxPerDay: number;
  checkin: { enabled: boolean; time: string };
  pausedUntil: ISODate | null;
}

export interface User {
  id: string;
  name: string;
  timezone: string;
  telegramLinked: boolean;
  email: string | null;
}

export interface HomeData {
  /** Server time the data was generated at (ms). Render relative times from this, not Date.now(). */
  now: number;
  user: User;
  episode: Episode | null;
  today: Commitment[];
  recentlyRemembered: Memory[];
}

export interface ChatData {
  now: number;
  timezone: string;
  messages: ChatMessage[];
  tier: LlmTier;
}

export interface SettingsData {
  now: number;
  me: Me;
  providers: Provider[];
  usage: Usage;
  nudges: NudgePrefs;
  /** null when this account can't control a PC. */
  devices: Device[] | null;
}

/**
 * The user's profile: a short markdown document BudByte keeps about them (plan §3
 * profile_md). BudByte may propose edits; the user reviews them as a diff.
 */
export interface ProfileRevision {
  id: string;
  at: ISODate;
  author: "you" | "budbyte";
  summary: string;
  before: string;
  after: string;
}

export interface ProfileProposal {
  id: string;
  createdAt: ISODate;
  /** Why BudByte wants the change, in plain words. */
  reason: string;
  /** The full proposed profile. */
  after: string;
}

export interface Profile {
  markdown: string;
  /** Bumped on every save; sent back so a stale editor gets a 409 instead of overwriting. */
  version: number;
  /** Null until the first save. */
  updatedAt: ISODate | null;
  proposal: ProfileProposal | null;
  revisions: ProfileRevision[];
}

export interface ActivityData {
  now: number;
  timezone: string;
  entries: ActivityEntry[];
  /** Older entries exist than the ones listed. */
  truncated: boolean;
}

export interface ApprovalsData {
  now: number;
  /** null when this account can't control a PC. */
  approvals: Approval[] | null;
}

export interface TodosData {
  now: number;
  timezone: string;
  todos: Commitment[];
  /** More finished to-dos exist than the ones listed. */
  olderDone: boolean;
}

export interface MemoryData {
  now: number;
  timezone: string;
  memories: Memory[];
  /** The list stopped at the paging cap: older memories exist and are only reachable by search. */
  truncated: boolean;
  /** How many memories the cap allows (shown in the note). */
  shownCap: number;
  profile: Profile;
}
