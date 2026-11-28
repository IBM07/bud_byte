/**
 * The ONLY place screens get data from. Today it serves preview data with fake
 * latency; in Phases 2-4 each function becomes a call to the BudByte API through
 * @budbyte/api-client, with the same signature. Screens must not import ./seed.
 */
import "server-only";

import { connection } from "next/server";

import { seed } from "./seed";
import type { ActivityEntry, Approval, ChatData, Commitment, HomeData, Memory, MemoryData, SettingsData, TodosData, ApprovalsData, ActivityData } from "./types";

export * from "./types";

/** True while the UI runs on preview data. Drives the "Preview data" badge. */
export const PREVIEW_MODE = true;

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

export async function getChat(): Promise<ChatData> {
  const s = await load(LATENCY_MS.normal);
  return { now: s.now, timezone: s.user.timezone, messages: s.chat };
}

export async function getSettings(): Promise<SettingsData> {
  const s = await load(LATENCY_MS.normal);
  return { now: s.now, user: s.user, providers: s.providers, quota: s.quota, nudges: s.nudges, devices: s.devices };
}
