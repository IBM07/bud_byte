import assert from "node:assert/strict";
import { test } from "node:test";

import { createGovernor, createJumpGate, createMedian, startLevel } from "./governor.ts";

type G = ReturnType<typeof createGovernor>;
const AT_FLOOR = { atFloor: true, atCap: false };
const AT_CAP = { atFloor: false, atCap: true };

const feed = (g: G, ms: number, n: number, res = AT_FLOOR) => {
  const changes: string[] = [];
  for (let i = 0; i < n; i++) {
    const c = g.frame(ms, res);
    if (c) changes.push(c);
  }
  return changes;
};

const opts = { window: 30, settleFrames: 0, sustainMs: 0, liteSustainMs: 0 };

test("smooth frames never change the level", () => {
  const g = createGovernor("full");
  assert.deepEqual(feed(g, 16.6, 600), []);
  assert.equal(g.level, "full");
});

test("slow frames at the resolution floor step down one level per full window", () => {
  const g = createGovernor("ultra", opts);
  assert.deepEqual(feed(g, 30, 29), []);
  assert.deepEqual(feed(g, 30, 1), ["full"]);
  assert.deepEqual(feed(g, 40, 90), ["no-shadows", "no-outlines", "lite"]);
  assert.deepEqual(feed(g, 40, 90), [], "lite is the floor");
});

test("no step down while resolution can still drop", () => {
  const g = createGovernor("full", opts);
  assert.deepEqual(feed(g, 40, 300, { atFloor: false, atCap: false }), []);
  assert.deepEqual(feed(g, 40, 30), ["no-shadows"], "once at the floor the same slowness counts");
});

test("slow frames recorded before the floor was reached do not count", () => {
  const g = createGovernor("full", opts);
  feed(g, 40, 29, { atFloor: false, atCap: false });
  assert.deepEqual(feed(g, 12, 29), [], "window restarted at the floor, and holds only fast frames");
});

test("frames right after a rebuild are ignored", () => {
  const g = createGovernor("full", { window: 10, settleFrames: 60, sustainMs: 0, liteSustainMs: 0 });
  assert.deepEqual(feed(g, 40, 10), ["no-shadows"]);
  assert.deepEqual(feed(g, 40, 69), [], "60 settling frames plus a not-yet-full window");
  assert.deepEqual(feed(g, 40, 1), ["no-outlines"]);
});

test("skip() ignores frames after an external resize or rebuild", () => {
  const g = createGovernor("full", { window: 10, settleFrames: 0, sustainMs: 0 });
  g.skip(25);
  assert.deepEqual(feed(g, 40, 34), []);
  assert.deepEqual(feed(g, 40, 1), ["no-shadows"]);
});

test("a few slow frames below p95 do not trigger a step", () => {
  const g = createGovernor("full", { window: 100 });
  const changes: string[] = [];
  for (let i = 0; i < 300; i++) {
    const c = g.frame(i % 50 === 0 ? 40 : 12, AT_FLOOR);
    if (c) changes.push(c);
  }
  assert.deepEqual(changes, []);
});

test("outliers (rebuild stalls, tab switch, idle GC) are ignored", () => {
  const g = createGovernor("full", { window: 10 });
  assert.deepEqual(feed(g, 101, 50), []);
});

test("steps back up after 8 s of headroom at max resolution, twice per session at most", () => {
  const g = createGovernor("full", { window: 20, settleFrames: 0, sustainMs: 0 });
  assert.deepEqual(feed(g, 30, 20), ["no-shadows"]);
  assert.deepEqual(feed(g, 8, 20 + 1000, AT_CAP), ["full"], "8 s of 8 ms frames");
  assert.deepEqual(feed(g, 30, 20), ["no-shadows"]);
  assert.deepEqual(feed(g, 8, 20 + 1000, AT_CAP), ["full"]);
  assert.deepEqual(feed(g, 30, 20), ["no-shadows"]);
  assert.deepEqual(feed(g, 8, 3000, AT_CAP), [], "only two step-ups per page");
});

test("headroom without max resolution does not step up", () => {
  const g = createGovernor("full", { window: 20, settleFrames: 0, sustainMs: 0 });
  assert.deepEqual(feed(g, 30, 20), ["no-shadows"]);
  assert.deepEqual(feed(g, 8, 3000, { atFloor: false, atCap: false }), []);
});

test("a fast device at its starting level never climbs", () => {
  const g = createGovernor("full", { window: 20 });
  assert.deepEqual(feed(g, 5, 2000, AT_CAP), []);
});

test("tiers map to starting levels", () => {
  assert.equal(startLevel(3), "ultra");
  assert.equal(startLevel(2), "full");
  assert.equal(startLevel(1), "lite");
});

test("slowness must be sustained for 3 s before a rebuild step", () => {
  const g = createGovernor("full", { window: 30, settleFrames: 0 });
  assert.deepEqual(feed(g, 26, 30 + 100), [], "2.6 s of slow frames (after the window fills) is not enough");
  assert.deepEqual(feed(g, 26, 30), ["no-shadows"]);
});

test("a recovery in between restarts the sustain clock", () => {
  const g = createGovernor("full", { window: 30, settleFrames: 0 });
  assert.deepEqual(feed(g, 26, 30 + 100), []);
  assert.deepEqual(feed(g, 12, 60), []);
  assert.deepEqual(feed(g, 26, 110), [], "starts over");
});

test("a tier 2+ start only drops to lite when p95 > 33 ms for 4 s", () => {
  const g = createGovernor("no-outlines", { window: 30, settleFrames: 0 });
  assert.deepEqual(feed(g, 28, 600), [], "28 ms forever never reaches lite");
  assert.deepEqual(feed(g, 36, 100), [], "3.6 s of 36 ms is not enough");
  assert.deepEqual(feed(g, 36, 30), ["lite"]);
});

test("a lite-tier start has no such protection", () => {
  const g = createGovernor("lite", { window: 30 });
  assert.deepEqual(feed(g, 40, 600), [], "already at the bottom");
});

test("jump gate ignores frames for 500 ms after a big eased jump", () => {
  const gate = createJumpGate();
  assert.equal(gate(0.001, 0), false);
  assert.equal(gate(0.05, 100), true, "the jump frame itself");
  assert.equal(gate(0.001, 400), true);
  assert.equal(gate(0.001, 599), true);
  assert.equal(gate(0.001, 601), false);
  assert.equal(gate(0.02, 700), false, "exactly the threshold is not a jump");
});

test("median of the last 30 ignores a single stall", () => {
  const med = createMedian(30);
  let m = 0;
  for (let i = 0; i < 29; i++) m = med(16);
  assert.equal(med(90), 16);
  assert.equal(m, 16);
  for (let i = 0; i < 40; i++) m = med(30);
  assert.equal(m, 30);
});

test("isolated spikes (> 250 ms) never count, even in a steady run of slow-looking windows", () => {
  const g = createGovernor("full", { window: 30, settleFrames: 0, sustainMs: 0 });
  const changes: string[] = [];
  for (let i = 0; i < 3000; i++) {
    const c = g.frame(i % 40 === 0 ? 400 : 16.6, AT_FLOOR);
    if (c) changes.push(c);
  }
  assert.deepEqual(changes, []);
});

test("the log from the sweep (60 60 60 1 60 15 60 56 as frame times) does not step down", () => {
  const g = createGovernor("full", { window: 90 });
  const pattern = [16.7, 16.7, 16.7, 16.7, 1000, 16.7, 66, 16.7, 17.8];
  const changes: string[] = [];
  for (let i = 0; i < 3000; i++) {
    const c = g.frame(pattern[i % pattern.length], AT_FLOOR);
    if (c) changes.push(c);
  }
  assert.deepEqual(changes, []);
});

test("one 66 ms frame in every 10 (a mean of ~21 ms) is not sustained slowness: p75 is 16.7", () => {
  const g = createGovernor("full", { window: 90, settleFrames: 0 });
  const changes: string[] = [];
  for (let i = 0; i < 3000; i++) {
    const c = g.frame(i % 10 === 0 ? 66 : 16.7, AT_FLOOR);
    if (c) changes.push(c);
  }
  assert.deepEqual(changes, []);
});

test("genuinely slow frames (p75 over budget) over a 3 s span still step down", () => {
  const g = createGovernor("full", { settleFrames: 0 });
  const changes = feed(g, 30, 90 + 3000 / 30 + 5);
  assert.deepEqual(changes, ["no-shadows"]);
});

test("the first 2 s after construction are ignored (initial build), then slowness counts", () => {
  const g = createGovernor("full", { settleFrames: 0, sustainMs: 0, initialSettleMs: 2000, window: 30 });
  assert.deepEqual(feed(g, 40, 50), [], "50 x 40 ms = 2 s ignored");
  assert.deepEqual(feed(g, 40, 30), ["no-shadows"]);
});

test("skipFor(ms) ignores a level rebuild's first 2 s of frames", () => {
  const g = createGovernor("ultra", { settleFrames: 0, sustainMs: 0, window: 30 });
  g.skipFor(2000);
  assert.deepEqual(feed(g, 40, 49), []);
  assert.deepEqual(feed(g, 40, 31), ["full"]);
});

test("frames right after a spike are ignored too", () => {
  const g = createGovernor("full", { window: 10, settleFrames: 0, sustainMs: 0, spikeRecoveryFrames: 2 });
  feed(g, 16.7, 9);
  g.frame(500, AT_FLOOR);
  assert.deepEqual(feed(g, 40, 2), [], "two recovery frames, not counted");
  assert.deepEqual(feed(g, 40, 2), [], "window p75 still the good frames");
  assert.deepEqual(feed(g, 40, 1), ["no-shadows"], "3 slow frames in 10 move p75");
});

test("steps back up after ~8 s of p90-within-budget frames at 60 Hz (16.7 ms), not before", () => {
  const g = createGovernor("full", { window: 30, settleFrames: 0, sustainMs: 0 });
  assert.deepEqual(feed(g, 30, 30), ["no-shadows"]);
  assert.deepEqual(feed(g, 16.7, 480, AT_CAP), [], "8.0 s including the window fill is not enough");
  assert.deepEqual(feed(g, 16.7, 40, AT_CAP), ["full"]);
});

test("a few spikes inside the good run do not stop the climb (p90 is within budget)", () => {
  const g = createGovernor("full", { window: 60, settleFrames: 0, sustainMs: 0 });
  feed(g, 30, 60);
  const changes: string[] = [];
  for (let i = 0; i < 1500; i++) {
    const c = g.frame(i % 40 === 0 ? 200 : 16.7, AT_CAP);
    if (c) changes.push(c);
  }
  assert.deepEqual(changes, ["full"]);
});

test("hysteresis: a level lost at p75 > 24 ms is not regained by 20 ms frames (p90 must be < 18.5)", () => {
  const g = createGovernor("full", { window: 30, settleFrames: 0, sustainMs: 0 });
  assert.deepEqual(feed(g, 30, 30), ["no-shadows"]);
  assert.deepEqual(feed(g, 20, 3000, AT_CAP), []);
});

test("at most 2 climbs per session however often it re-drops", () => {
  const g = createGovernor("ultra", { window: 30, settleFrames: 0, sustainMs: 0 });
  let ups = 0;
  for (let round = 0; round < 6; round++) {
    feed(g, 30, 30);
    ups += feed(g, 8, 1100, AT_CAP).length;
  }
  assert.equal(ups, 2);
});
