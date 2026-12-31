import { randomUUID } from "node:crypto";

import { expect, test as base } from "@playwright/test";

const MOCK_API_PORT = Number(process.env.MOCK_API_PORT ?? 8765);

export interface MockMessage {
  id: string;
  role: "user" | "buddy";
  text: string;
  at: string;
  channel: string;
  actions?: { type: "forget"; memory_id: string; label: string; done?: boolean }[];
}

export interface MockEpisode {
  id: string;
  title: string;
  summary: string | null;
  open_threads: string[];
  started_at: string | null;
  ended_at: string;
  channels: string[];
}

export interface MockApproval {
  id: string;
  summary?: string;
  detail?: string;
  tier?: number;
  device?: string;
  reason?: string;
  expires_at?: string;
}

export interface MockControls {
  /** Session token of this test; the mock API keeps its state (keys, usage, chat) per token. */
  token: string;
  /** Change this session's mock state, e.g. { tier: "small" }. */
  set(patch: {
    tier?: "full" | "small" | "no_llm" | "queued";
    creditsUsed?: number;
    creditsLimit?: number;
    messages?: MockMessage[];
    /** Added after the messages already there, like a turn arriving from Telegram. */
    append?: MockMessage[];
    /** The server's timestamps run this far off the browser's clock. */
    clockSkewMs?: number;
    /** The "where was I" card as the API returns it (snake_case), or null for none. */
    episode?: MockEpisode | null;
    /** A pending profile suggestion, or null for none. */
    proposal?: { id?: string; reason: string; after: string } | null;
    /** The profile changes "somewhere else": its version goes up by one, so the next save conflicts. */
    bumpProfileVersion?: boolean;
    /** The name GET /me returns; "" for an account without one. */
    displayName?: string;
    /** Memory ids left out of the list but still found by search (a memory past the list limit). */
    hiddenFromList?: string[];
    /** Replace the seeded memories (API shape). */
    memories?: unknown[];
    /** Saved or added "somewhere else", such as on Telegram. Unnamed fields get a default. */
    addMemories?: { id: string; content: string }[];
    addCommitments?: { id: string; title: string; due_at?: string; due_kind?: string }[];
    /** Every memory and profile change answers 500. */
    failMemoryWrites?: boolean;
    /** GET /memories returns at most this many items per page (with next_cursor), whatever limit asks. */
    memoryPageCap?: number;
    /** GET /episodes/latest answers 503. */
    episodesError?: boolean;
    timezoneConfirmed?: boolean;
    /** Replace the seeded to-dos or activity (API shape). */
    commitments?: unknown[];
    activity?: unknown[];
    /** Every to-do and nudge settings change answers 500. */
    failTodoWrites?: boolean;
    /** The PCs, in the API's shape. */
    devices?: unknown[];
    /** Requests waiting for an answer. Unnamed fields get a default. */
    approvals?: MockApproval[];
    /** Asked for "somewhere else", such as on Telegram. */
    addApprovals?: MockApproval[];
    /** Request ids answered elsewhere. */
    answered?: string[];
    /** false: the account may not control a PC. */
    pcControl?: boolean;
    /** Every change to a PC or a request answers 500. */
    failPcWrites?: boolean;
    failExport?: boolean;
    busyDelete?: boolean;
    /** The nudge settings, in the API's shape. */
    nudges?: unknown;
  }): Promise<void>;
  /** What GET /me returns for this session right now. */
  me(): Promise<{ timezone: string }>;
}

/**
 * Every test gets its own signed-in session on the mock API, so parallel tests never share state.
 * Import `test` and `expect` from here, not from @playwright/test. Use `test.use({ signedIn: false })`
 * for flows that start signed out and `onboarded: false` for a first sign-in.
 */
export const test = base.extend<{ signedIn: boolean; onboarded: boolean; mock: MockControls }>({
  signedIn: [true, { option: true }],
  onboarded: [true, { option: true }],

  mock: async ({}, provide) => {
    const token = `e2e-${randomUUID()}`;
    await provide({
      token,
      async set(patch) {
        const res = await fetch(`http://localhost:${MOCK_API_PORT}/__mock/state`, {
          method: "POST",
          headers: { "content-type": "application/json", "x-mock-session": token },
          body: JSON.stringify(patch),
        });
        if (!res.ok) throw new Error(`mock state update failed: ${res.status}`);
      },
      async me() {
        const res = await fetch(`http://localhost:${MOCK_API_PORT}/me`, { headers: { "x-mock-session": token } });
        if (!res.ok) throw new Error(`mock /me failed: ${res.status}`);
        return (await res.json()) as { timezone: string };
      },
    });
  },

  // Loading a page also waits until it is ready to be used:
  // - Streamed content sits in the page twice for a moment: a hidden copy, until React moves it into
  //   place. A text locator would match both.
  // - A click or a typed letter before React is attached to an element is lost.
  // - While the page fades in (a view transition), Chrome gives every press to <html>, whatever the CSS says.
  page: async ({ page }, provide) => {
    const settled = () =>
      // Checked once per frame. Not an async function: its promise would count as "yes" at once.
      page.waitForFunction(() => {
        const seen = window as { __readyFrames?: number };
        const controls = document.querySelectorAll("button, a[href], input, textarea, select, [role=tab]");
        const ready =
          !(document as { activeViewTransition?: unknown }).activeViewTransition &&
          !document.querySelector('[hidden][id^="S:"]') &&
          [...controls].every((el) => Object.keys(el).some((key) => key.startsWith("__reactFiber$")));
        // Three frames in a row: effects (window listeners, for one) run just after React attached.
        seen.__readyFrames = ready ? (seen.__readyFrames ?? 0) + 1 : 0;
        return seen.__readyFrames >= 3;
      });
    const goto = page.goto.bind(page);
    const reload = page.reload.bind(page);
    page.goto = async (url, options) => {
      const res = await goto(url, options);
      if (!options?.waitUntil) await settled();
      return res;
    };
    page.reload = async (options) => {
      const res = await reload(options);
      await settled();
      return res;
    };
    await provide(page);
  },

  context: async ({ context, signedIn, onboarded, mock, baseURL }, provide) => {
    // Onboarding is remembered per browser; most tests are about someone who already finished it.
    if (onboarded) {
      await context.addInitScript(() => {
        try {
          window.localStorage.setItem("bb_onboarded", "1");
        } catch {
          // ignore
        }
      });
    }
    if (signedIn && baseURL) {
      await context.addCookies([{ name: "bb_session", value: mock.token, url: baseURL, httpOnly: true, sameSite: "Lax" }]);
    }
    await provide(context);
  },
});

export { expect };
