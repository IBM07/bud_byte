import assert from "node:assert/strict";
import { test } from "node:test";

import { addDays, clockOf, dayOf, momentOf, weekdayOf } from "./zoned.ts";

const iso = (ms: number) => new Date(ms).toISOString();

test("days and clocks follow the zone, not the machine", () => {
  const late = Date.parse("2026-12-28T20:00:00Z");
  assert.equal(dayOf(late, "Asia/Kolkata"), "2026-12-29");
  assert.equal(clockOf(late, "Asia/Kolkata"), "01:30");
  assert.equal(clockOf(Date.parse("2026-12-28T00:05:00Z"), "UTC"), "00:05");
});

test("momentOf is the inverse, also around clock changes", () => {
  assert.equal(iso(momentOf("2026-12-29", "09:00", "Asia/Kolkata")), "2026-12-29T03:30:00.000Z");
  assert.equal(iso(momentOf("2026-03-29", "09:00", "Europe/London")), "2026-03-29T08:00:00.000Z");
  assert.equal(iso(momentOf("2026-03-29", "00:00", "Europe/London")), "2026-03-29T00:00:00.000Z");
  assert.equal(iso(momentOf("2026-11-01", "00:00", "America/New_York")), "2026-11-01T04:00:00.000Z");
});

test("addDays and weekdayOf", () => {
  assert.equal(addDays("2026-12-31", 1), "2027-01-01");
  assert.equal(weekdayOf("2026-12-28"), 0); // a Monday
});
