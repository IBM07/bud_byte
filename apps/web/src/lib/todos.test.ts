import assert from "node:assert/strict";
import { test } from "node:test";

import type { Commitment } from "./data/types.ts";
import { changesBetween, columnOf, dueText, isOverdue, planMove, repeatText, ruleFor } from "./todos.ts";

const TZ = "Asia/Kolkata";
const NOW = Date.parse("2026-12-28T20:00:00Z"); // Tuesday 29 December, 1:30 am in Kolkata

const todo = (patch: Partial<Commitment> = {}): Commitment => ({
  id: "c1",
  title: "Call Sam",
  context: null,
  dueAt: null,
  dueKind: "none",
  status: "open",
  snoozedUntil: null,
  recurrence: null,
  source: "web",
  quote: null,
  completedAt: null,
  ...patch,
});
const timed = (iso: string) => todo({ dueAt: iso, dueKind: "datetime" });
const dated = (iso: string) => todo({ dueAt: iso, dueKind: "date" });

test("columns use the user's day", () => {
  assert.equal(columnOf(timed("2026-12-29T03:30:00Z"), NOW, TZ), "today");
  assert.equal(columnOf(timed("2026-12-29T19:00:00Z"), NOW, TZ), "upcoming");
  assert.equal(columnOf(todo(), NOW, TZ), "upcoming");
  const asleep = { status: "snoozed", snoozedUntil: "2026-12-30T10:00:00Z" } as const;
  assert.equal(columnOf({ ...timed("2026-12-28T03:30:00Z"), ...asleep }, NOW, TZ), "upcoming");
});

test("a date-only to-do is not late during its own day", () => {
  assert.equal(isOverdue(dated("2026-12-28T18:30:00Z"), NOW, TZ), false);
  assert.equal(isOverdue(dated("2026-12-27T18:30:00Z"), NOW, TZ), true);
  assert.equal(isOverdue(timed("2026-12-28T19:00:00Z"), NOW, TZ), true);
});

test("due text never invents a time", () => {
  assert.equal(dueText(dated("2026-12-28T18:30:00Z"), NOW, TZ), "Any time today");
  assert.equal(dueText(dated("2026-12-29T18:30:00Z"), NOW, TZ), "Tomorrow");
  assert.match(dueText(timed("2026-12-29T03:30:00Z"), NOW, TZ, false) ?? "", /^9\sam$/);
  assert.equal(dueText(todo(), NOW, TZ), null);
});

test("moving keeps the time of day, and keeps date-only to-dos date-only", () => {
  assert.equal(planMove(timed("2026-12-27T03:30:00Z"), "tomorrow", NOW, TZ).dueAt, "2026-12-30T03:30:00.000Z");
  const plain = planMove(todo(), "today", NOW, TZ);
  assert.deepEqual([plain.dueAt, plain.dueKind], ["2026-12-28T18:30:00.000Z", "date"]);
  assert.equal(planMove(timed("2026-12-27T19:00:00Z"), "today", NOW, TZ).dueAt, "2026-12-28T20:30:00.000Z"); // 2 am
});

test("repeat rules follow the chosen day", () => {
  assert.deepEqual(ruleFor("weekly", "2026-12-29", "09:00", null), { freq: "weekly", days: [1], time: "09:00" });
  const both = { freq: "weekly", days: [1, 3] } as const;
  assert.deepEqual(ruleFor("weekly", "2026-12-31", null, { ...both, days: [1, 3] }), { freq: "weekly", days: [1, 3] });
  assert.deepEqual(ruleFor("monthly", "2026-12-31", null, null), { freq: "monthly", day_of_month: 31 });
  assert.equal(repeatText({ freq: "weekly", days: [1, 3] }), "Every Tuesday and Thursday");
  assert.equal(repeatText({ freq: "monthly", day_of_month: 22 }), "Monthly on the 22nd");
  assert.equal(repeatText({ freq: "monthly", day_of_month: 11 }), "Monthly on the 11th");
});

test("changesBetween sends only what changed, in a safe order", () => {
  const a = timed("2026-12-29T03:30:00Z");
  assert.deepEqual(changesBetween(a, { ...a }), []);
  assert.deepEqual(changesBetween(a, { ...a, title: "X" }), [{ title: "X" }]);
  assert.deepEqual(changesBetween(a, { ...a, status: "done" }), [{ status: "done" }]);
  const done = { ...a, status: "done" as const };
  assert.deepEqual(changesBetween(done, { ...a, dueAt: null, dueKind: "none" }), [{ status: "open" }, { due_at: null, due_kind: "none" }]);
  const asleep = { ...a, status: "snoozed" as const, snoozedUntil: "2026-12-30T10:00:00Z" };
  assert.deepEqual(changesBetween(asleep, a), [{ due_at: a.dueAt, due_kind: "datetime" }]);
  assert.deepEqual(changesBetween(done, asleep), [{ status: "open" }, { snoozed_until: asleep.snoozedUntil }]);
  // The API writes absent rule fields as null: not a change.
  const rule = { freq: "daily", time: "09:00" } as const;
  assert.deepEqual(changesBetween({ ...a, recurrence: { ...rule, days: null } }, { ...a, recurrence: rule }), []);
});
