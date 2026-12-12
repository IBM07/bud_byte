import assert from "node:assert/strict";
import { test } from "node:test";

import { CHAPTERS, EPILOGUE, stationRange } from "../chapters.ts";
import { clockLabel, moodColor, sampleStory, samplePage, stageColor } from "./sample-story.ts";

const at = (n: number) => sampleStory(CHAPTERS[n - 1].rest);
const close = (a: number, b: number, eps = 0.02) => Math.abs(a - b) <= eps;

test("mood at each chapter's rest point follows the spec table", () => {
  assert.ok(close(at(1).clarity, 0.45), "ch1 neutral");
  assert.ok(at(2).clarity < 0.45 && at(2).clarity > 0.2, "ch2 slipping");
  assert.ok(at(3).clarity < at(2).clarity, "ch3 worse");
  assert.ok(close(at(4).clarity, 0), "ch4 darkest");
  assert.ok(at(6).clarity >= 0.55 && at(6).clarity <= 0.85, "ch6 fog lifting");
  assert.ok(at(7).clarity > at(6).clarity, "ch7 brighter");
  assert.ok(close(at(8).clarity, 1), "ch8 full clarity");
  assert.ok(close(at(9).clarity, 1), "ch9 calm");
});

test("BudByte arrives with the wipe, and lime is gated until then", () => {
  assert.equal(sampleStory(0.3).arrivedTo, 0);
  assert.equal(sampleStory(0.3).wipe, 0);
  const mid = sampleStory(0.465);
  assert.ok(mid.wipe > 0 && mid.wipe < 1, "the marker is mid-sweep");
  assert.equal(mid.arrivedFrom, 0);
  assert.equal(mid.arrivedTo, 1);
  assert.equal(sampleStory(0.6).wipe, 1);
  assert.equal(sampleStory(0.6).arrivedTo, 1);
});

test("outside the wipe both sides of the edge agree (one code path)", () => {
  for (const p of [0, 0.2, 0.39, 0.55, 0.9, 1]) {
    const s = sampleStory(p);
    if (s.wipe === 0) assert.equal(s.clarityTo, s.clarityFrom, `p=${p}`);
  }
});

test("the lamp is on only around the low point", () => {
  assert.equal(at(1).lamp, 0);
  assert.equal(at(4).lamp, 1);
  assert.equal(at(8).lamp, 0);
});

test("clock runs forward; the night skip is the only jump", () => {
  let prev = -1;
  let jumps = 0;
  let inJump = false;
  for (let i = 0; i <= 1000; i++) {
    const c = sampleStory(i / 1000).clock;
    assert.ok(c >= prev, `clock went back at ${i / 1000}`);
    // A stretch of consecutive fast steps (the clock spinning overnight) is one jump.
    const fast = prev >= 0 && c - prev > 30;
    if (fast && !inJump) jumps++;
    inJump = fast;
    prev = c;
  }
  assert.equal(jumps, 1);
  assert.equal(clockLabel(sampleStory(0).clock), "Monday 08:12");
  assert.match(clockLabel(at(7).clock), /^Tuesday 14:/);
});

test("mood values stay continuous (scrubbing never pops)", () => {
  let prev = sampleStory(0);
  for (let i = 1; i <= 2000; i++) {
    const s = sampleStory(i / 2000);
    for (const k of ["clarity", "warm", "lamp", "thoughts", "clutter", "portal", "reveal", "shake"] as const) {
      assert.ok(Math.abs(s[k] - prev[k]) < 0.06, `${k} jumped at ${i / 2000}`);
    }
    prev = s;
  }
});

test("no dead scroll: something visible changes in every 10% (spec §3)", () => {
  const keys = ["clarity", "warm", "lamp", "thoughts", "clutter", "portal", "reveal", "shake", "wipe"] as const;
  for (let w = 0; w < 10; w++) {
    let change = 0;
    let prev = sampleStory(w / 10);
    for (let i = 1; i <= 100; i++) {
      const s = sampleStory(w / 10 + i / 1000);
      for (const k of keys) change += Math.abs(s[k] - prev[k]);
      if (s.chapter !== prev.chapter) change += 1;
      prev = s;
    }
    assert.ok(change > 0.15, `window ${w * 10}-${w * 10 + 10}% is dead (${change.toFixed(3)})`);
  }
});

test("sampling is pure and clamps", () => {
  assert.deepEqual(sampleStory(0.37), sampleStory(0.37));
  assert.deepEqual(sampleStory(-1), sampleStory(0));
  assert.deepEqual(sampleStory(2), sampleStory(1));
});

test("mood colour ramp hits the token colours at the ends", () => {
  assert.equal(moodColor(0, 0, false), "#171f30");
  assert.equal(moodColor(1, 0, false), "#f2f4f0");
  assert.match(moodColor(0.3, 0, true), /^#[0-9a-f]{6}$/);
});

test("the story ends on the page background (no band before the next section)", () => {
  const end = sampleStory(1);
  assert.equal(end.reveal, 1);
  assert.equal(moodColor(end.clarity, end.warm * (1 - end.reveal), false), "#f2f4f0");
  assert.equal(moodColor(end.clarity, end.warm * (1 - end.reveal), true), "#0e1412");
});

test("ch1: Alex says it, the bubble folds into a scrap on the desk", () => {
  assert.equal(sampleStory(0).scrap, 0, "nothing said yet at the very top");
  assert.equal(sampleStory(0.024).scrap, 1, "the speech bubble is up");
  assert.equal(sampleStory(0.07).scrap, 2, "folded, lying on the desk");
  assert.equal(at(2).scrap, 2, "still there, ignored, while thoughts slip");
});

test("ch3/ch4: the scrap is crumpled and pushed aside by the low point", () => {
  assert.equal(at(4).scrap, 3);
  assert.ok(sampleStory(0.29).scrap > 2 && sampleStory(0.29).scrap < 3, "mid-fall in ch3");
});

test("ch3 consequences: inbox climbs 12 to 87, the plane flies, the manager shows up", () => {
  assert.equal(sampleStory(0.19).inbox, 12);
  assert.equal(sampleStory(0.3).inbox, 87);
  assert.ok(sampleStory(0.25).inbox > 12 && sampleStory(0.25).inbox < 87);
  for (let i = 1; i <= 100; i++) assert.ok(sampleStory(0.19 + i * 0.001).inbox >= sampleStory(0.19 + (i - 1) * 0.001).inbox, "never counts down");
  assert.equal(sampleStory(0.2).plane, 0);
  assert.ok(sampleStory(0.27).plane > 0 && sampleStory(0.27).plane < 1, "in flight");
  assert.equal(sampleStory(0.3).plane, 1, "landed on Priya's desk");
  assert.equal(sampleStory(0.25).manager, 0);
  assert.equal(sampleStory(0.3).manager, 1, "at the door");
  assert.equal(at(4).manager, 0, "gone: Alex is alone at the low point");
});

test("alarm red appears only in the chaos chapters, never with lime", () => {
  assert.equal(at(1).alarm, 0);
  assert.equal(at(3).alarm, 1);
  assert.equal(at(4).alarm, 0, "the low point is just the lamp");
  for (let i = 0; i <= 100; i++) {
    const s = sampleStory(i / 100);
    if (s.arrivedTo > 0) assert.equal(s.alarm, 0, `p=${s.p}`);
  }
});

test("the 11:00 meeting starts without Alex: ch3 opens just after 11", () => {
  const c = sampleStory(0.215).clock % 1440;
  assert.ok(c >= 660 && c <= 690, `clock ${c}`);
});

test("ch5/ch6: the note is smoothed by the wipe, then flies up onto the board", () => {
  assert.equal(sampleStory(0.48).scrap, 4);
  assert.equal(sampleStory(0.61).scrap, 5, "on the board while the features show");
  assert.equal(at(8).scrap, 5);
});

test("ch7: Alex leaves the desk for the approval and is back for the payoff", () => {
  assert.equal(sampleStory(0.675).away, 0, "at the desk for the nudge");
  assert.equal(sampleStory(0.745).away, 1, "out of the office when the approval comes");
  assert.equal(at(8).away, 0, "back at the desk");
  assert.equal(sampleStory(0.72).form, 0, "the PC waits until Alex is gone");
  assert.equal(sampleStory(0.745).form, 1, "form filled when the approval arrives");
  assert.ok(sampleStory(0.675).buzz > 0, "the phone buzzes with the nudge");
  assert.equal(at(6).buzz, 0);
});

test("ch8: the cards tick done, the call Sam card last, at its label", () => {
  assert.equal(sampleStory(0.79).ticks, 0);
  assert.equal(sampleStory(0.836).ticks, 1, "every other card is ticked first");
  assert.equal(sampleStory(0.83).heroTick, 0);
  assert.equal(sampleStory(0.85).heroTick, 1);
  assert.ok(sampleStory(0.84).heroTick > 0, "it ticks on the ch8.done label");
  assert.equal(sampleStory(0.83).plane2, 1, "the right invoice has landed");
  assert.equal(sampleStory(0.6).badge, 0);
  assert.equal(at(8).badge, 1, "BudByte's mark on Alex");
});

/* ---- the epilogue: samplePage(p, q) ---- */

const N = EPILOGUE.length;
const mid = (id: (typeof EPILOGUE)[number]["id"]) => {
  const r = stationRange(id);
  return (r.start + r.end) / 2;
};

test("samplePage: q = 0 is exactly the story", () => {
  for (const p of [0, 0.3, 0.5, 0.97, 1]) assert.deepEqual(samplePage(p, 0), sampleStory(p));
  assert.equal(samplePage(1, 0).station, null);
  assert.equal(sampleStory(0.4).tiers, 0);
});

test("samplePage: continuous at q = 0 and at every station boundary", () => {
  const keys = ["clock", "warm", "lamp", "night", "away", "buzz", "ticks", "heroTick", "plane2", "tiers", "clarity"] as const;
  const end = sampleStory(1);
  for (const k of keys) assert.ok(Math.abs(samplePage(1, 1e-6)[k] - end[k]) < 0.01, `${k} at q=0+`);
  const eps = 1e-5;
  for (let i = 1; i < N; i++) {
    const a = samplePage(1, i / N - eps);
    const b = samplePage(1, i / N + eps);
    for (const k of keys) assert.ok(Math.abs(a[k] - b[k]) < 0.5 || k === "clock", `${k} across station ${i}`);
    assert.ok(Math.abs(a.clock - b.clock) < 1, `clock across station ${i}`);
  }
  for (let i = 1; i <= 4000; i++) {
    const a = samplePage(1, (i - 1) / 4000);
    const b = samplePage(1, i / 4000);
    for (const k of ["warm", "lamp", "night", "away", "buzz", "ticks", "heroTick", "plane2", "tiers"] as const) {
      assert.ok(Math.abs(a[k] - b[k]) < 0.05, `${k} jumped at q=${i / 4000}`);
    }
  }
});

test("samplePage: the day runs from Tuesday evening into Wednesday morning", () => {
  assert.equal(samplePage(1, 0.001).station, "trust");
  assert.equal(samplePage(1, mid("faq")).station, "faq");
  assert.equal(samplePage(1, 1).station, "closer");
  assert.match(clockLabel(samplePage(1, 0.18).clock), /^Tuesday 19:/);
  assert.equal(clockLabel(samplePage(1, 1).clock), "Wednesday 08:10");
  let prev = -1;
  for (let i = 0; i <= 1000; i++) {
    const c = samplePage(1, i / 1000).clock;
    assert.ok(c >= prev, "clock never runs back");
    prev = c;
  }
});

test("samplePage: night at the faq (lamp on, Alex gone), sunrise at the closer (Alex back)", () => {
  const faq = samplePage(1, mid("faq"));
  assert.equal(faq.night, 1);
  assert.equal(faq.lamp, 1);
  assert.equal(faq.warm, 0);
  assert.equal(faq.away, 1);
  const end = samplePage(1, 1);
  assert.equal(end.night, 0);
  assert.equal(end.away, 0);
  assert.ok(end.warm > 0.6 && end.warm < 0.8, "sunrise warmth");
  assert.equal(end.lamp, 0);
  assert.ok(samplePage(1, 0.9).away > 0 && samplePage(1, 0.9).away < 1, "mid-walk through the door");
});

test("samplePage: each station's beat", () => {
  assert.equal(samplePage(1, 0.16).tiers, 1, "trust: all four tiers shown");
  assert.equal(samplePage(1, 0.05).tiers > 0 && samplePage(1, 0.05).tiers < 1, true);
  assert.equal(samplePage(1, mid("how-2")).ticks, 1);
  assert.equal(samplePage(1, mid("how-2")).heroTick, 1);
  assert.ok(samplePage(1, mid("how-2")).buzz > 0, "gentle buzz");
  assert.equal(samplePage(1, stationRange("how-2").start + 0.01).plane2, 0, "the plane waits for how-3");
  const how3 = stationRange("how-3");
  assert.equal(samplePage(1, how3.start + 0.001).plane2, 0);
  assert.equal(samplePage(1, how3.end).plane2, 1, "landed at Priya's desk");
  assert.equal(samplePage(1, how3.start + (how3.end - how3.start) * 0.3).plane2, 0, "the Approve? card holds before the plane takes off");
  assert.equal(samplePage(1, how3.start + (how3.end - how3.start) * 0.3).tiers, 0, "the monitor is free for the card");
  const f = samplePage(1, how3.start + (how3.end - how3.start) * 0.85).plane2;
  assert.ok(f > 0 && f < 1, "in flight inside how-3");
  for (let i = 0; i <= 600; i++) {
    const s = samplePage(1, i / 600);
    assert.equal(s.clarity, 1, "clarity stays 1");
    assert.equal(s.alarm, 0, "no alarm");
  }
});

test("samplePage is pure and clamps q", () => {
  assert.deepEqual(samplePage(1, 0.4), samplePage(1, 0.4));
  assert.deepEqual(samplePage(1, 3), samplePage(1, 1));
  assert.deepEqual(samplePage(1, -1), sampleStory(1));
});

test("stageColor: night reads navy, day is the plain mood colour", () => {
  const day = samplePage(1, 0.01);
  assert.equal(stageColor(day, false), moodColor(day.clarity, day.warm * (1 - day.reveal), false));
  assert.notEqual(stageColor(samplePage(1, mid("faq")), false), "#f2f4f0");
  assert.match(stageColor(samplePage(1, mid("faq")), true), /^#[0-9a-f]{6}$/);
});
