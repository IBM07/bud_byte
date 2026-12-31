/**
 * Mutations, called from client components after an optimistic update.
 * Everything goes to the API through the same-origin /api/* rewrite (chat: lib/chat-stream.ts, sign-in:
 * lib/telegram-login.ts), except email sign-in: that is a preview, resolves after a short delay and
 * changes nothing on a server.
 * Every function returns { ok } so callers can roll back on failure.
 */
import type { components } from "@budbyte/api-client";

import { changesBetween, type Editable } from "../todos";
import { memoryError, type Subject } from "./errors";
import {
  type ApiApproval,
  type ApiCommitment,
  type ApiDevice,
  type ApiMemory,
  type ApiNudgePrefs,
  type ApiProfile,
  applyEdits,
  mapApproval,
  mapCommitment,
  mapDevice,
  mapMemory,
  mapNudgePrefs,
  mapProfile,
  toApiNudgePrefs,
} from "./map";
import type { Approval, Commitment, Device, Memory, MemoryKind, NudgePrefs, Profile } from "./types";

export type Result = { ok: true } | { ok: false; error: string };
type Fail = { ok: false; error: string; gone?: boolean };
type ApiPatched = components["schemas"]["CommitmentPatched"];
type ApprovalResult = components["schemas"]["ApprovalResult"];
/**
 * `todo` is null when nothing needed saving. `following` is a repeating to-do's next one. A failure
 * after an earlier step went through carries that step's `todo`: that is what the server has now.
 */
export type SavedTodo = { ok: true; todo: Commitment | null; following: Commitment | null } | (Fail & { todo?: Commitment });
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

/** One JSON request to the API; a thrown network error becomes a friendly failure. */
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
    return { ok: false, error: memoryError(subject, res.status, await errorCode(res)), gone: res.status === 404 };
  } catch {
    return { ok: false, error: NO_NETWORK };
  }
}

const patchMemory = async (id: string, change: Record<string, unknown>): Promise<Result> => {
  const r = await request("PATCH", `/memories/${encodeURIComponent(id)}`, "memory", change);
  return r.ok ? { ok: true } : r;
};

export const actions = {
  /** Take a to-do from one state to another. `gone` means it no longer exists. */
  async saveCommitment(id: string, from: Editable, to: Editable): Promise<SavedTodo> {
    let saved: ApiPatched | null = null;
    for (const change of changesBetween(from, to)) {
      const r = await request("PATCH", `/commitments/${encodeURIComponent(id)}`, "todo", change);
      if (!r.ok) return saved ? { ...r, todo: mapCommitment(saved) } : r;
      saved = (await r.res.json()) as ApiPatched;
    }
    return { ok: true, todo: saved && mapCommitment(saved), following: saved?.following ? mapCommitment(saved.following) : null };
  },
  async addCommitment(todo: Pick<Editable, "title" | "dueAt" | "dueKind" | "recurrence"> & { context?: string | null }): Promise<{ ok: true; todo: Commitment } | Fail> {
    const r = await request("POST", "/commitments", "todo", {
      title: todo.title,
      due_at: todo.dueAt,
      due_kind: todo.dueKind,
      recurrence: todo.recurrence,
      context: todo.context ?? null,
    });
    return r.ok ? { ok: true, todo: mapCommitment((await r.res.json()) as ApiCommitment) } : r;
  },
  /** Hard delete. Already gone counts as done. */
  async removeCommitment(id: string): Promise<Result> {
    const r = await request("DELETE", `/commitments/${encodeURIComponent(id)}`, "todo");
    return r.ok || r.gone ? { ok: true } : r;
  },
  pinMemory: (id: string, pinned: boolean) => patchMemory(id, { pinned }),
  editMemory: (id: string, content: string) => patchMemory(id, { content }),
  /** Hard delete. A 404 means it is already gone, which is what the user wanted. */
  async forgetMemory(id: string, opts: { keepalive?: boolean } = {}): Promise<Result> {
    try {
      // keepalive lets the request finish while the page is closing (a delete held back for Undo);
      // with "later" the server does it after a reply that is still being written.
      const res = await fetch(`/api/memories/${encodeURIComponent(id)}${opts.keepalive ? "?later=true" : ""}`, { method: "DELETE", keepalive: opts.keepalive });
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
  /** The requests waiting right now. */
  async waitingApprovals(): Promise<{ ok: true; approvals: Approval[] } | Fail> {
    const r = await request("GET", "/approvals", "approval");
    return r.ok ? { ok: true, approvals: ((await r.res.json()) as ApiApproval[]).map(mapApproval) } : r;
  },
  /** `status` says what became of it: someone may have answered on Telegram first, or the PC went offline. */
  async decideApproval(id: string, approve: boolean, always: boolean): Promise<({ ok: true } & ApprovalResult) | Fail> {
    const r = await request("POST", `/approvals/${encodeURIComponent(id)}`, "approval", { approve, always });
    return r.ok ? { ok: true, ...((await r.res.json()) as ApprovalResult) } : r;
  },
  /**
   * Save what changed between `from` and `to` on top of the settings as they are now: a pause or tone
   * set on Telegram meanwhile must survive. Returns what was saved.
   */
  async saveNudgePrefs(from: NudgePrefs, to: NudgePrefs): Promise<{ ok: true; prefs: NudgePrefs } | Fail> {
    const now = await request("GET", "/settings/nudges", "nudges");
    if (!now.ok) return now;
    const prefs = applyEdits(from, to, mapNudgePrefs((await now.res.json()) as ApiNudgePrefs));
    const r = await request("PUT", "/settings/nudges", "nudges", toApiNudgePrefs(prefs));
    return r.ok ? { ok: true, prefs } : r;
  },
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
  /** All the user's data as a zip, ready to save. */
  async exportData(): Promise<{ ok: true; file: Blob; name: string } | { ok: false; error: string }> {
    try {
      const res = await fetch("/api/me/export", { cache: "no-store" });
      if (res.status === 429) return { ok: false, error: "You've downloaded it a few times already. Try again in an hour." };
      if (!res.ok) return { ok: false, error: "Something went wrong on our side. Try again in a moment." };
      const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1];
      return { ok: true, file: await res.blob(), name: name ?? "budbyte-export.zip" };
    } catch {
      return { ok: false, error: NO_NETWORK };
    }
  },
  /**
   * Erases the account for good. The phrase is checked on the server too. `unsure` means the answer
   * got lost, so it may have worked: pass it back as `again`, and "not signed in" then means it did.
   */
  async deleteAccount(phrase: string, again = false): Promise<{ ok: true } | { ok: false; error: string; unsure?: boolean }> {
    try {
      const res = await fetch("/api/me/delete", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ phrase }),
      });
      if (res.ok || (res.status === 401 && again)) return { ok: true };
      if (res.status === 401) return { ok: false, error: "Your session ended, so nothing was deleted. Sign in again first." };
      if (res.status === 409) return { ok: false, error: "BudByte is still answering you, so nothing was deleted. Try again in a moment." };
      if (res.status === 429) return { ok: false, error: "Too many tries. Wait a few minutes and try again." };
      return { ok: false, error: "The delete didn't finish. Try again in a moment.", unsure: res.status >= 500 };
    } catch {
      return { ok: false, error: NO_NETWORK, unsure: true };
    }
  },
  async setDevicePaused(id: string, paused: boolean): Promise<{ ok: true; device: Device } | Fail> {
    const r = await request("PATCH", `/devices/${encodeURIComponent(id)}`, "device", { paused });
    return r.ok ? { ok: true, device: mapDevice((await r.res.json()) as ApiDevice) } : r;
  },
  /** Already gone counts as done. */
  async removeDevice(id: string): Promise<Result> {
    const r = await request("DELETE", `/devices/${encodeURIComponent(id)}`, "device");
    return r.ok || r.gone ? { ok: true } : r;
  },
  /** Take back every "Always allow" on this PC. */
  async askEveryTime(id: string): Promise<Result> {
    const r = await request("DELETE", `/devices/${encodeURIComponent(id)}/always`, "device");
    return r.ok ? { ok: true } : r;
  },
  /** First half of pairing: the code names a PC, which shows one of `options`. */
  async claimPairing(code: string): Promise<{ ok: true; name: string; options: string[] } | Fail> {
    const r = await request("POST", "/devices/pair", "pairing", { code });
    return r.ok ? { ok: true, ...((await r.res.json()) as components["schemas"]["PairClaimed"]) } : r;
  },
  /** Second half. There is one try: a wrong number uses up the code. */
  async confirmPairing(code: string, number: string): Promise<{ ok: true; device: Device } | Fail> {
    const r = await request("POST", "/devices/pair/confirm", "pairing", { code, number });
    return r.ok ? { ok: true, device: mapDevice((await r.res.json()) as ApiDevice) } : r;
  },
  /** Email magic link (feature-flagged off: NEXT_PUBLIC_EMAIL_LOGIN). Still preview-only. */
  requestSignInLink: (_email: string) => delay(900),
};
