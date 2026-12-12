import assert from "node:assert/strict";
import { test } from "node:test";

import { createResolution, ratioRange } from "./resolution.ts";

const run = (r: ReturnType<typeof createResolution>, ms: number, from: number, to: number, step = 100) => {
  const seen: number[] = [];
  for (let t = from; t < to; t += step) {
    const v = r.frame(ms, t);
    if (v !== null) seen.push(v);
  }
  return seen;
};

const make = () => createResolution({ floor: 1, cap: 2, start: 1.5 });

test("starts at the requested ratio, clamped to the bounds", () => {
  assert.equal(make().ratio, 1.5);
  assert.equal(createResolution({ floor: 1, cap: 2, start: 5 }).ratio, 2);
});

test("slow frames shrink the ratio in steps of at most 10%, at most every 500 ms", () => {
  const r = make();
  const seen = run(r, 30, 0, 3000);
  assert.ok(seen.length >= 2 && seen.length <= 6, `changes: ${seen.length}`);
  let prev = 1.5;
  for (const v of seen) {
    assert.ok(v < prev && v >= prev * 0.9 - 1e-9, `${prev} -> ${v}`);
    prev = v;
  }
  assert.equal(r.ratio, 1, "stops at the floor");
  assert.equal(r.atFloor, true);
});

test("smooth frames grow it back slowly, only after a calm spell, never past the cap", () => {
  const r = make();
  run(r, 30, 0, 2000);
  const low = r.ratio;
  assert.deepEqual(run(r, 16.6, 2000, 6000), [], "no growth right after a drop");
  const seen = run(r, 16.6, 6000, 60000);
  assert.ok(seen.length > 0 && seen[0] > low);
  assert.equal(r.ratio, 2);
  assert.equal(r.atCap, true);
});

test("a single spike does not move it (smoothed)", () => {
  const r = make();
  run(r, 16.6, 0, 3000);
  const before = r.ratio;
  r.frame(60, 3100);
  r.frame(16.6, 3200);
  assert.equal(r.ratio, before);
});

test("skip() ignores frames", () => {
  const r = make();
  r.skip(600);
  assert.deepEqual(run(r, 40, 0, 5000, 10), [], "500 frames, all skipped");
});

test("setBounds clamps the current ratio", () => {
  const r = make();
  r.setBounds(0.75, 1.25);
  assert.equal(r.ratio, 1.25);
  r.setBounds(1, 3);
  assert.equal(r.ratio, 1.25, "widening the bounds keeps the ratio");
});

test("ratioRange: at DPR 1 a full tier is pinned at 1, never blurry", () => {
  const r = ratioRange({ dpr: 1, dprCap: 2, pixels: 6e6, w: 1440, h: 900, floor: 1 });
  assert.deepEqual(r, { floor: 1, cap: 1 });
});

test("ratioRange: DPR 2 may float between the floor and the cap; lite may go below 1", () => {
  assert.deepEqual(ratioRange({ dpr: 2, dprCap: 2, pixels: 6e6, w: 1440, h: 900, floor: 1 }), { floor: 1, cap: 2 });
  const lite = ratioRange({ dpr: 1, dprCap: 1.5, pixels: 2.5e6, w: 1440, h: 900, floor: 0.85 });
  assert.equal(lite.floor, 0.85);
  assert.equal(lite.cap, 1);
});

test("spikes over 250 ms are not samples at all", () => {
  const r = make();
  run(r, 16.6, 0, 3000);
  const seen: number[] = [];
  for (let t = 3000; t < 6000; t += 100) {
    const v = r.frame(t % 300 === 0 ? 900 : 16.6, t);
    if (v !== null) seen.push(v);
  }
  assert.ok(seen.every((v) => v > 1.5), "never shrinks");
});

test("a drop needs the smoothed frame time over budget for 400 ms, not one bad moment", () => {
  const r = make();
  assert.equal(r.frame(30, 0), null);
  for (let t = 100; t < 400; t += 100) assert.equal(r.frame(30, t), null, `t=${t}`);
  assert.ok(r.frame(30, 400) !== null, "after 400 ms of slowness it drops");
});

test("a short slow burst that recovers never drops it", () => {
  const r = createResolution({ floor: 1, cap: 2, start: 2 });
  run(r, 16.6, 0, 2000);
  run(r, 30, 2000, 2200); // 200 ms of slowness: a scroll jump
  assert.deepEqual(run(r, 16.6, 2200, 8000), []);
  assert.equal(r.ratio, 2);
});
