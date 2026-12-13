import assert from "node:assert/strict";
import { test } from "node:test";

import { memoryError } from "./errors.ts";

test("a profile version conflict tells the user to reload", () => {
  assert.equal(
    memoryError("profile", 409, "version_conflict"),
    "Your profile changed somewhere else. Reload to see the latest.",
  );
});

test("a stale or conflicting proposal is explained plainly", () => {
  assert.match(memoryError("proposal", 409, "stale_proposal"), /changed since BudByte suggested it/);
  assert.match(memoryError("proposal", 409, "version_conflict"), /Reload/);
  assert.match(memoryError("proposal", 404, null), /already handled/);
});

test("a duplicate memory is explained", () => {
  assert.match(memoryError("memory", 409, "duplicate"), /already/);
});

test("rate limit and server errors have their own copy", () => {
  assert.match(memoryError("memory", 429, null), /Too many changes/);
  assert.match(memoryError("memory", 500, null), /try again/i);
  assert.match(memoryError("memory", 404, null), /already gone/);
});

test("validation errors on a too-long memory", () => {
  assert.match(memoryError("memory", 422, null), /300 characters/);
  assert.match(memoryError("profile", 422, null), /4000 characters/);
});

test("only version_conflict and stale_proposal bodies get the profile-conflict copy", () => {
  assert.match(memoryError("memory", 409, null), /try again/i);
  assert.doesNotMatch(memoryError("memory", 409, null), /profile/);
  assert.doesNotMatch(memoryError("profile", 409, "something_else"), /Reload/);
});
