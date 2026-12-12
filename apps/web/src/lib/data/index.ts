/**
 * The ONLY place screens get data from. Chat and settings read the BudByte API (session
 * cookie forwarded); the other screens still serve preview data with fake latency until
 * their phases land (see PREVIEW_ROUTES in lib/preview.ts). Screens must not import ./seed.
 */
import "server-only";

import { redirect } from "next/navigation";
import { connection } from "next/server";
import { cache } from "react";

import { apiGet } from "../api-server";
import { seed } from "./seed";
import type {
  ActivityData,
  ActivityEntry,
  Approval,
  ApprovalsData,
  ChatData,
  ChatMessage,
  Commitment,
  HomeData,
  LlmTier,
  Me,
  Memory,
  MemoryData,
  Provider,
  SettingsData,
  TodosData,
  Usage,
} from "./types";

export * from "./types";

const LATENCY_MS = { fast: 250, normal: 600 } as const;

async function load(latency: number) {
  // Mark the render as request-time (Cache Components): real data is per-user and uncached.
  await connection();
  await new Promise((r) => setTimeout(r, latency));
  const now = Date.now();
  return { ...seed(now), now };
}

export async function getHome(): Promise<HomeData> {
  const s = await load(LATENCY_MS.normal);
  const startOfToday = new Date(s.now);
  startOfToday.setHours(0, 0, 0, 0);
  const startOfTomorrow = new Date(startOfToday.getTime() + 86_400_000);
  // Due before tomorrow and not snoozed; finished items only if finished today.
  const isToday = (c: Commitment) =>
    c.status === "done" ? !!c.completedAt && new Date(c.completedAt) >= startOfToday : true;
  return {
    now: s.now,
    user: s.user,
    episode: s.episode,
    today: s.commitments.filter(
      (c) => c.dueAt && new Date(c.dueAt) < startOfTomorrow && c.status !== "snoozed" && isToday(c),
    ),
    pendingApprovals: s.approvals.length,
    recentlyRemembered: [...s.memories].sort((a, b) => b.createdAt.localeCompare(a.createdAt)).slice(0, 3),
  };
}

export async function getPendingApprovalCount(): Promise<number> {
  return (await load(LATENCY_MS.fast)).approvals.length;
}

export async function listMemories(): Promise<Memory[]> {
  return (await load(LATENCY_MS.normal)).memories;
}

/** Memory screen: every memory plus the profile document and BudByte's pending edit. */
export async function getMemoryData(): Promise<MemoryData> {
  const s = await load(LATENCY_MS.normal);
  return { now: s.now, timezone: s.user.timezone, memories: s.memories, profile: s.profile };
}

export async function listCommitments(): Promise<Commitment[]> {
  return (await load(LATENCY_MS.normal)).commitments;
}

/** To-dos board: every commitment plus the clock and zone to bucket them by day. */
export async function getTodos(): Promise<TodosData> {
  const s = await load(LATENCY_MS.normal);
  return { now: s.now, timezone: s.user.timezone, todos: s.commitments };
}

export async function listApprovals(): Promise<Approval[]> {
  return (await load(LATENCY_MS.normal)).approvals;
}

/** Approvals inbox: pending requests plus the server clock for the expiry countdowns. */
export async function getApprovals(): Promise<ApprovalsData> {
  const s = await load(LATENCY_MS.normal);
  return { now: s.now, approvals: s.approvals };
}

export async function listActivity(): Promise<ActivityEntry[]> {
  return (await load(LATENCY_MS.normal)).activity;
}

/** Activity log: entries newest first, plus clock and zone for day grouping. */
export async function getActivity(): Promise<ActivityData> {
  const s = await load(LATENCY_MS.normal);
  const entries = [...s.activity].sort((a, b) => b.at.localeCompare(a.at));
  return { now: s.now, timezone: s.user.timezone, entries };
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
  const chat = await apiGet<{ messages: ChatMessage[]; tier: LlmTier }>("/chat/messages?limit=50");
  if (!chat) redirect("/sign-in?expired=1");
  return { now: Date.now(), timezone: me.timezone, messages: chat.messages, tier: chat.tier };
}

export async function getSettings(): Promise<SettingsData> {
  const me = await requireMe();
  const [providers, usage, s] = await Promise.all([
    apiGet<Provider[]>("/settings/providers"),
    apiGet<Usage>("/usage/today"),
    load(LATENCY_MS.fast),
  ]);
  if (!providers || !usage) redirect("/sign-in?expired=1");
  // Nudges and devices are still preview data.
  return { now: s.now, me, providers, usage, nudges: s.nudges, devices: s.devices };
}
