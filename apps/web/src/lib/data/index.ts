/**
 * The ONLY place screens get data from. Today it serves preview data with fake
 * latency; in Phases 2-4 each function becomes a call to the BudByte API through
 * @budbyte/api-client, with the same signature. Screens must not import ./seed.
 */
import "server-only";

import { connection } from "next/server";

import { seed } from "./seed";
import type { ActivityEntry, Approval, ChatMessage, Commitment, HomeData, Memory, SettingsData } from "./types";

export * from "./types";

/** True while the UI runs on preview data. Drives the "Preview data" badge. */
export const PREVIEW_MODE = true;

const LATENCY_MS = { fast: 250, normal: 600 } as const;

async function load(latency: number) {
  // Mark the render as request-time (Cache Components): real data is per-user and uncached.
  await connection();
  await new Promise((r) => setTimeout(r, latency));
  return seed(Date.now());
}

export async function getHome(): Promise<HomeData> {
  const s = await load(LATENCY_MS.normal);
  const startOfTomorrow = new Date();
  startOfTomorrow.setHours(24, 0, 0, 0);
  return {
    user: s.user,
    episode: s.episode,
    today: s.commitments.filter((c) => c.dueAt && new Date(c.dueAt) < startOfTomorrow && c.status !== "snoozed"),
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

export async function listCommitments(): Promise<Commitment[]> {
  return (await load(LATENCY_MS.normal)).commitments;
}

export async function listApprovals(): Promise<Approval[]> {
  return (await load(LATENCY_MS.normal)).approvals;
}

export async function listActivity(): Promise<ActivityEntry[]> {
  return (await load(LATENCY_MS.normal)).activity;
}

export async function listChat(): Promise<ChatMessage[]> {
  return (await load(LATENCY_MS.normal)).chat;
}

export async function getSettings(): Promise<SettingsData> {
  const s = await load(LATENCY_MS.normal);
  return { user: s.user, providers: s.providers, quota: s.quota, nudges: s.nudges, devices: s.devices };
}
