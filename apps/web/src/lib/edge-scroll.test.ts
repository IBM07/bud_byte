import assert from "node:assert/strict";
import { test } from "node:test";

import { EDGE, edgeSpeed } from "./edge-scroll.ts";

test("the page rests while the pointer is away from the edges", () => {
  for (const y of [EDGE, 400, 844 - EDGE]) assert.equal(edgeSpeed(y, 844), 0);
});

test("closer to an edge is faster, up at the top and down at the bottom", () => {
  assert.ok(edgeSpeed(10, 844) < edgeSpeed(60, 844));
  assert.ok(edgeSpeed(60, 844) < 0);
  assert.equal(edgeSpeed(834, 844), -edgeSpeed(10, 844));
});

test("outside the window it is no faster than at the edge", () => {
  assert.equal(edgeSpeed(-500, 844), edgeSpeed(0, 844));
});

test("a short window keeps a calm middle", () => {
  assert.equal(edgeSpeed(100, 200), 0);
});
