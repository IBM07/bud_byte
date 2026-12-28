import assert from "node:assert/strict";
import { test } from "node:test";

import { describeQuietHours } from "./quiet-hours.ts";

test("says the range in words, across midnight and with minutes", () => {
  assert.deepEqual(describeQuietHours("22:00", "08:00"), { text: "Quiet from 10:00 pm to 8:00 am (10 hours).", long: false });
  assert.deepEqual(describeQuietHours("12:30", "13:00"), { text: "Quiet from 12:30 pm to 1:00 pm (30 minutes).", long: false });
  assert.equal(describeQuietHours("00:00", "01:30")?.text, "Quiet from 12:00 am to 1:30 am (1 hour 30 minutes).");
});

test("warns above 14 hours", () => {
  assert.deepEqual(describeQuietHours("10:00", "08:00"), { text: "Quiet from 10:00 am to 8:00 am (22 hours).", long: true });
  assert.equal(describeQuietHours("18:00", "08:00")?.long, false);
  assert.equal(describeQuietHours("17:59", "08:00")?.long, true);
});

test("the same time twice means none, and a half-filled range says nothing", () => {
  assert.deepEqual(describeQuietHours("08:00", "08:00"), { text: "No quiet hours: nudges can come at any time.", long: false });
  assert.equal(describeQuietHours("", "08:00"), null);
});
