/**
 * The ONLY place screens get data from. Everything reads the BudByte API with the session cookie
 * forwarded, except approvals and devices, which show preview data until Phase 6. Screens must not
 * import ./seed.
 */
import "server-only";

import { redirect } from "next/navigation";
import { connection } from "next/server";
import { cache } from "react";

import { apiGet } from "../api-server";
import { columnOf } from "../todos";
import { dayOf } from "../zoned";
import {
  type ApiActivity,
  type ApiChatMessage,
  type ApiCommitment,
  type ApiEpisode,
  type ApiMemory,
  type ApiNudgePrefs,
  type ApiProfile,
  mapActivity,
  mapChatMessage,
  mapCommitment,
  mapEpisode,
  mapMemory,
  mapNudgePrefs,
  mapProfile,
  mapUser,
} from "./map";
import { collectPages, isSoftFailure, MAX_MEMORY_PAGES, MEMORY_PAGE_SIZE, pagePath, type Page } from "./paging";
import { seed } from "./seed";
import type {
  ActivityData,
  ApprovalsData,
  ChatData,
  Commitment,
  HomeData,
  LlmTier,
  Me,
  Memory,
  MemoryData,
  NudgePrefs,
  Provider,
  SettingsData,
  TodosData,
  Usage,
} from "./types";

export * from "./types";

/** Finished to-dos shown on the board. */
const DONE_SHOWN = 50;

/** Preview data for devices. */
async function load() {
  // Mark the render as request-time (Cache Components): real data is per-user and uncached.
  await connection();
  const now = Date.now();
  return { ...seed(now), now };
}

/**
 * The "where was I" card. null = no episode yet (a 401 was ruled out by requireMe a moment ago),
 * and also an API failure: the card may summarise with an LLM inline, so it must never take the
 * whole Today page down with it.
 */
async function latestEpisode(): Promise<ApiEpisode | null> {
  try {
    return await apiGet<ApiEpisode | null>("/episodes/latest");
  } catch (error) {
    if (isSoftFailure(error)) return null;
    throw error;
  }
}

/** Every memory, following next_cursor (500 per page, at most 10 pages). null = no session. */
async function allMemories(): Promise<{ items: ApiMemory[]; truncated: boolean } | null> {
  const base = `/memories?limit=${MEMORY_PAGE_SIZE}`;
  const got = await collectPages((cursor) => apiGet<Page<ApiMemory>>(pagePath(base, cursor)));
  return got;
}

/** Every unfinished to-do, and the latest finished ones. null = no session. */
async function allTodos(): Promise<{ todos: Commitment[]; olderDone: boolean } | null> {
  const [active, done] = await Promise.all([
    collectPages((cursor) => apiGet<Page<ApiCommitment>>(pagePath("/commitments?status=active&limit=200", cursor))),
    apiGet<Page<ApiCommitment>>(`/commitments?status=done&limit=${DONE_SHOWN}`),
  ]);
  if (!active || !done) return null;
  return { todos: [...active.items, ...done.items].map(mapCommitment), olderDone: done.next_cursor !== null };
}

export async function getHome(): Promise<HomeData> {
  const me = await requireMe();
  const [got, episode, recent] = await Promise.all([
    allTodos(),
    latestEpisode(),
    apiGet<{ items: ApiMemory[] }>("/memories?limit=3"),
  ]);
  if (!got || !recent) redirect("/sign-in?expired=1");
  const now = Date.now();
  const today = dayOf(now, me.timezone);
  return {
    now,
    user: mapUser(me),
    episode: episode ? mapEpisode(episode) : null,
    // Finished ones stay in sight only on the day they were finished.
    today: got.todos.filter((c) =>
      c.status === "done"
        ? !!c.completedAt && dayOf(Date.parse(c.completedAt), me.timezone) === today
        : columnOf(c, now, me.timezone) === "today",
    ),
    recentlyRemembered: recent.items.map(mapMemory),
  };
}

export async function listMemories(): Promise<Memory[]> {
  await requireMe();
  const got = await allMemories();
  if (!got) redirect("/sign-in?expired=1");
  return got.items.map(mapMemory);
}

/** Memory screen: every memory plus the profile document and BudByte's pending edit. */
export async function getMemoryData(): Promise<MemoryData> {
  const me = await requireMe();
  const [got, profile] = await Promise.all([allMemories(), apiGet<ApiProfile>("/profile")]);
  if (!got || !profile) redirect("/sign-in?expired=1");
  return {
    now: Date.now(),
    timezone: me.timezone,
    memories: got.items.map(mapMemory),
    truncated: got.truncated,
    shownCap: MEMORY_PAGE_SIZE * MAX_MEMORY_PAGES,
    profile: mapProfile(profile),
  };
}

/** To-dos board: unfinished and recently finished to-dos, plus the clock and zone to sort them by day. */
export async function getTodos(): Promise<TodosData> {
  const me = await requireMe();
  const got = await allTodos();
  if (!got) redirect("/sign-in?expired=1");
  return { now: Date.now(), timezone: me.timezone, ...got };
}

/** Approvals inbox: always empty until the desktop app exists (Phase 6), plus the server clock for the countdowns. */
export async function getApprovals(): Promise<ApprovalsData> {
  const s = await load();
  return { now: s.now, approvals: [] };
}

/** Activity log: the latest entries, newest first, plus clock and zone for day grouping. */
export async function getActivity(): Promise<ActivityData> {
  const me = await requireMe();
  const page = await apiGet<Page<ApiActivity>>("/activity?limit=200");
  if (!page) redirect("/sign-in?expired=1");
  return { now: Date.now(), timezone: me.timezone, entries: page.items.map(mapActivity), truncated: page.next_cursor !== null };
}

/** Saved nudge settings (the defaults for someone who never saved any). */
export async function getNudgePrefs(): Promise<NudgePrefs> {
  const prefs = await apiGet<ApiNudgePrefs>("/settings/nudges");
  if (!prefs) redirect("/sign-in?expired=1");
  return mapNudgePrefs(prefs);
}

/** The signed-in user, or null when there is no valid session (401). Deduped per request. */
export const getMe = cache(async (): Promise<Me | null> => {
  await connection();
  return apiGet<Me>("/me");
});

/** Like getMe, but sends visitors without a valid session to sign in. */
export async function requireMe(): Promise<Me> {
  const me = await getMe();
  if (!me) redirect("/sign-in?expired=1");
  return me;
}

export async function getChat(): Promise<ChatData> {
  const me = await requireMe();
  const chat = await apiGet<{ messages: ApiChatMessage[]; tier: LlmTier }>("/chat/messages?limit=50");
  if (!chat) redirect("/sign-in?expired=1");
  return { now: Date.now(), timezone: me.timezone, messages: chat.messages.map(mapChatMessage), tier: chat.tier };
}

export async function getSettings(): Promise<SettingsData> {
  const me = await requireMe();
  const [providers, usage, nudges, s] = await Promise.all([
    apiGet<Provider[]>("/settings/providers"),
    apiGet<Usage>("/usage/today"),
    getNudgePrefs(),
    load(),
  ]);
  if (!providers || !usage) redirect("/sign-in?expired=1");
  // Devices are still preview data (Phase 6).
  return { now: s.now, me, providers, usage, nudges, devices: s.devices };
}
