import assert from "node:assert/strict";
import { test } from "node:test";

import { createShadowSchedule } from "./shadow-schedule.ts";

const run = (s: ReturnType<typeof createShadowSchedule>, dp: number, n: number) => Array.from({ length: n }, () => s.step(dp));

test("the first frame always draws", () => {
  assert.equal(createShadowSchedule().step(0), true);
});

test("while moving it draws at most every 3rd frame", () => {
  const s = createShadowSchedule();
  s.step(0);
  const draws = run(s, 0.001, 30).filter(Boolean).length;
  assert.equal(draws, 10);
});

test("a fast scroll skips every redraw, then redraws exactly once when it settles", () => {
  const s = createShadowSchedule();
  s.step(0);
  assert.equal(run(s, 0.02, 30).some(Boolean), false);
  assert.equal(s.step(0), true, "catch-up");
  assert.equal(run(s, 0, 5).some(Boolean), false, "and only once");
});

test("idle motion redraws every 6th frame, never while paused", () => {
  const s = createShadowSchedule();
  s.step(0);
  assert.equal(run(s, 0, 60).filter(Boolean).length, 10);
  const p = createShadowSchedule();
  p.step(0);
  assert.equal(Array.from({ length: 60 }, () => p.step(0, true)).some(Boolean), false);
});

test("reset forces a redraw", () => {
  const s = createShadowSchedule();
  s.step(0);
  s.reset();
  assert.equal(s.step(0), true);
});
