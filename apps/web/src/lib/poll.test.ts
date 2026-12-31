import assert from "node:assert/strict";
import { test } from "node:test";

import { pollWait } from "./poll.ts";

const MIN = 60_000;

test("an open page asks often while used, seldom when idle, and then lets the database sleep", () => {
  assert.equal(pollWait(0), 5_000);
  assert.equal(pollWait(2 * MIN - 1), 5_000);
  assert.equal(pollWait(2 * MIN), 30_000);
  assert.equal(pollWait(15 * MIN - 1), 30_000);
  assert.equal(pollWait(15 * MIN), null);
});
