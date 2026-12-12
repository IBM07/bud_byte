/** Client helpers for the Telegram deep-link sign-in (docs/auth/telegram-login.md). */
// TODO(gen): replace with @budbyte/api-client types once the client is regenerated.
import type { Me } from "@/lib/data/types";

export interface LoginStart {
  code: string;
  deep_link: string;
  expires_at: string;
  /** Shown on this page; the user taps the same number in Telegram. */
  match_number: string;
}

export type LoginStatus = { status: "pending" | "expired" | "conflict" | "denied" } | { status: "done"; user?: Me };

export class RateLimited extends Error {}

export async function startTelegramLogin(signal?: AbortSignal): Promise<LoginStart> {
  const res = await fetch("/api/auth/telegram/start", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ link: false }),
    signal,
  });
  if (res.status === 429) throw new RateLimited();
  if (!res.ok) throw new Error(`start failed: ${res.status}`);
  return (await res.json()) as LoginStart;
}

export async function pollTelegramLogin(code: string, signal?: AbortSignal): Promise<LoginStatus> {
  const res = await fetch("/api/auth/telegram/status", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ code }),
    cache: "no-store",
    signal,
  });
  if (res.status === 429) throw new RateLimited();
  if (!res.ok) throw new Error(`status failed: ${res.status}`);
  return (await res.json()) as LoginStatus;
}

const ONBOARDED_KEY = "bb_onboarded";
const BOT_KEY = "bb_bot";

/** Onboarding choices are not stored server-side yet, so "first sign-in" is remembered per browser. */
export function hasOnboarded(): boolean {
  try {
    return window.localStorage.getItem(ONBOARDED_KEY) === "1";
  } catch {
    return false;
  }
}

export function markOnboarded() {
  try {
    window.localStorage.setItem(ONBOARDED_KEY, "1");
  } catch {
    // Private mode: the user just sees onboarding again next time.
  }
}

/** The bot's username is only known from the login deep link; remember it for the onboarding step. */
export function rememberBot(deepLink: string) {
  const m = /^https:\/\/t\.me\/([A-Za-z0-9_]+)/.exec(deepLink);
  if (!m) return;
  try {
    window.localStorage.setItem(BOT_KEY, m[1]);
  } catch {
    // Not critical.
  }
}

export function rememberedBot(): string | null {
  try {
    return window.localStorage.getItem(BOT_KEY);
  } catch {
    return null;
  }
}

/** Only same-site paths: never follow `?next=` to another origin. */
export function safeNext(raw: string | null): string | null {
  if (!raw || !raw.startsWith("/")) return null;
  // Browsers drop tabs and newlines and read "\\" as "/", so ask the URL parser where this leads.
  const base = "https://budbyte.invalid";
  let url: URL;
  try {
    url = new URL(raw, base);
  } catch {
    return null;
  }
  if (url.origin !== base || url.pathname.startsWith("//") || url.pathname.startsWith("/sign-in")) return null;
  return url.pathname + url.search + url.hash;
}
