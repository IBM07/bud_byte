import assert from "node:assert/strict";
import { test } from "node:test";

import { Box3, type BufferGeometry } from "three";

import { glassesGeometry, lanyardGeometry, neckHeadphonesGeometry, toteGeometry } from "./alex-accessories.ts";
import { laptopGeometry, taskChairGeometry } from "./furniture.ts";

// Batch 3 (the chair, the laptop, Alex's accessories): cheap, and fitted to the rig they ride on.
const tris = (gs: BufferGeometry[]) => gs.reduce((n, g) => n + g.getAttribute("position").count / 3, 0);
const bounds = (gs: BufferGeometry[]) => {
  const b = new Box3();
  for (const g of gs) {
    g.computeBoundingBox();
    b.union(g.boundingBox!);
  }
  return b;
};

test("batch 3 props stay inside their triangle budgets on both tiers", () => {
  for (const detail of [2, 1]) {
    const full = detail >= 2;
    const got: Record<string, [number, number]> = {
      chair: [tris([taskChairGeometry()]), 950], // its own mesh, ~7 in the scene
      laptop: [tris(laptopGeometry(0, 0, 0, 0)), 200],
      glasses: [tris([glassesGeometry(detail)]), full ? 320 : 220],
      headphones: [tris([neckHeadphonesGeometry(detail)]), full ? 550 : 320],
      lanyard: [tris([lanyardGeometry()]), 240],
      tote: [tris(toteGeometry(0, 0, 0, 0)), 220],
    };
    for (const [name, [n, cap]] of Object.entries(got)) assert.ok(n <= cap, `${name} (detail ${detail}): ${n} > ${cap}`);
  }
});

test("the task chair keeps the old chair's frame: on the floor, seat top at 0.51, backrest at +z", () => {
  const g = taskChairGeometry();
  const b = bounds([g]);
  assert.ok(Math.abs(b.min.y) < 0.002, `min y ${b.min.y}`);
  assert.ok(b.max.y > 1.0 && b.max.y < 1.1, `height ${b.max.y}`);
  assert.ok(b.max.z > 0.25 && b.max.z < 0.32, `backrest z ${b.max.z}`);
  // Nothing above the seat in front of the backrest (Alex's thighs go there).
  const pos = g.getAttribute("position");
  for (let i = 0; i < pos.count; i++) {
    if (pos.getZ(i) < 0.15) assert.ok(pos.getY(i) <= 0.511, `vertex ${i} at y ${pos.getY(i)}, z ${pos.getZ(i)}`);
  }
});

test("the laptop sits on its table and opens toward the user", () => {
  const b = bounds(laptopGeometry(0, 0.76, 0, 0));
  assert.ok(Math.abs(b.min.y - 0.76) < 0.002, `min y ${b.min.y}`);
  assert.ok(b.max.y - 0.76 > 0.2 && b.max.y - 0.76 < 0.26, `open height ${b.max.y - 0.76}`);
  assert.ok(b.min.z < -0.15 && b.max.z <= 0.111, `depth ${b.min.z}..${b.max.z}`);
});

test("worn accessories hug the rig: glasses in front of the face, headphones and lanyard on the chest", () => {
  // Head joint: head sphere R 0.175 at y 0.19 (alex.ts). The rims sit just proud of it.
  const gl = bounds([glassesGeometry(2)]);
  assert.ok(gl.max.z > 0.175 && gl.max.z < 0.2, `glasses front ${gl.max.z}`);
  assert.ok(gl.max.y < 0.26, `glasses reach the brows: ${gl.max.y}`); // brows at 0.268
  assert.ok(gl.max.x - gl.min.x < 0.4, `glasses width ${gl.max.x - gl.min.x}`);
  // Chest joint: torso top 0.52, arms hang from x +-0.25.
  const hp = bounds([neckHeadphonesGeometry(2)]);
  assert.ok(hp.min.y > 0.49 && hp.max.y < 0.63, `headphones y ${hp.min.y}..${hp.max.y}`);
  assert.ok(hp.max.x < 0.25, `headphones hit the arm joint: ${hp.max.x}`);
  const ly = bounds([lanyardGeometry()]);
  assert.ok(ly.min.z > 0.08 && ly.max.z < 0.15, `lanyard z ${ly.min.z}..${ly.max.z}`);
  // Clear of BudByte's badge (chest x 0.07..0.13, y 0.32..0.4).
  assert.ok(ly.max.x < 0.07 + 0.015 || ly.max.y < 0.32, `lanyard overlaps the badge: x ${ly.max.x}`);
});

test("the tote stands on the floor", () => {
  const b = bounds(toteGeometry(0, 0, 0, 0));
  assert.ok(b.min.y > -0.03 && b.min.y < 0.002, `min y ${b.min.y}`);
  assert.ok(b.max.y > 0.4 && b.max.y < 0.5, `height ${b.max.y}`);
});
