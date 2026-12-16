/**
 * Snake_case API shapes to the camelCase UI types. Pure and import-free of Next, so both
 * server data loaders and client components (chat history polling) can use it.
 */
import type { components } from "@budbyte/api-client";

import type { Channel, ChatAction, ChatMessage, Episode, Me, Memory, Profile, User } from "./types";

type Schemas = components["schemas"];
export type ApiMemory = Schemas["MemoryOut"];
export type ApiProfile = Schemas["ProfileOut"];
export type ApiEpisode = Schemas["EpisodeOut"];
export type ApiAction = Schemas["ActionOut"];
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

export function mapAction(a: ApiAction): ChatAction {
  return { type: a.type, memoryId: a.memory_id, label: a.label };
}

/** Same as the wire format except `actions` is camelCase and absent when empty. */
export function mapChatMessage(m: ApiChatMessage): ChatMessage {
  const { actions, channel, ...rest } = m;
  return {
    ...rest,
    channel: asChannel(channel),
    ...(actions && actions.length > 0 ? { actions: actions.map(mapAction) } : {}),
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
