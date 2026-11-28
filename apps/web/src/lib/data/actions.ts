/**
 * Mutations, called from client components after an optimistic update.
 * Preview mode: resolve after a short delay and change nothing on a server.
 * Phases 2-4: each becomes a fetch to /api/* (same-origin rewrite) with the same signature.
 * Every function returns { ok } so callers can roll back on failure.
 */
import type { Commitment, CommitmentStatus, ISODate, NudgePrefs } from "./types";

export type Result = { ok: true } | { ok: false; error: string };

const delay = (ms = 350) => new Promise<Result>((r) => setTimeout(() => r({ ok: true }), ms));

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
  sendMessage: (_text: string) => delay(200),
  saveNudgePrefs: (_prefs: NudgePrefs) => delay(),
  /** BYOK. Phase 2: the server validates the key with the provider, then stores it encrypted. */
  setProviderKey: (_providerId: string, _key: string) => delay(700),
  removeProviderKey: (_providerId: string) => delay(),
  setDevicePaused: (_deviceId: string, _paused: boolean) => delay(),
  removeDevice: (_deviceId: string) => delay(),
  requestExport: () => delay(),
  deleteAccount: () => delay(800),
  /** Sign-in. Phase 2: Telegram Login widget callback, or a magic-link email sent by the api. */
  signInWithTelegram: () => delay(1400),
  requestSignInLink: (_email: string) => delay(900),
  /** End of onboarding: stores the nudge choices and marks the user as set up. */
  completeOnboarding: (_prefs: Pick<NudgePrefs, "tone" | "quietHours">) => delay(600),
};
