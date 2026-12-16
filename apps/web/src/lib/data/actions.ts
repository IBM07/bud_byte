/**
 * Mutations, called from client components after an optimistic update.
 * Real (same-origin /api/* rewrite): provider keys, logout, memories and the profile
 * (chat: lib/chat-stream.ts, sign-in: lib/telegram-login.ts). Everything else is preview: it resolves after a short
 * delay and changes nothing on a server.
 * Every function returns { ok } so callers can roll back on failure.
 */
import { memoryError, type Subject } from "./errors";
import { type ApiMemory, type ApiProfile, mapMemory, mapProfile } from "./map";
import type { Commitment, CommitmentStatus, ISODate, Memory, MemoryKind, NudgePrefs, Profile } from "./types";

export type Result = { ok: true } | { ok: false; error: string };
type Fail = { ok: false; error: string };
const NO_NETWORK = "Couldn't reach BudByte. Check your connection and try again.";

const delay = (ms = 350) => new Promise<Result>((r) => setTimeout(() => r({ ok: true }), ms));

const KEY_ERRORS: Record<string, string> = {
  invalid_key: "The provider rejected that key. Check you copied the whole key and that it is still active.",
  provider_unavailable: "That provider isn't answering right now, so BudByte couldn't check the key. Try again in a few minutes.",
  validation_failed: "BudByte couldn't check the key right now. Nothing was saved. Try again in a moment.",
};

async function errorCode(res: Response): Promise<string | null> {
  try {
    const body = (await res.json()) as { error?: unknown };
    return typeof body.error === "string" ? body.error : null;
  } catch {
    return null;
  }
}

/** One JSON request to the memory/profile API; a thrown network error becomes a friendly failure. */
async function request(
  method: string,
  path: string,
  subject: Subject,
  body?: unknown,
  signal?: AbortSignal,
): Promise<{ ok: true; res: Response } | Fail> {
  try {
    const res = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? {} : { "content-type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
    if (res.ok) return { ok: true, res };
    return { ok: false, error: memoryError(subject, res.status, await errorCode(res)) };
  } catch {
    return { ok: false, error: NO_NETWORK };
  }
}

const patchMemory = async (id: string, change: Record<string, unknown>): Promise<Result> => {
  const r = await request("PATCH", `/memories/${encodeURIComponent(id)}`, "memory", change);
  return r.ok ? { ok: true } : r;
};

export const actions = {
  setCommitmentStatus: (_id: string, _status: CommitmentStatus) => delay(),
  rescheduleCommitment: (_id: string, _dueAt: ISODate | null) => delay(),
  /** Move on the board: new due date and/or status in one call. */
  updateCommitment: (_id: string, _patch: Pick<Commitment, "dueAt" | "status" | "completedAt">) => delay(),
  pinMemory: (id: string, pinned: boolean) => patchMemory(id, { pinned }),
  editMemory: (id: string, content: string) => patchMemory(id, { content }),
  /** Hard delete. A 404 means it is already gone, which is what the user wanted. */
  async forgetMemory(id: string, opts: { keepalive?: boolean } = {}): Promise<Result> {
    try {
      // keepalive lets the request finish while the page is closing (a delete held back for Undo).
      const res = await fetch(`/api/memories/${encodeURIComponent(id)}`, { method: "DELETE", keepalive: opts.keepalive });
      if (res.ok || res.status === 404) return { ok: true };
      return { ok: false, error: memoryError("memory", res.status, await errorCode(res)) };
    } catch {
      return { ok: false, error: NO_NETWORK };
    }
  },
  async addMemory(content: string, kind: MemoryKind): Promise<{ ok: true; memory: Memory } | Fail> {
    const r = await request("POST", "/memories", "memory", { content, kind });
    return r.ok ? { ok: true, memory: mapMemory((await r.res.json()) as ApiMemory) } : r;
  },
  /** Closest matches by meaning. `signal` lets the caller drop a stale request. */
  async searchMemories(q: string, signal?: AbortSignal): Promise<{ ok: true; memories: Memory[] } | Fail> {
    const r = await request("GET", `/memories/search?q=${encodeURIComponent(q)}&k=10`, "memory", undefined, signal);
    return r.ok ? { ok: true, memories: ((await r.res.json()) as ApiMemory[]).map(mapMemory) } : r;
  },
  /** `version` is the one the editor started from; a stale one comes back as a conflict. */
  async saveProfile(markdown: string, version: number): Promise<{ ok: true; profile: Profile } | Fail> {
    const r = await request("PUT", "/profile", "profile", { markdown, version });
    return r.ok ? { ok: true, profile: mapProfile((await r.res.json()) as ApiProfile) } : r;
  },
  /** Accept returns the new profile; reject just dismisses the suggestion. */
  async decideProfileProposal(id: string, decision: "accept" | "reject"): Promise<{ ok: true; profile: Profile | null } | Fail> {
    const base = `/profile/proposals/${encodeURIComponent(id)}`;
    if (decision === "reject") {
      const r = await request("POST", `${base}/dismiss`, "proposal");
      return r.ok ? { ok: true, profile: null } : r;
    }
    const r = await request("POST", `${base}/apply`, "proposal");
    return r.ok ? { ok: true, profile: mapProfile((await r.res.json()) as ApiProfile) } : r;
  },
  decideApproval: (_id: string, _decision: "approve" | "deny", _alwaysAllow = false) => delay(500),
  saveNudgePrefs: (_prefs: NudgePrefs) => delay(),
  /** BYOK: the API validates the key with the provider, then stores it encrypted. */
  async setProviderKey(providerId: string, key: string): Promise<Result> {
    try {
      const res = await fetch(`/api/settings/providers/${encodeURIComponent(providerId)}`, {
        method: "PUT",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ api_key: key }),
      });
      if (res.ok) return { ok: true };
      const code = await errorCode(res);
      if (code && KEY_ERRORS[code]) return { ok: false, error: KEY_ERRORS[code] };
      if (res.status === 429) return { ok: false, error: "Too many attempts. Wait a minute and try again." };
      return { ok: false, error: KEY_ERRORS.validation_failed };
    } catch {
      return { ok: false, error: "Couldn't reach BudByte. Check your connection and try again." };
    }
  },
  async removeProviderKey(providerId: string): Promise<Result> {
    try {
      const res = await fetch(`/api/settings/providers/${encodeURIComponent(providerId)}`, { method: "DELETE" });
      return res.ok ? { ok: true } : { ok: false, error: "Couldn't remove the key." };
    } catch {
      return { ok: false, error: "Couldn't reach BudByte." };
    }
  },
  async logout(): Promise<Result> {
    try {
      const res = await fetch("/api/auth/logout", { method: "POST" });
      // 401 = already signed out; either way the visitor ends up at sign-in.
      return res.ok || res.status === 401 ? { ok: true } : { ok: false, error: "Couldn't sign out." };
    } catch {
      return { ok: false, error: "Couldn't reach BudByte." };
    }
  },
  setDevicePaused: (_deviceId: string, _paused: boolean) => delay(),
  removeDevice: (_deviceId: string) => delay(),
  requestExport: () => delay(),
  deleteAccount: () => delay(800),
  /** Email magic link (feature-flagged off: NEXT_PUBLIC_EMAIL_LOGIN). Still preview-only. */
  requestSignInLink: (_email: string) => delay(900),
  /** End of onboarding: stores the nudge choices and marks the user as set up. */
  completeOnboarding: (_prefs: Pick<NudgePrefs, "tone" | "quietHours">) => delay(600),
};
