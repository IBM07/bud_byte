import assert from "node:assert/strict";
import { test } from "node:test";

import { mergeFresh, trackSaves } from "./fresh-list.ts";

const item = (id: string, text = id) => ({ id, text });
const never = () => false;

test("the fresh list replaces the one on screen", () => {
  assert.deepEqual(mergeFresh([item("a", "new"), item("c")], [item("a"), item("b")], never), [item("a", "new"), item("c")]);
});

test("an item being saved stays as it is on screen", () => {
  assert.deepEqual(mergeFresh([item("a", "old")], [item("a", "mine")], (id) => id === "a"), [item("a", "mine")]);
});

test("a new item the fresh list doesn't know yet is kept while it is being saved", () => {
  assert.deepEqual(mergeFresh([item("a")], [item("a"), item("b")], (id) => id === "b"), [item("a"), item("b")]);
});

test("an item open for editing stays, with the newest text when there is one", () => {
  const open = (id: string) => id === "a" || id === "b";
  assert.deepEqual(mergeFresh([item("a", "new")], [item("a"), item("b")], never, open), [item("a", "new"), item("b")]);
});

test("a save counts until every change ended, and a moment longer", () => {
  let now = 1000;
  const saves = trackSaves(() => now);
  assert.equal(saves.has("a"), false);
  saves.start("a");
  saves.start("a");
  saves.end("a");
  now += 60_000;
  assert.equal(saves.has("a"), true);
  saves.end("a");
  now += 4000;
  assert.equal(saves.has("a"), true);
  now += 2000;
  assert.equal(saves.has("a"), false);
});
