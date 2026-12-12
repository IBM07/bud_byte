import assert from "node:assert/strict";
import { test } from "node:test";

import { screenKey } from "./screen-key.ts";

test("the monitor redraws when the form finishes: that frame adds the 'waiting for OK' banner", () => {
  const at = (form: number) => screenKey({ count: 0, form, approved: false, tiers: 0, ask: false });
  assert.notEqual(at(0.99), at(1));
});
