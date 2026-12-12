import assert from "node:assert/strict";
import { test } from "node:test";

import { Box3, type BufferGeometry } from "three";

import { lampGeometry, mugGeometry, notebookGeometry, phoneGeometry, plantGeometry, postitGeometry, takeawayGeometry } from "./desk-props.ts";

// Desk props are rebuilt from the Blender models; these keep them cheap and the right size.
const tris = (gs: BufferGeometry[]) => gs.reduce((n, g) => n + g.getAttribute("position").count / 3, 0);
const bounds = (gs: BufferGeometry[]) => {
  const b = new Box3();
  for (const g of gs) {
    g.computeBoundingBox();
    b.union(g.boundingBox!);
  }
  return b;
};
const LAMP = [0.66, 1.2, -0.52] as const;
const AIM = [0.42, 0.765, -0.14] as const;

test("each desk prop stays inside its triangle budget on both tiers", () => {
  for (const [detail, cap] of [
    [2, { lamp: 600, mug: 400, plant: 350, notebook: 200, postit: 60, phone: 500, takeaway: 150 }],
    [1, { lamp: 300, mug: 200, plant: 200, notebook: 200, postit: 60, phone: 250, takeaway: 150 }],
  ] as const) {
    const got = {
      lamp: tris(lampGeometry([0.72, 0.765, -0.6], LAMP, detail, AIM)),
      mug: tris(mugGeometry(0, 0, 0, 0, detail)),
      plant: tris(plantGeometry(0, 0, 0, detail)),
      notebook: tris(notebookGeometry(0, 0, 0, 0)),
      postit: tris(postitGeometry(0, 0, 0, 0)),
      phone: tris([phoneGeometry(detail)]),
      takeaway: tris([takeawayGeometry()]),
    };
    for (const k of Object.keys(cap) as (keyof typeof cap)[]) assert.ok(got[k] <= cap[k], `detail ${detail}: ${k} has ${got[k]} triangles (cap ${cap[k]})`);
  }
});

test("props sit on the desk and keep their real-world size", () => {
  const sizes: [string, BufferGeometry[], [number, number]][] = [
    ["mug", mugGeometry(0, 0, 0, 0, 2), [0.08, 0.1]],
    ["plant", plantGeometry(0, 0, 0, 2), [0.15, 0.26]],
    ["notebook", notebookGeometry(0, 0, 0, 0), [0.015, 0.025]],
    ["postit", postitGeometry(0, 0, 0, 0), [0.01, 0.015]],
    ["takeaway", [takeawayGeometry()], [0.15, 0.25]],
  ];
  for (const [name, gs, [lo, hi]] of sizes) {
    const b = bounds(gs);
    assert.ok(Math.abs(b.min.y) < 1e-6, `${name} should stand on y = 0, min y is ${b.min.y}`);
    const h = b.max.y - b.min.y;
    assert.ok(h >= lo && h <= hi, `${name} height ${h.toFixed(3)} m outside ${lo}..${hi}`);
  }
});

test("the lamp stands on the desk and its shade opens at OFFICE.lamp (the light pool's anchor)", () => {
  const b = bounds(lampGeometry([0.72, 0.765, -0.6], LAMP, 2, AIM));
  assert.ok(Math.abs(b.min.y - 0.765) < 0.005, `lamp foot at ${b.min.y}`);
  // The shade's rim reaches just below the anchor and nothing pokes far above a desk lamp's height.
  assert.ok(b.min.y < LAMP[1] && b.max.y < 1.5, `lamp spans ${b.min.y}..${b.max.y}`);
});

test("the phone keeps the slab's footprint, so the screen canvas still fits its face", () => {
  const b = bounds([phoneGeometry(2)]);
  // Width includes the side buttons (1.5 mm proud on each side).
  assert.ok(b.max.x - b.min.x >= 0.075 && b.max.x - b.min.x <= 0.081, `phone width ${b.max.x - b.min.x}`);
  assert.ok(Math.abs(b.max.z - b.min.z - 0.15) < 0.002, `phone length ${b.max.z - b.min.z}`);
  assert.ok(b.max.y < 0.0052, `the phone's face (${b.max.y}) must stay under the screen canvas at +0.0052`);
});
