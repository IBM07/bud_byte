import assert from "node:assert/strict";
import { test } from "node:test";

import { cleanCode, mergeApprovals } from "./approvals.ts";
import type { Approval } from "./data/types.ts";

const NOW = Date.parse("2026-12-31T12:00:00Z");
const asked = (id: string, expiresInMs: number): Approval => ({
  id,
  summary: `Do ${id}`,
  detail: "",
  tier: 1,
  device: "Desk PC",
  reason: "",
  requestedAt: new Date(NOW - 60_000).toISOString(),
  expiresAt: new Date(NOW + expiresInMs).toISOString(),
});
const ids = (list: Approval[]) => list.map((a) => a.id);

test("new requests appear and known ones stay", () => {
  const got = mergeApprovals([asked("a", 9e4)], [asked("a", 9e4), asked("b", 9e4)], { now: NOW, checked: NOW - 5_000 });
  assert.deepEqual([ids(got.waiting), ids(got.answered)], [["a", "b"], []]);
});

test("one that left the list before its time was answered elsewhere", () => {
  const got = mergeApprovals([asked("a", 9e4)], [], { now: NOW, checked: NOW - 5_000 });
  assert.deepEqual([ids(got.waiting), ids(got.answered)], [[], ["a"]]);
});

test("one still waiting right up to its end stays, shown as timed out", () => {
  const got = mergeApprovals([asked("a", -2_000)], [], { now: NOW, checked: NOW - 30_000 }); // the wait on an idle page
  assert.deepEqual([ids(got.waiting), ids(got.answered)], [["a"], []]);
  const later = mergeApprovals(got.waiting, [], { now: NOW + 60_000, checked: NOW });
  assert.deepEqual(ids(later.waiting), ["a"]);
});

test("nothing is claimed about one that ended while nobody looked", () => {
  const got = mergeApprovals([asked("a", -2_000)], [], { now: NOW, checked: NOW - 300_000 });
  assert.deepEqual([ids(got.waiting), ids(got.answered)], [[], []]);
});

test("a pasted code is read however it was written", () => {
  for (const said of ["abcdefgh", " ABCD-EFGH ", "/pair abcd efgh"]) assert.equal(cleanCode(said), "ABCD-EFGH");
  assert.equal(cleanCode("abc"), "ABC");
});
