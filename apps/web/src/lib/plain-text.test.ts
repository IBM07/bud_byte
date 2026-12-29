import assert from "node:assert/strict";
import { test } from "node:test";

import { withoutBold } from "./plain-text.ts";

const CASES = [
  ["Added **Call Sam** for 6 pm.", "Added Call Sam for 6 pm."],
  ["**Today:**\n- ***Rent***", "Today:\n- Rent"],
  ["2**3 is 8, 5 * 4 is 20", "2**3 is 8, 5 * 4 is 20"],
];

for (const [text, shown] of CASES) {
  test(`without bold marks: ${JSON.stringify(text)}`, () => assert.equal(withoutBold(text), shown));
}
