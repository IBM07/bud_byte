/**
 * Snake_case API shapes to the camelCase UI types. Pure and import-free of Next, so both
 * server data loaders and client components (chat history polling) can use it.
 */
import type { components } from "@budbyte/api-client";

import type {
  ActivityEntry,
  Approval,
  Channel,
  ChatAction,
  ChatChip,
  ChatLink,
  ChatMessage,
  Commitment,
  Device,
  Episode,
  Me,
  Memory,
  NudgePrefs,
  Profile,
  User,
} from "./types";

type Schemas = components["schemas"];
export type ApiMemory = Schemas["MemoryOut"];
export type ApiProfile = Schemas["ProfileOut"];
export type ApiEpisode = Schemas["EpisodeOut"];
export type ApiAction = Schemas["ForgetActionOut"] | Schemas["TodoActionOut"] | Schemas["OpenActionOut"];
export type ApiCommitment = Schemas["CommitmentOut"];
export type ApiActivity = Schemas["ActivityOut"];
export type ApiApproval = Schemas["ApprovalOut"];
export type ApiDevice = Schemas["DeviceOut"];
export type ApiNudgePrefs = Required<Schemas["NudgePrefs"]>;
/** A chat history item. `actions` is optional so older servers still map. */
export interface ApiChatMessage {
  id: string;
  role: "user" | "buddy";
  text: string;
  at: string;
  channel: string;
  actions?: ApiAction[];
}

const CHANNELS: readonly string[] = ["telegram", "web", "desktop"];
const asChannel = (c: string): Channel => (CHANNELS.includes(c) ? (c as Channel) : "web");

export function mapMemory(m: ApiMemory): Memory {
  return {
    id: m.id,
    kind: m.kind,
    content: m.content,
    source: asChannel(m.source),
    // Anything we can't classify is treated as untrusted: it must never authorise an action.
    trust: m.trust === "trusted" ? "trusted" : "untrusted",
    strength: m.strength,
    pinned: m.pinned,
    createdAt: m.created_at,
    lastRecalledAt: m.last_recalled_at,
  };
}

export function mapEpisode(e: ApiEpisode): Episode {
  return {
    id: e.id,
    title: e.title,
    summary: e.summary,
    startedAt: e.started_at ?? e.ended_at,
    endedAt: e.ended_at,
    openThreads: e.open_threads,
    apps: [], // desktop apps join episodes in Phase 6
  };
}

export function mapProfile(p: ApiProfile): Profile {
  return {
    markdown: p.markdown,
    version: p.version,
    updatedAt: p.updated_at,
    proposal: p.proposal
      ? { id: p.proposal.id, createdAt: p.proposal.created_at, reason: p.proposal.reason, after: p.proposal.after }
      : null,
    // History is what actually changed the profile. Proposals still waiting, or turned down, are not history.
    revisions: p.revisions
      .filter((r) => r.status === "applied")
      .map((r) => {
        const author = r.author === "you" ? "you" : "budbyte";
        return {
          id: r.id,
          at: r.decided_at ?? r.created_at,
          author,
          summary: r.reason || (author === "you" ? "You edited your profile" : "BudByte updated your profile"),
          before: r.before,
          after: r.after,
        };
      }),
  };
}

/** Pages a reply can point to. The server names the page; the address and the words are ours. */
const PAGES: Record<Schemas["OpenActionOut"]["page"], ChatLink> = {
  settings_data: { href: "/settings#data", label: "Open Your data in Settings" },
};

/** What a reply carries: buttons to forget a memory, chips for the to-dos it added, links to pages. */
export function mapActions(list: ApiAction[]): { actions: ChatAction[]; chips: ChatChip[]; links: ChatLink[] } {
  const links: ChatLink[] = [];
  const actions: ChatAction[] = [];
  const chips: ChatChip[] = [];
  for (const a of list) {
    if (a.type === "forget") actions.push({ type: "forget", memoryId: a.memory_id, label: a.label, done: a.done ?? false });
    else if (a.type === "todo") {
      chips.push({ type: "commitment", id: a.commitment_id, label: a.label, dueAt: moment(a.due_at), dueKind: a.due_kind });
    } else if (a.type === "open" && Object.hasOwn(PAGES, a.page)) links.push(PAGES[a.page]);
  }
  return { actions, chips, links };
}

/** One spelling for a moment, so unchanged times compare equal ("…:00Z" and "…:00.000Z"). */
const moment = (value: string | null) => (value === null ? null : new Date(value).toISOString());

export function mapCommitment(c: ApiCommitment): Commitment {
  return {
    id: c.id,
    title: c.title,
    context: c.context,
    dueAt: moment(c.due_at),
    dueKind: c.due_kind,
    status: c.status,
    snoozedUntil: moment(c.snoozed_until),
    recurrence: c.recurrence,
    source: asChannel(c.source_channel),
    quote: c.quote,
    completedAt: c.completed_at,
  };
}

export function mapActivity(a: ApiActivity): ActivityEntry {
  return {
    id: a.id,
    at: a.at,
    kind: a.kind,
    title: a.title,
    detail: a.detail,
    channel: a.channel,
    ...(a.outcome ? { outcome: a.outcome } : {}),
  };
}

/** `current` with every field that differs between `from` and `to` set as in `to`. */
export function applyEdits<T extends object>(from: T, to: T, current: T): T {
  const changed = (Object.keys(to) as (keyof T)[]).filter((k) => JSON.stringify(from[k]) !== JSON.stringify(to[k]));
  return { ...current, ...Object.fromEntries(changed.map((k) => [k, to[k]])) };
}

export function mapApproval(a: ApiApproval): Approval {
  return {
    id: a.id,
    summary: a.summary,
    detail: a.detail,
    tier: a.tier as Approval["tier"],
    device: a.device,
    reason: a.reason,
    requestedAt: a.requested_at,
    expiresAt: a.expires_at,
  };
}

export function mapDevice(d: ApiDevice): Device {
  return { id: d.id, name: d.name, status: d.status, lastSeenAt: d.last_seen_at, pairedAt: d.paired_at, always: d.always };
}

export function mapNudgePrefs(p: ApiNudgePrefs): NudgePrefs {
  return {
    quietHours: { start: p.quiet_start, end: p.quiet_end },
    tone: p.tone,
    channel: p.channel,
    maxPerDay: p.max_per_day,
    checkin: { enabled: p.checkin_enabled, time: p.checkin_time },
    pausedUntil: p.paused_until,
  };
}

/** PUT replaces every setting, so this always sends all of them. */
export function toApiNudgePrefs(p: NudgePrefs): ApiNudgePrefs {
  return {
    quiet_start: p.quietHours.start,
    quiet_end: p.quietHours.end,
    tone: p.tone,
    channel: p.channel,
    max_per_day: p.maxPerDay,
    checkin_enabled: p.checkin.enabled,
    checkin_time: p.checkin.time,
    paused_until: p.pausedUntil,
  };
}

/** Same as the wire format except `actions` become buttons, chips and links, absent when empty. */
export function mapChatMessage(m: ApiChatMessage): ChatMessage {
  const { actions: raw, channel, ...rest } = m;
  const { actions, chips, links } = mapActions(raw ?? []);
  return {
    ...rest,
    channel: asChannel(channel),
    ...(actions.length > 0 ? { actions } : {}),
    ...(chips.length > 0 ? { chips } : {}),
    ...(links.length > 0 ? { links } : {}),
  };
}

/** The signed-in account as the Today screen's `user`. Telegram and email stay preview-only fields. */
export function mapUser(me: Me): User {
  return {
    id: me.id,
    name: me.display_name.trim(),
    timezone: me.timezone,
    telegramLinked: me.identities.some((i) => i.kind === "telegram"),
    email: null,
  };
}
