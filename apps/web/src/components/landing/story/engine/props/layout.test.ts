import assert from "node:assert/strict";
import { test } from "node:test";

import { BOARD_CARD_SCALE, BOARD_SLOTS, OFFICE } from "./layout.ts";

test("the wall clock sits inside the memory board's frame, clear of its cards", () => {
  const [x, y] = OFFICE.clock;
  const r = 0.26; // the clock's rim
  const [bx] = OFFICE.board;
  assert.ok(x - r > bx - 1.3 && x + r < bx + 1.3, "inside the board's width");
  assert.ok(y - r > 1.47 && y + r < 2.5, `clock spans y ${(y - r).toFixed(2)}..${(y + r).toFixed(2)}: between the rails`);
  const cardHalfWidth = (0.62 * BOARD_CARD_SCALE) / 2;
  for (const [sx] of BOARD_SLOTS) assert.ok(x + r < sx - cardHalfWidth, "no card over the clock");
});

test("the desk lamp aims at the work area in front of the monitor, not the desk's edge", () => {
  const [x, y, z] = OFFICE.lampAim;
  assert.equal(y, 0.765, "on the desk top");
  // Desk top: x 0.03..0.81, z -0.75..0.75; the monitor stands at x 0.69.
  assert.ok(x > 0.25 && x < 0.55, `x ${x}`);
  assert.ok(Math.abs(z) <= 0.2, `z ${z}: near the desk's middle`);
});
