/**
 * Mutations, called from client components after an optimistic update.
 * Real (same-origin /api/* rewrite): provider keys and logout (chat: lib/chat-stream.ts,
 * sign-in: lib/telegram-login.ts). Everything else is preview: it resolves after a short
 * delay and changes nothing on a server.
 * Every function returns { ok } so callers can roll back on failure.
 */
import type { Commitment, CommitmentStatus, ISODate, NudgePrefs } from "./types";

export type Result = { ok: true } | { ok: false; error: string };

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

export const actions = {
  setCommitmentStatus: (_id: string, _status: CommitmentStatus) => delay(),
  rescheduleCommitment: (_id: string, _dueAt: ISODate | null) => delay(),
  /** Move on the board: new due date and/or status in one call. */
  updateCommitment: (_id: string, _patch: Pick<Commitment, "dueAt" | "status" | "completedAt">) => delay(),
  pinMemory: (_id: string, _pinned: boolean) => delay(),
  forgetMemory: (_id: string) => delay(),
  editMemory: (_id: string, _content: string) => delay(),
  saveProfile: (_markdown: string) => delay(),
  decideProfileProposal: (_id: string, _decision: "accept" | "reject") => delay(),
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
