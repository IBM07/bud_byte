import assert from "node:assert/strict";
import { test } from "node:test";

import { applyEdits, mapChatMessage, mapEpisode, mapMemory, mapNudgePrefs, mapProfile, mapUser, toApiNudgePrefs } from "./map.ts";

test("mapMemory renames the snake_case fields", () => {
  const m = mapMemory({
    id: "m1",
    kind: "person",
    content: "Sam likes tea",
    source: "telegram",
    trust: "untrusted",
    strength: 0.5,
    pinned: true,
    created_at: "2026-12-01T10:00:00Z",
    last_recalled_at: null,
  });
  assert.deepEqual(m, {
    id: "m1",
    kind: "person",
    content: "Sam likes tea",
    source: "telegram",
    trust: "untrusted",
    strength: 0.5,
    pinned: true,
    createdAt: "2026-12-01T10:00:00Z",
    lastRecalledAt: null,
  });
});

test("mapMemory falls back to safe values for an unknown source or trust", () => {
  const m = mapMemory({
    id: "m2",
    kind: "fact",
    content: "x",
    source: "carrier-pigeon",
    trust: "???",
    strength: 1,
    pinned: false,
    created_at: "2026-12-01T10:00:00Z",
    last_recalled_at: null,
  });
  assert.equal(m.source, "web");
  assert.equal(m.trust, "untrusted"); // never promote what we can't classify
});

test("mapEpisode keeps a null summary and sends no apps", () => {
  const e = mapEpisode({
    id: "e1",
    title: "Landing page",
    summary: null,
    open_threads: ["Send draft"],
    started_at: null,
    ended_at: "2026-12-01T12:00:00Z",
    channels: ["web"],
  });
  assert.equal(e.summary, null);
  assert.deepEqual(e.openThreads, ["Send draft"]);
  assert.deepEqual(e.apps, []);
  assert.equal(e.startedAt, "2026-12-01T12:00:00Z"); // no start time: fall back to the end
});

const profile = {
  markdown: "## About",
  version: 3,
  updated_at: null,
  proposal: {
    id: "p1",
    reason: "You mentioned Priya",
    before: "## About",
    after: "## About\n- Priya",
    created_at: "2026-12-01T10:00:00Z",
  },
  revisions: [
    { id: "r1", author: "you", status: "applied", reason: "", before: "", after: "## About", created_at: "2026-11-01T10:00:00Z", decided_at: "2026-11-01T10:00:01Z" },
    { id: "r2", author: "budbyte", status: "applied", reason: "Added Priya", before: "a", after: "b", created_at: "2026-11-02T10:00:00Z", decided_at: "2026-11-02T11:00:00Z" },
    { id: "r3", author: "budbyte", status: "dismissed", reason: "no", before: "a", after: "c", created_at: "2026-11-03T10:00:00Z", decided_at: "2026-11-03T11:00:00Z" },
    { id: "r4", author: "budbyte", status: "proposed", reason: "p", before: "a", after: "d", created_at: "2026-12-01T10:00:00Z", decided_at: null },
  ],
};

test("mapProfile keeps the version and the proposal", () => {
  const p = mapProfile(profile);
  assert.equal(p.version, 3);
  assert.equal(p.updatedAt, null);
  assert.deepEqual(p.proposal, { id: "p1", createdAt: "2026-12-01T10:00:00Z", reason: "You mentioned Priya", after: "## About\n- Priya" });
});

test("mapProfile lists only applied revisions, with a plain summary", () => {
  const p = mapProfile(profile);
  assert.deepEqual(p.revisions.map((r) => r.id), ["r1", "r2"]);
  assert.equal(p.revisions[0].author, "you");
  assert.equal(p.revisions[0].summary, "You edited your profile");
  assert.equal(p.revisions[0].at, "2026-11-01T10:00:01Z");
  assert.equal(p.revisions[1].summary, "Added Priya");
});

test("mapProfile with no proposal", () => {
  assert.equal(mapProfile({ ...profile, proposal: null }).proposal, null);
});

test("mapChatMessage turns an open action into a link, and skips a page it doesn't know", () => {
  const base = { id: "1", role: "buddy" as const, text: "t", at: "2026-01-01T00:00:00Z", channel: "web" };
  const links = (page: string) => mapChatMessage({ ...base, actions: [{ type: "open", page: page as "settings_data" }] }).links;
  assert.equal(links("settings_data")?.[0].href, "/settings#data");
  assert.equal(links("somewhere_new"), undefined);
});

test("mapChatMessage reads actions and defaults to none", () => {
  const base = { id: "b1", role: "buddy" as const, text: "Saved.", at: "2026-12-01T10:00:00Z", channel: "web" };
  assert.equal(mapChatMessage({ ...base, actions: [{ type: "forget", memory_id: "m9", label: "Sam likes tea", done: false }] }).actions?.[0].memoryId, "m9");
  assert.equal(mapChatMessage(base).actions, undefined);
  assert.equal(mapChatMessage({ ...base, actions: [] }).actions, undefined);
});

const me = { id: "u1", display_name: "Sam", timezone: "Asia/Tokyo", timezone_confirmed: true, is_admin: false, identities: [] };

test("a to-do action becomes a chip, not a button", () => {
  const m = mapChatMessage({
    id: "b1",
    role: "buddy",
    text: "Added.",
    at: "2026-12-01T10:00:00Z",
    channel: "web",
    actions: [{ type: "todo", commitment_id: "c1", label: "Call Sam", due_at: null, due_kind: "none" }],
  });
  assert.equal(m.actions, undefined);
  assert.deepEqual(m.chips, [{ type: "commitment", id: "c1", label: "Call Sam", dueAt: null, dueKind: "none" }]);
});

test("nudge settings survive the round trip", () => {
  const api = {
    quiet_start: "22:00",
    quiet_end: "08:00",
    tone: "direct" as const,
    channel: "web" as const,
    max_per_day: 3,
    checkin_enabled: false,
    checkin_time: "07:15",
    paused_until: "2026-12-29T00:00:00Z",
  };
  assert.deepEqual(toApiNudgePrefs(mapNudgePrefs(api)), api);
});

test("mapUser takes the name and time zone from /me", () => {
  const u = mapUser(me);
  assert.equal(u.name, "Sam");
  assert.equal(u.timezone, "Asia/Tokyo");
  assert.equal(u.id, "u1");
});

test("mapUser gives an empty name when the account has none", () => {
  assert.equal(mapUser({ ...me, display_name: "  " }).name, "");
});

test("saving settings keeps what was changed elsewhere meanwhile", () => {
  const loaded = { tone: "gentle", max: 8, pausedUntil: null as string | null };
  const now = { tone: "direct", max: 8, pausedUntil: "2026-12-28T00:00:00.000Z" };
  assert.deepEqual(applyEdits(loaded, { ...loaded, max: 3 }, now), { ...now, max: 3 });
  assert.deepEqual(applyEdits(loaded, loaded, now), now);
});
