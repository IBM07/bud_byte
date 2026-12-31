// Stateful stand-in for the BudByte API so the web e2e suite runs without Python.
// Mirrors the Phase 2 contract (.scratch/phase-2-auth-gateway-chat/spec.md): Telegram login codes,
// session cookie, /me, provider keys (BYOK), usage, and chat with an SSE stream.
//
// State is per session so parallel tests never see each other's data. Tests create a session by
// sending a cookie `bb_session=e2e-<anything>` (see e2e/fixtures.ts); real sign-in flows create `mock-*` ones.
//
// Test controls (not part of the real API):
//   POST /__mock/state  with header x-mock-session: JSON {tier, creditsUsed, creditsLimit, messages, append}
//                       (append: messages added after the existing ones, like a turn from Telegram)
//   cookie mock_login=expired|conflict|fast-expiry|hold   changes how the next login code resolves
//   chat text "!error:<busy|quota|providers_down|internal>" answers with an SSE error event
//   chat text "!drop" ends the stream without a done event
//   chat text "!lost" saves the message, then ends the stream before the first token
//   chat text "!signout-drop" saves the message, ends the session, then ends the stream
//   chat text "!saved-error:<code>" saves the message, then answers with an SSE error event
//   chat text "!cut" streams one token, then ends the stream; the server still saves the full reply
//   state clockSkewMs: the server's timestamps run this far off the browser's clock
//   state episode: the "where was I" card (or null), as GET /episodes/latest returns it
//   state proposal: the pending profile proposal {id, reason, after} (or null)
//   state bumpProfileVersion: true  the profile changes "somewhere else" (version + 1), so the next save conflicts
//   state displayName: the name GET /me returns (default Sam); state hiddenFromList: memory ids left out of GET /memories
//   state memoryPageCap: N  GET /memories returns at most N items per page (with next_cursor), whatever limit asks
//   state episodesError: true  GET /episodes/latest answers 503
//   state failMemoryWrites: true  every memory/profile mutation answers 500
//   state memories / profile: replace the seeded ones (snake_case, as the API returns them)
//   state commitments / activity: replace the seeded ones (snake_case, as the API returns them)
//   state failTodoWrites: true  every to-do and nudge settings change answers 500
//   state devices / approvals: replace the seeded PCs and requests (snake_case, as the API returns them)
//   state addApprovals: requests asked for "somewhere else", such as on Telegram
//   state answered: request ids answered elsewhere (they leave the list; answering one says "already")
//   state pcControl: false  the account may not control a PC: every PC route answers 403
//   state failPcWrites: true  every change to a PC or a request answers 500
//   pairing: the code ABCD-EFGH belongs to "Studio PC" and its number is 47
//   chat text "remind me to <x>" adds a to-do under the reply; "I'll <x>" adds one shortly after the reply
//   chat text "export my data" answers with an "open" action to Settings, Your data
//   chat text "remember <x>" saves a memory and answers with a "forget" action under the reply
import crypto from "node:crypto";
import http from "node:http";

const port = Number(process.env.MOCK_API_PORT ?? 8765);
// Comma separated when several copies of the web app share this mock.
const WEB_ORIGINS = (process.env.MOCK_WEB_ORIGIN ?? `http://localhost:${process.env.WEB_PORT ?? 3100}`).split(",");
const TOKEN_DELAY_MS = Number(process.env.MOCK_TOKEN_DELAY_MS ?? 80);

/** @type {Map<string, ReturnType<typeof newState>>} */
const sessions = new Map();
/** @type {Map<string, { polls: number; mode: string; expiresAt: number }>} */
const codes = new Map();

const PROVIDERS = [
  { id: "groq", label: "Groq", shared_available: true },
  { id: "gemini", label: "Google Gemini", shared_available: true },
  { id: "mistral", label: "Mistral", shared_available: true },
  { id: "openrouter", label: "OpenRouter (free models)", shared_available: true },
  { id: "nvidia", label: "NVIDIA NIM", shared_available: false },
];

const ME = {
  id: "u_mock",
  display_name: "Sam",
  timezone: "Europe/London",
  timezone_confirmed: true,
  is_admin: false,
  identities: [{ kind: "telegram", username: "sam_mock" }],
};

const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

// Same content as lib/data/seed.ts (the preview data), in the API's snake_case shape.
function seedMemories(now) {
  const at = (ms) => new Date(now + ms).toISOString();
  const m = (n, kind, content, source, trust, strength, pinned, created, recalled) => ({
    id: `mem-${n}`,
    kind,
    content,
    source,
    trust,
    strength,
    pinned,
    created_at: at(created),
    last_recalled_at: recalled === null ? null : at(recalled),
  });
  return [
    m(1, "person", "Sam's birthday is on 3 December. They like single-origin coffee.", "telegram", "trusted", 0.95, true, -12 * DAY, -2 * HOUR),
    m(2, "preference", "You focus best between 10:00 and 13:00. Nudges outside that window can wait.", "web", "trusted", 0.88, true, -30 * DAY, -1 * DAY),
    m(3, "fact", "Your passport expires in March 2027. Renewal takes about 6 weeks.", "telegram", "trusted", 0.72, false, -20 * DAY, null),
    m(4, "routine", "Rent goes out on the 1st. You pay it from the HDFC account.", "telegram", "trusted", 0.81, false, -45 * DAY, -16 * DAY),
    m(5, "place", "The good printer is on the 2nd floor, next to the kitchen.", "desktop", "trusted", 0.41, false, -60 * DAY, null),
    m(6, "fact", "The BudByte repo lives at github.com/IBM07/bud_byte.", "web", "trusted", 0.66, false, -3 * DAY, -3 * HOUR),
    m(7, "preference", "You prefer voice notes over long texts when you're walking.", "telegram", "trusted", 0.58, false, -9 * DAY, null),
    m(8, "fact", "A forwarded article said standing desks double productivity.", "telegram", "untrusted", 0.22, false, -25 * DAY, null),
    m(9, "person", "Priya from design reviews the landing page copy. Send drafts on Thursdays.", "web", "trusted", 0.77, false, -1 * DAY, null),
  ];
}

/** The moment a clock in `timeZone` shows this time, `days` from today. */
function localTime(now, timeZone, days, clock) {
  const day = new Date(Date.parse(`${new Intl.DateTimeFormat("en-CA", { timeZone }).format(now)}T00:00:00Z`) + days * DAY).toISOString().slice(0, 10);
  const wall = Date.parse(`${day}T${clock}:00Z`);
  const shown = (ms) => Date.parse(`${new Intl.DateTimeFormat("sv-SE", { timeZone, dateStyle: "short", timeStyle: "medium" }).format(ms).replace(" ", "T")}Z`);
  return new Date(wall + (wall - shown(wall))).toISOString();
}

function commitment(id, title, patch = {}) {
  return {
    id,
    title,
    context: null,
    due_at: null,
    due_kind: "none",
    status: "open",
    snoozed_until: null,
    recurrence: null,
    source_channel: "telegram",
    quote: null,
    created_at: new Date().toISOString(),
    completed_at: null,
    ...patch,
  };
}

function seedCommitments(now) {
  const at = (ms) => new Date(now + ms).toISOString();
  const local = (days, clock) => localTime(now, ME.timezone, days, clock);
  const date = (days) => ({ due_at: local(days, "00:00"), due_kind: "date" });
  const timed = (days, clock) => ({ due_at: local(days, clock), due_kind: "datetime" });
  return [
    commitment("c1", "Call Sam about the weekend", { context: "for Sam", ...timed(0, "23:58"), quote: "remind me to call Sam this evening about the weekend" }),
    commitment("c2", "Send landing page draft to Priya", { context: "work", ...date(0), source_channel: "web" }),
    commitment("c3", "Take the blue jacket to the dry cleaner", { ...date(-1), quote: "jacket to dry cleaner before lunch" }),
    commitment("c4", "Book passport renewal appointment", { context: "travel", ...timed(3, "11:00") }),
    commitment("c5", "Buy coffee beans for Sam's birthday", { context: "for Sam", source_channel: "web" }),
    commitment("c6", "Reply to the CodeRabbit review comments", { ...timed(0, "09:00"), status: "snoozed", snoozed_until: local(1, "10:00") }),
    commitment("c7", "Pay electricity bill", { context: "home", ...date(-1), status: "done", completed_at: at(-30 * HOUR) }),
    commitment("c8", "Water the plants", { ...date(0), recurrence: { freq: "daily", days: null, day_of_month: null, time: null } }),
  ];
}

function seedActivity(now) {
  const entry = (id, ms, title, channel, outcome = null) => ({ id, at: new Date(now + ms).toISOString(), kind: "nudge", title, detail: null, channel, outcome });
  return [
    entry("e1", -1000, "Call Sam about the weekend", "telegram"),
    entry("e2", -26 * HOUR, "Daily check-in", "telegram"),
    entry("e3", -27 * HOUR, "Pay electricity bill", "telegram", "done"),
    entry("e4", -50 * HOUR, "Stretch break", "web", "snoozed"),
  ];
}

const NUDGES = {
  quiet_start: "22:30",
  quiet_end: "08:00",
  tone: "gentle",
  channel: "telegram",
  max_per_day: 8,
  checkin_enabled: true,
  checkin_time: "08:30",
  paused_until: null,
};

const PROFILE_V1 = [
  "## About you",
  "- Name: Sam",
  "- Best focus: 10:00 to 13:00",
  "",
  "## People",
  "- Priya: design. Reviews landing page copy.",
  "",
  "## How to nudge you",
  "- Gentle tone. Nothing after 22:30.",
].join("\n");

function seedProfile(now) {
  const at = (ms) => new Date(now + ms).toISOString();
  return {
    markdown: PROFILE_V1,
    version: 2,
    updated_at: at(-1 * DAY),
    proposal: {
      id: "pp1",
      reason: "You told me Priya wants drafts on Thursdays, and you've snoozed the last three evening nudges.",
      before: PROFILE_V1,
      after: PROFILE_V1.replace("Reviews landing page copy.", "Reviews landing page copy. Send drafts on Thursdays.").replace("Nothing after 22:30", "Nothing after 21:00"),
      created_at: at(-40 * MIN),
    },
    revisions: [
      { id: "pr1", author: "you", status: "applied", reason: "", before: "", after: PROFILE_V1, created_at: at(-14 * DAY), decided_at: at(-14 * DAY) },
    ],
  };
}

function seedEpisode(now) {
  const at = (ms) => new Date(now + ms).toISOString();
  return {
    id: "ep1",
    title: "Landing page copy",
    summary: "You were rewriting the hero headline for the landing page and comparing two versions. You'd settled on the shorter one but hadn't sent it to Priya.",
    open_threads: ["Send the shorter headline to Priya", "Decide on the CTA wording"],
    started_at: at(-3 * HOUR - 40 * MIN),
    ended_at: at(-2 * HOUR - 55 * MIN),
    channels: ["web"],
  };
}

// A tiny stand-in for meaning search: words that point at another word in a memory.
const SYNONYMS = {
  landlord: ["rent"],
  payment: ["pay", "rent"],
  paying: ["pay", "rent"],
  passport: ["passport"],
  coffee: ["coffee"],
  gift: ["birthday", "coffee"],
  design: ["priya"],
};

function searchMemories(list, q, k) {
  const words = q.toLowerCase().split(/\W+/).filter(Boolean);
  const terms = new Set(words.flatMap((w) => [w, ...(SYNONYMS[w] ?? [])]));
  return list
    .map((m) => ({ m, score: [...terms].filter((t) => m.content.toLowerCase().includes(t)).length }))
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, k)
    .map(({ m, score }) => ({ ...m, score: Math.min(1, score / 3) }));
}

function seedDevices(now) {
  const at = (offset) => new Date(now + offset).toISOString();
  return [
    { id: "d1", name: "Desk PC", status: "online", last_seen_at: at(-MIN), paired_at: at(-14 * DAY), always: ["lock", "open Spotify"] },
    { id: "d2", name: "Laptop", status: "offline", last_seen_at: at(-2 * DAY), paired_at: at(-40 * DAY), always: [] },
  ];
}

function approval(a) {
  const now = Date.now();
  return {
    summary: "Lock Desk PC",
    detail: "Windows lock screen",
    tier: 1,
    device: "Desk PC",
    reason: "You asked on Telegram",
    requested_at: new Date(now).toISOString(),
    expires_at: new Date(now + 10 * MIN).toISOString(),
    ...a,
  };
}

function newState() {
  const now = Date.now();
  return {
    memories: seedMemories(now),
    profile: seedProfile(now),
    episode: seedEpisode(now),
    commitments: seedCommitments(now),
    activity: seedActivity(now),
    nudges: { ...NUDGES },
    devices: seedDevices(now),
    approvals: [],
    answered: [],
    pcControl: true,
    failPcWrites: false,
    pairing: null, // the claimed code
    failTodoWrites: false,
    nextId: 100,
    failMemoryWrites: false,
    timezone: ME.timezone,
    keys: new Map(), // provider id -> last4
    tier: "full",
    creditsUsed: 37,
    creditsLimit: 120,
    messages: [
      { id: "m1", role: "user", text: "when is Sam's birthday again?", at: new Date(now - 7_200_000).toISOString(), channel: "telegram" },
      {
        id: "m2",
        role: "buddy",
        text: "3 December. Want me to remind you a week before?",
        at: new Date(now - 7_195_000).toISOString(),
        channel: "telegram",
      },
    ],
  };
}

function cookies(req) {
  const out = {};
  for (const part of (req.headers.cookie ?? "").split(";")) {
    const i = part.indexOf("=");
    if (i > 0) out[part.slice(0, i).trim()] = part.slice(i + 1).trim();
  }
  return out;
}

function sessionFor(req) {
  const token = req.headers["x-mock-session"] ?? cookies(req).bb_session;
  if (typeof token !== "string" || !token) return null;
  if (!sessions.has(token) && token.startsWith("e2e-")) sessions.set(token, newState());
  return sessions.get(token) ?? null;
}

function send(res, code, body, headers = {}) {
  if (body === undefined) {
    res.writeHead(code, headers);
    res.end();
    return;
  }
  res.writeHead(code, { "content-type": "application/json", ...headers });
  res.end(JSON.stringify(body));
}

async function readJson(req) {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
  } catch {
    return {};
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const sse = (res, event, data) => res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);

const todoActions = (state, ids = []) =>
  state.commitments
    .filter((c) => ids.includes(c.id) && c.status !== "done")
    .map((c) => ({ type: "todo", commitment_id: c.id, label: c.title, due_at: c.due_at, due_kind: c.due_kind }));

async function chat(req, res, state) {
  const { text = "" } = await readJson(req);
  if (typeof text !== "string" || text.length < 1 || text.length > 4000) return send(res, 422, { detail: "invalid text" });
  res.writeHead(200, {
    "content-type": "text/event-stream; charset=utf-8",
    "cache-control": "no-cache, no-transform",
    connection: "keep-alive",
    "x-accel-buffering": "no",
  });
  res.flushHeaders();

  const forced = /^!error:(\w+)/.exec(text);
  if (forced) {
    await sleep(TOKEN_DELAY_MS);
    sse(res, "error", { code: forced[1], message: `mock ${forced[1]}` });
    return res.end();
  }
  if (text.startsWith("!drop")) {
    await sleep(TOKEN_DELAY_MS);
    return res.end();
  }

  const now = Date.now();
  // The server's clock, which a test can set off from the browser's.
  const serverAt = () => new Date(Date.now() + (state.clockSkewMs ?? 0)).toISOString();
  state.messages.push({ id: `u${now}`, role: "user", text, at: serverAt(), channel: "web" });
  if (text.startsWith("!lost")) {
    // The server got the message, then the connection dropped before the first token.
    await sleep(TOKEN_DELAY_MS);
    return res.end();
  }
  if (text.startsWith("!signout-drop")) {
    // The session ends while the message is in flight, then the connection drops.
    state.revoked = true; // not deleted: test sessions (e2e-*) would be recreated on the next request
    await sleep(TOKEN_DELAY_MS);
    return res.end();
  }
  const savedError = /^!saved-error:(\w+)/.exec(text);
  if (savedError) {
    // The message was saved, then the turn failed before the first token.
    await sleep(TOKEN_DELAY_MS);
    sse(res, "error", { code: savedError[1], message: `mock ${savedError[1]}` });
    return res.end();
  }
  const tokens =
    state.tier === "no_llm"
      ? ["I'm on a tight budget right now, so I can't think deeply until tomorrow. I still logged your message."]
      : ["Got it. ", "I'll keep ", "that in ", "mind."];
  const cut = text.startsWith("!cut");
  let reply = "";
  for (const [i, t] of tokens.entries()) {
    await sleep(TOKEN_DELAY_MS);
    reply += t;
    if (!cut || i === 0) sse(res, "token", { text: t });
  }
  const id = `b${now}`;
  const todo = /remind me to (.+)/i.exec(text);
  const remember = /^remember (?:that )?(.+)/i.exec(text);
  const actions = [];
  if (/^export my data/i.test(text)) actions.push({ type: "open", page: "settings_data" });
  if (remember) {
    const memory = {
      id: `mem-${state.nextId++}`,
      kind: "fact",
      content: remember[1].replace(/\.$/, ""),
      source: "web",
      trust: "trusted",
      strength: 1,
      pinned: false,
      created_at: new Date().toISOString(),
      last_recalled_at: null,
    };
    state.memories.push(memory);
    actions.push({ type: "forget", memory_id: memory.id, label: memory.content });
  }
  const addTodo = (title) => {
    const row = commitment(`c${now}`, title.replace(/\.$/, ""), { source_channel: "web", quote: text });
    state.commitments.push(row);
    return row.id;
  };
  // Like the API: the history looks to-dos up as they are now, so a chip follows its to-do.
  let todoIds = todo ? [addTodo(todo[1])] : [];
  actions.push(...todoActions(state, todoIds));
  state.messages.push({ id, role: "buddy", text: reply, at: serverAt(), channel: "web", actions: actions.filter((a) => a.type !== "todo"), todoIds });
  if (cut) return res.end(); // the browser lost the stream after one token; the server finished the turn
  state.creditsUsed += 1;
  sse(res, "done", { message_id: id, tier: state.tier, chips: [], actions });
  const promise = /^I'll (.+)/.exec(text);
  if (promise) setTimeout(() => (state.messages.find((m) => m.id === id).todoIds = [addTodo(promise[1])]), 300);
  res.end();
}

function applyProfile(state, markdown, author, reason) {
  const now = new Date().toISOString();
  state.profile.revisions.unshift({
    id: `pr${state.nextId++}`,
    author,
    status: "applied",
    reason,
    before: state.profile.markdown,
    after: markdown,
    created_at: now,
    decided_at: now,
  });
  state.profile.markdown = markdown;
  state.profile.version += 1;
  state.profile.updated_at = now;
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url ?? "/", "http://mock");
  const path = url.pathname;
  const method = req.method ?? "GET";

  if (path === "/healthz") return send(res, 200, { status: "ok", version: "0.1.0-mock" });
  if (path === "/readyz") return send(res, 200, { status: "ok", checks: { database: "ok", redis: "ok" } });

  // Origin check, like the real API: state-changing requests with a session cookie must come from the web origin.
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && !path.startsWith("/__mock") && cookies(req).bb_session) {
    if (!WEB_ORIGINS.includes(req.headers.origin)) return send(res, 403, { error: "origin" });
  }

  if (path === "/__mock/state" && method === "POST") {
    const state = sessionFor(req);
    if (!state) return send(res, 401, { detail: "no session" });
    const { append, addMemories, addCommitments, addApprovals, proposal, bumpProfileVersion, ...patch } = await readJson(req);
    if (patch.approvals) patch.approvals = patch.approvals.map(approval);
    Object.assign(state, patch);
    state.approvals.push(...(addApprovals ?? []).map(approval));
    if (proposal !== undefined) {
      state.profile.proposal = proposal
        ? { id: proposal.id ?? "pp9", reason: proposal.reason, before: state.profile.markdown, after: proposal.after, created_at: new Date().toISOString() }
        : null;
    }
    if (bumpProfileVersion) {
      state.profile.version += 1;
      state.profile.markdown += "\n- Changed somewhere else.";
    }
    if (Array.isArray(append)) state.messages.push(...append);
    const base = { source: "telegram", trust: "trusted", strength: 0.7, pinned: false, created_at: new Date().toISOString(), last_recalled_at: null };
    for (const m of addMemories ?? []) state.memories.push({ ...base, kind: "fact", ...m });
    for (const c of addCommitments ?? []) state.commitments.push(commitment(c.id, c.title, c));
    return send(res, 204);
  }

  if (path === "/auth/telegram/start" && method === "POST") {
    const code = crypto.randomBytes(16).toString("base64url");
    const mode = cookies(req).mock_login ?? "ok";
    const ttl = mode === "fast-expiry" ? 3_000 : 600_000;
    codes.set(code, { polls: 0, mode, expiresAt: Date.now() + ttl });
    return send(res, 200, {
      code,
      deep_link: `https://telegram.me/budbyte_mock_bot?start=login_${code}`,
      expires_at: new Date(Date.now() + ttl).toISOString(),
      match_number: "47",
    });
  }

  if (path === "/auth/telegram/status" && method === "POST") {
    const { code = "" } = await readJson(req);
    const entry = codes.get(code);
    if (!entry || entry.expiresAt < Date.now()) return send(res, 200, { status: "expired" });
    entry.polls += 1;
    // The user "taps Start in Telegram" between the first and second poll.
    if (entry.polls < 2) return send(res, 200, { status: "pending" });
    if (entry.mode === "expired") return send(res, 200, { status: "expired" });
    if (entry.mode === "conflict") return send(res, 200, { status: "conflict" });
    if (entry.mode === "denied") return send(res, 200, { status: "denied" });
    if (entry.mode === "fast-expiry" || entry.mode === "hold") return send(res, 200, { status: "pending" });
    codes.delete(code);
    const token = `mock-${crypto.randomBytes(12).toString("base64url")}`;
    sessions.set(token, newState());
    return send(res, 200, { status: "done", user: ME }, { "set-cookie": `bb_session=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400` });
  }

  const state = sessionFor(req);
  if (!state || state.revoked) return send(res, 401, { detail: "Not authenticated" });

  if (path === "/me" && method === "GET") return send(res, 200, { ...ME, display_name: state.displayName ?? ME.display_name, timezone: state.timezone, timezone_confirmed: state.timezoneConfirmed ?? true });
  if (path === "/me" && method === "PATCH") {
    const { timezone } = await readJson(req);
    // Like the real API: only real IANA names are accepted.
    let valid = typeof timezone === "string" && timezone.length <= 64;
    try {
      if (valid) new Intl.DateTimeFormat("en", { timeZone: timezone });
    } catch {
      valid = false;
    }
    if (!valid) return send(res, 422, { detail: "unknown time zone" });
    state.timezone = timezone;
    state.timezoneConfirmed = true;
    return send(res, 200, { ...ME, timezone });
  }

  if (path === "/me/export" && method === "GET") {
    if (state.failExport) return send(res, 500, { error: "internal" });
    res.writeHead(200, { "content-type": "application/zip", "content-disposition": 'attachment; filename="budbyte-export-2026-12-29.zip"' });
    return res.end("PK mock");
  }
  if (path === "/me/delete" && method === "POST") {
    const { phrase = "" } = await readJson(req);
    if (phrase.trim().toLowerCase() !== "delete my account") return send(res, 422, { detail: "the phrase does not match" });
    if (state.busyDelete) return send(res, 409, { error: "busy" });
    sessions.delete(cookies(req).bb_session);
    return send(res, 204, undefined, { "set-cookie": "bb_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0" });
  }
  if (path === "/auth/logout" && method === "POST") {
    const token = cookies(req).bb_session;
    if (token) sessions.delete(token);
    return send(res, 204, undefined, { "set-cookie": "bb_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0" });
  }

  if (path === "/settings/providers" && method === "GET") {
    return send(
      res,
      200,
      PROVIDERS.map((p) => ({ ...p, byok: state.keys.has(p.id) ? { last4: state.keys.get(p.id) } : null })),
    );
  }

  const prov = /^\/settings\/providers\/([\w-]+)$/.exec(path);
  if (prov) {
    const id = prov[1];
    if (!PROVIDERS.some((p) => p.id === id)) return send(res, 404, { detail: "unknown provider" });
    if (method === "PUT") {
      const { api_key: key = "" } = await readJson(req);
      if (key.includes("unavailable")) return send(res, 422, { error: "provider_unavailable" });
      if (key.includes("flaky")) return send(res, 502, { error: "validation_failed" });
      if (key.includes("invalid")) return send(res, 422, { error: "invalid_key" });
      state.keys.set(id, String(key).slice(-4));
      return send(res, 204);
    }
    if (method === "DELETE") {
      state.keys.delete(id);
      return send(res, 204);
    }
  }

  if (path === "/usage/today" && method === "GET") {
    return send(res, 200, {
      tier: state.tier,
      credits_used: state.creditsUsed,
      credits_limit: state.creditsLimit,
      byok: state.keys.size > 0,
    });
  }

  // Memories, profile and episodes (Phase 3). Every mutation honours failMemoryWrites and the rate limit is not modelled.
  const isWrite = ["POST", "PUT", "PATCH", "DELETE"].includes(method);
  if (isWrite && state.failMemoryWrites && (path.startsWith("/memories") || path.startsWith("/profile"))) {
    return send(res, 500, { detail: "mock failure" });
  }
  const byRecent = (a, b) => b.created_at.localeCompare(a.created_at);

  if (path === "/memories" && method === "GET") {
    // Keyset paging like the API: the cursor is the offset into the newest-first list. state.memoryPageCap
    // shrinks the page so a test can exercise several pages without seeding 500+ memories.
    const limit = Math.min(Number(url.searchParams.get("limit") ?? 200), state.memoryPageCap ?? Infinity);
    const kind = url.searchParams.get("kind");
    const cursor = url.searchParams.get("cursor");
    const start = cursor === null ? 0 : Number(cursor);
    if (!Number.isInteger(start) || start < 0) return send(res, 422, { detail: "invalid cursor" });
    const all = state.memories.filter((m) => !kind || m.kind === kind).filter((m) => !(state.hiddenFromList ?? []).includes(m.id)).sort(byRecent);
    const items = all.slice(start, start + limit);
    return send(res, 200, { items, next_cursor: start + limit < all.length ? String(start + limit) : null });
  }
  if (path === "/memories/search" && method === "GET") {
    const q = url.searchParams.get("q") ?? "";
    if (q.length < 1 || q.length > 500) return send(res, 422, { detail: "invalid q" });
    return send(res, 200, searchMemories(state.memories, q, Number(url.searchParams.get("k") ?? 10)));
  }
  if (path === "/memories" && method === "POST") {
    const { content, kind } = await readJson(req);
    if (typeof content !== "string" || !content.trim() || content.length > 300) return send(res, 422, { detail: "invalid content" });
    const memory = {
      id: `mem-${state.nextId++}`,
      kind: kind ?? "fact",
      content: content.trim(),
      source: "web",
      trust: "trusted",
      strength: 0.7,
      pinned: false,
      created_at: new Date().toISOString(),
      last_recalled_at: null,
    };
    state.memories.push(memory);
    return send(res, 201, memory);
  }
  const mem = /^\/memories\/([\w-]+)$/.exec(path);
  if (mem) {
    const memory = state.memories.find((m) => m.id === mem[1]);
    if (!memory) return send(res, 404, { detail: "memory not found" });
    if (method === "PATCH") {
      const body = await readJson(req);
      if (typeof body.content === "string" && (!body.content.trim() || body.content.length > 300)) return send(res, 422, { detail: "invalid content" });
      if (!["content", "kind", "pinned"].some((key) => key in body)) return send(res, 422, { detail: "nothing to change" });
      for (const key of ["content", "kind", "pinned"]) if (key in body) memory[key] = key === "content" ? body[key].trim() : body[key];
      if (body.pinned) memory.strength = Math.max(memory.strength, 0.9);
      return send(res, 200, memory);
    }
    if (method === "DELETE") {
      state.memories = state.memories.filter((m) => m.id !== memory.id);
      return send(res, 204);
    }
  }

  // PCs and approvals (Phase 6).
  if (/^\/(devices|approvals)(\/|$)/.test(path)) {
    if (!state.pcControl) return send(res, 403, { detail: "PC control is not open for this account" });
    if (isWrite && state.failPcWrites) return send(res, 500, { detail: "mock failure" });
    const live = () => state.approvals.filter((a) => !state.answered.includes(a.id) && Date.parse(a.expires_at) > Date.now());
    if (path === "/approvals" && method === "GET") return send(res, 200, live());
    if (path === "/devices" && method === "GET") return send(res, 200, state.devices);
    if (path === "/devices/pair" && method === "POST") {
      const { code } = await readJson(req);
      if (code !== "ABCD-EFGH") return send(res, 404, { detail: "unknown or expired code" });
      state.pairing = code;
      return send(res, 200, { name: "Studio PC", options: ["12", "47", "83"] });
    }
    if (path === "/devices/pair/confirm" && method === "POST") {
      const { code, number } = await readJson(req);
      const right = state.pairing === code && number === "47";
      state.pairing = null; // one try, like the real one
      if (!right) return send(res, 409, { detail: "wrong number or expired code" });
      const at = new Date().toISOString();
      const row = { id: `d${state.nextId++}`, name: "Studio PC", status: "offline", last_seen_at: null, paired_at: at, always: [] };
      state.devices.push(row);
      return send(res, 200, row);
    }
    const [, kind, id, rest] = path.split("/");
    if (kind === "approvals" && method === "POST") {
      const asked = state.approvals.find((a) => a.id === id);
      if (!asked) return send(res, 404, { detail: "no such request" });
      const { approve } = await readJson(req);
      if (state.answered.includes(id)) return send(res, 200, { status: "already", message: "That was already answered." });
      if (Date.parse(asked.expires_at) <= Date.now()) return send(res, 200, { status: "expired", message: "That question has expired, so it didn't run." });
      const pc = state.devices.find((d) => d.name === asked.device);
      if (approve && pc?.status === "offline") {
        return send(res, 200, { status: "offline", message: `${pc.name} is offline, so I can't do that now. Nothing ran.` });
      }
      state.answered.push(id);
      return send(res, 200, approve ? { status: "approved", message: `OK: ${asked.summary}…` } : { status: "denied", message: "OK, I won't." });
    }
    const pc = state.devices.find((d) => d.id === id);
    if (!pc) return send(res, 404, { detail: "no such PC" });
    if (rest === "always" && method === "DELETE") {
      pc.always = [];
      return send(res, 204);
    }
    if (method === "PATCH") {
      pc.status = (await readJson(req)).paused ? "paused" : "online";
      return send(res, 200, pc);
    }
    if (method === "DELETE") {
      state.devices = state.devices.filter((d) => d !== pc);
      return send(res, 204);
    }
  }

  // To-dos, activity and nudge settings (Phase 4).
  if (isWrite && state.failTodoWrites && (path.startsWith("/commitments") || path === "/settings/nudges")) {
    return send(res, 500, { detail: "mock failure" });
  }
  if (path === "/settings/nudges" && method === "GET") return send(res, 200, state.nudges);
  if (path === "/settings/nudges" && method === "PUT") {
    state.nudges = { ...NUDGES, ...(await readJson(req)) };
    return send(res, 200, state.nudges);
  }
  if (path === "/activity" && method === "GET") return send(res, 200, { items: state.activity, next_cursor: null });
  if (path === "/commitments" && method === "GET") {
    const done = url.searchParams.get("status") === "done";
    return send(res, 200, { items: state.commitments.filter((c) => (c.status === "done") === done), next_cursor: null });
  }
  if (path === "/commitments" && method === "POST") {
    const body = await readJson(req);
    if (typeof body.title !== "string" || !body.title.trim()) return send(res, 422, { detail: "invalid title" });
    const row = commitment(`c${state.nextId++}`, body.title.trim(), { ...body, source_channel: "web" });
    state.commitments.push(row);
    return send(res, 201, row);
  }
  const com = /^\/commitments\/([\w-]+)$/.exec(path);
  if (com) {
    const row = state.commitments.find((c) => c.id === com[1]);
    if (!row) return send(res, 404, { detail: "to-do not found" });
    if (method === "DELETE") {
      state.commitments = state.commitments.filter((c) => c !== row);
      return send(res, 204);
    }
    if (method === "PATCH") {
      const body = await readJson(req);
      const names = Object.keys(body);
      if (names.length === 0 || (names.length > 1 && ("status" in body || "snoozed_until" in body)) || "due_at" in body !== "due_kind" in body) {
        return send(res, 422, { detail: "invalid change" });
      }
      let following = null;
      if (body.status === "done") {
        Object.assign(row, { status: "done", snoozed_until: null, completed_at: new Date().toISOString() });
        if (row.recurrence) {
          const due_at = new Date(Date.parse(row.due_at) + DAY).toISOString();
          following = { ...row, id: `${row.id}-next`, due_at, status: "open", completed_at: null };
          state.commitments.push(following);
        }
      } else if (body.status === "open") {
        Object.assign(row, { status: "open", completed_at: null });
        state.commitments = state.commitments.filter((c) => c.id !== `${row.id}-next`);
      } else if (body.snoozed_until) Object.assign(row, { status: "snoozed", snoozed_until: body.snoozed_until });
      else {
        Object.assign(row, body);
        if ("due_at" in body && row.status !== "done") Object.assign(row, { status: "open", snoozed_until: null });
        if (row.due_at === null) row.recurrence = null;
      }
      return send(res, 200, { ...row, following });
    }
  }

  if (path === "/profile" && method === "GET") return send(res, 200, state.profile);
  if (path === "/profile" && method === "PUT") {
    const { markdown, version } = await readJson(req);
    if (typeof markdown !== "string" || markdown.length > 4000) return send(res, 422, { detail: "invalid markdown" });
    if (version !== state.profile.version) return send(res, 409, { error: "version_conflict" });
    // Like the real API: a suggestion is a whole new text for the old one.
    if (state.profile.proposal && state.profile.proposal.before !== markdown) state.profile.proposal = null;
    applyProfile(state, markdown, "you", "");
    return send(res, 200, state.profile);
  }
  const prop = /^\/profile\/proposals\/([\w-]+)\/(apply|dismiss)$/.exec(path);
  if (prop && method === "POST") {
    const proposal = state.profile.proposal;
    if (!proposal || proposal.id !== prop[1]) return send(res, 404, { detail: "proposal not found" });
    if (prop[2] === "dismiss") {
      state.profile.proposal = null;
      return send(res, 204);
    }
    // Like the real API: a proposal made against an older profile is stale.
    if (proposal.before !== state.profile.markdown) return send(res, 409, { error: "stale_proposal" });
    applyProfile(state, proposal.after, "budbyte", proposal.reason);
    state.profile.proposal = null;
    return send(res, 200, state.profile);
  }

  if (path === "/episodes/latest" && method === "GET" && state.episodesError) return send(res, 503, { detail: "mock failure" });
  if (path === "/episodes/latest" && method === "GET") return send(res, 200, state.episode ?? null);

  if (path === "/chat/messages" && method === "GET") {
    const limit = Number(url.searchParams.get("limit") ?? 50);
    return send(res, 200, { messages: state.messages.slice(-limit).map(({ todoIds, ...m }) => ({ ...m, actions: [...(m.actions ?? []), ...todoActions(state, todoIds)] })), tier: state.tier });
  }
  if (path === "/chat/messages" && method === "POST") return chat(req, res, state);

  return send(res, 404, { detail: "Not Found" });
});

server.listen(port, () => console.log(`mock api on ${port}`));
