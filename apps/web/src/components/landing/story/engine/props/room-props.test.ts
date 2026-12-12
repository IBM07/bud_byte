import assert from "node:assert/strict";
import { test } from "node:test";

import { Box3, type BufferGeometry } from "three";

import {
  binGeometry,
  blindsGeometry,
  cableGeometry,
  calendarGeometry,
  jacketGeometry,
  mailPileGeometry,
  powerStripGeometry,
  shelfSetGeometry,
  stickyWallGeometry,
  wallSocketGeometry,
} from "./room-props.ts";

// Room props (batch 2) are rebuilt from the Blender models; these keep them cheap and in place.
const tris = (gs: BufferGeometry[]) => gs.reduce((n, g) => n + g.getAttribute("position").count / 3, 0);
const bounds = (gs: BufferGeometry[]) => {
  const b = new Box3();
  for (const g of gs) {
    g.computeBoundingBox();
    b.union(g.boundingBox!);
  }
  return b;
};
const size = (b: Box3) => [b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z];

test("each room prop stays inside its triangle budget on both tiers", () => {
  for (const detail of [2, 1]) {
    const full = detail >= 2;
    const got: Record<string, [number, number]> = {
      calendar: [tris(calendarGeometry(0, 0, 0)), 900],
      bin: [tris(binGeometry(0, 0, detail)), full ? 500 : 350],
      mail: [tris(mailPileGeometry(0, 0, 0, 0)), 120],
      stickyWall: [tris(stickyWallGeometry(0, 0, 0, 0, 1.3, 0.6, detail)), full ? 900 : 400],
      blinds: [tris(blindsGeometry(0, 0, 0, 1.86, 0.45, detail)), 250],
      shelfSet: [tris(shelfSetGeometry(0, 0, 0)), 220],
      jacket: [tris(jacketGeometry(0, 0, 0)), 700],
      strip: [tris(powerStripGeometry(0, 0, 0)), 200],
      cable: [tris([cableGeometry([[0, 0.7, 0], [0, 0, 0], [1, 0, 0]], 0.006, detail)]), full ? 250 : 130],
      socket: [tris(wallSocketGeometry(0, 0, 0)), 30],
    };
    for (const [k, [n, cap]] of Object.entries(got)) assert.ok(n <= cap, `detail ${detail}: ${k} has ${n} triangles (cap ${cap})`);
  }
});

test("floor props stand on the floor at a believable size", () => {
  const bin = bounds(binGeometry(0, 0, 2));
  assert.ok(bin.min.y > -0.001 && bin.min.y < 0.02, `bin min y ${bin.min.y}`);
  assert.ok(bin.max.y > 0.33 && bin.max.y < 0.45, `bin (with its overflow) tops out at ${bin.max.y}`);
  const strip = bounds(powerStripGeometry(0, 0, 0));
  assert.ok(Math.abs(strip.min.y) < 1e-6 && strip.max.y < 0.07);
});

test("wall props sit flat on their wall (built facing +z, nothing behind z = 0)", () => {
  for (const [name, gs] of [
    ["calendar", calendarGeometry(0, 0, 0)],
    ["stickyWall", stickyWallGeometry(0, 0, 0, 0, 1.3, 0.6, 2)],
    ["socket", wallSocketGeometry(0, 0, 0)],
  ] as const) {
    const b = bounds([...gs]);
    assert.ok(b.min.z > -0.001, `${name} pokes ${b.min.z} m into the wall`);
    assert.ok(b.max.z < 0.05, `${name} stands ${b.max.z} m off the wall`);
  }
  const [w, h] = size(bounds(calendarGeometry(0, 0, 0)));
  assert.ok(Math.abs(w - 0.34) < 0.01 && h > 0.44 && h < 0.5, `calendar is ${w} x ${h}`);
});

test("the side-wall board turns to face the room (+x) when ry = pi/2", () => {
  const b = bounds(stickyWallGeometry(-5.45, 1.45, -0.95, Math.PI / 2, 1.3, 0.6, 2));
  assert.ok(b.min.x > -5.451 && b.max.x < -5.4, `board spans x ${b.min.x}..${b.max.x}`);
  assert.ok(b.max.z - b.min.z > 1.3 && b.max.z - b.min.z < 1.4);
});

test("the blinds hang inside the window from the head rail down", () => {
  const b = bounds(blindsGeometry(1.96, 2.8, -3.15, 1.86, 0.45, 2));
  assert.ok(Math.abs(b.max.y - 2.8) < 0.01, `head rail top at ${b.max.y}`);
  assert.ok(b.max.x - b.min.x < 1.92, `blinds ${b.max.x - b.min.x} m wide overrun the 1.88 m opening`);
});

test("the jacket hangs below its hook and clears the floor", () => {
  const b = bounds(jacketGeometry(0, 1.735, 0));
  assert.ok(b.max.y <= 1.735 + 1e-6 && b.min.y > 0.9, `jacket spans ${b.min.y}..${b.max.y}`);
});
