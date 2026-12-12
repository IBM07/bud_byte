import assert from "node:assert/strict";
import { test } from "node:test";

import { sampleStory } from "./engine/sample-story.ts";
import { CHAPTERS, EPILOGUE, LABELS, chapterAt, chapterInView, labelAt, pageProgress, panelRanges, stationAt, stationRange } from "./chapters.ts";

test("nine chapters, numbered 1-9, unique ids", () => {
  assert.equal(CHAPTERS.length, 9);
  assert.deepEqual(
    CHAPTERS.map((c) => c.n),
    [1, 2, 3, 4, 5, 6, 7, 8, 9],
  );
  assert.equal(new Set(CHAPTERS.map((c) => c.id)).size, 9);
});

test("ranges are contiguous and cover the whole story (spec §5 map)", () => {
  assert.equal(CHAPTERS[0].start, 0);
  assert.equal(CHAPTERS.at(-1)!.end, 1);
  for (let i = 1; i < CHAPTERS.length; i++) assert.equal(CHAPTERS[i].start, CHAPTERS[i - 1].end);
  assert.deepEqual(
    CHAPTERS.map((c) => [c.start, c.end]),
    [
      [0, 0.08],
      [0.08, 0.19],
      [0.19, 0.32],
      [0.32, 0.4],
      [0.4, 0.5],
      [0.5, 0.62],
      [0.62, 0.76],
      [0.76, 0.86],
      [0.86, 1],
    ],
  );
});

test("every rest point sits inside its chapter", () => {
  for (const c of CHAPTERS) assert.ok(c.rest >= c.start && c.rest <= c.end, c.id);
});

test("chapterAt finds the chapter, clamping out-of-range progress", () => {
  for (const c of CHAPTERS) assert.equal(chapterAt(c.rest).id, c.id);
  assert.equal(chapterAt(-0.2).n, 1);
  assert.equal(chapterAt(0).n, 1);
  assert.equal(chapterAt(0.08).n, 2, "a boundary belongs to the next chapter");
  assert.equal(chapterAt(1).n, 9);
  assert.equal(chapterAt(3).n, 9);
});

test("labels: one per chapter plus beats, each inside its chapter", () => {
  for (const c of CHAPTERS) assert.equal(LABELS[`ch${c.n}`], c.rest);
  assert.ok(LABELS["ch5.wipe"] > CHAPTERS[4].start && LABELS["ch5.wipe"] < CHAPTERS[4].end);
  assert.ok(LABELS["ch7.approve"] > CHAPTERS[6].start && LABELS["ch7.approve"] < CHAPTERS[6].end);
  assert.equal(labelAt("ch7.approve"), LABELS["ch7.approve"]);
  assert.throws(() => labelAt("nope"));
});

test("each screen stands alone: a title, one line, a when, and a text equivalent", () => {
  for (const c of CHAPTERS) {
    assert.ok(c.title.length > 0 && c.title.length <= 40, `${c.id} title`);
    assert.ok(c.title.includes(c.mark), `${c.id}: the marked phrase is in the title`);
    assert.ok(c.body.length > 0 && c.body.length <= 160, `${c.id} body is one short line`);
    assert.match(c.when.label, /^(Monday|Tuesday) \d\d:\d\d$/, `${c.id} when`);
    assert.ok(c.alt.length > 20, `${c.id} alt text`);
  }
});

test("the story runs forward in time: Monday then Tuesday, clocks never go back", () => {
  const minutes = CHAPTERS.map((c) => (c.when.day === "Tuesday" ? 1440 : 0) + Number(c.when.time.slice(0, 2)) * 60 + Number(c.when.time.slice(3)));
  for (let i = 1; i < minutes.length; i++) assert.ok(minutes[i] > minutes[i - 1], CHAPTERS[i].id);
  assert.equal(CHAPTERS[0].when.label, "Monday 08:12");
});

test("calls to action only in the first and last chapter", () => {
  assert.deepEqual(
    CHAPTERS.filter((c) => c.cta).map((c) => c.n),
    [1, 9],
  );
});

test("no made-up proof: no numbers dressed as stats, and the demo is labelled", () => {
  const all = CHAPTERS.map((c) => [c.title, c.body, ...(c.proof ?? [])].join(" ")).join(" ");
  assert.doesNotMatch(all, /\d+\s?%|\d+x |users|customers|rated/i);
  assert.ok(CHAPTERS.some((c) => c.demoNote));
});

test("panels fill their chapter exactly", () => {
  for (const c of CHAPTERS) {
    const r = panelRanges(c);
    assert.ok(Math.abs(r[0].p0 - c.start) < 1e-9, c.id);
    assert.ok(Math.abs(r.at(-1)!.p1 - c.end) < 1e-9, c.id);
    assert.equal(r[0].panel.kind, "main", `${c.id} opens on its headline card`);
  }
});

test("rest points show the headline card fully (not mid-fade)", () => {
  for (const c of CHAPTERS) {
    const main = panelRanges(c)[0];
    const local = (c.rest - main.p0) / (main.p1 - main.p0);
    assert.ok(local >= 0.15 && local <= 0.8, `${c.id} rest at ${local.toFixed(2)} of its main card`);
  }
});

test("beat labels land on the card they name", () => {
  const panelAt = (p: number) => {
    const c = chapterAt(p);
    return panelRanges(c).find((r) => p >= r.p0 && p < r.p1)!.panel;
  };
  assert.equal(panelAt(LABELS["ch5.wipe"]).kind, "chat");
  assert.equal(panelAt(LABELS["ch7.nudge"]).kind, "chat");
  assert.equal(panelAt(LABELS["ch7.beat"]).kind, "beat");
  const away = panelAt(LABELS["ch7.approve"]);
  assert.ok(away.kind === "chat" && away.chat === "away");
});

test("chapter 6 shows its four features one card at a time", () => {
  const ch6 = CHAPTERS[5];
  const features = panelRanges(ch6).filter((r) => r.panel.kind === "feature");
  assert.equal(features.length, ch6.features!.length);
  assert.deepEqual(
    features.map((r) => (r.panel.kind === "feature" ? r.panel.index : -1)),
    [0, 1, 2, 3],
  );
});

test("epilogue: six stations, equal slices of q, in page order", () => {
  assert.deepEqual(
    EPILOGUE.map((s) => s.id),
    ["trust", "how-1", "how-2", "how-3", "faq", "closer"],
  );
  assert.equal(stationRange("trust").start, 0);
  assert.equal(stationRange("closer").end, 1);
  for (const s of EPILOGUE) assert.ok(s.alt.length > 20 && s.when.label.startsWith(s.when.day), s.id);
  assert.equal(stationAt(0), null);
  assert.equal(stationAt(0.0001), "trust");
  assert.equal(stationAt(0.5), "how-3");
  assert.equal(stationAt(0.7), "faq");
  assert.equal(stationAt(1), "closer");
});

test("pageProgress: measured from the entry line, no gaps, last station ends at max scroll", () => {
  // Six 1000px stations laid back to back from y = 2000; a 1000px viewport (entry line 850px).
  const list = EPILOGUE.map((_, index) => ({ index, top: 2000 + index * 1000, height: 1000 }));
  const entry = 850;
  const max = 2000 + 6 * 1000 - 600; // the page bottoms out 600px before the last station's end
  const view = { entry, maxScroll: max };
  const q = (y: number) => pageProgress(y, list, view);
  assert.equal(q(0), 0);
  assert.equal(q(2000 - entry - 1), 0, "before the first card enters");
  assert.equal(q(2000 - entry), 0);
  assert.ok(Math.abs(q(2000 - entry + 500) - 0.5 / 6) < 1e-9, "middle of trust");
  assert.ok(Math.abs(q(3000 - entry) - 1 / 6) < 1e-9, "trust ends exactly where how-1 enters");
  assert.ok(Math.abs(q(3000 - entry + 250) - 1.25 / 6) < 1e-9, "quarter into how-1");
  assert.equal(q(max), 1, "q reaches 1 exactly at max scroll");
  assert.equal(q(max + 500), 1);
  let prev = 0;
  for (let y = 0; y <= max + 50; y += 3) {
    const v = q(y);
    assert.ok(v >= prev, `monotone at ${y}`);
    prev = v;
  }
  // Gaps between stations hold the finished station until the next one enters.
  const gappy = EPILOGUE.map((_, index) => ({ index, top: 2000 + index * 1200, height: 1000 }));
  assert.ok(Math.abs(pageProgress(2000 - entry + 1100, gappy, view) - 1 / 6) < 1e-9, "the gap holds");
});

test("auto-approval shows while the chat card is still fully on screen, after the form is ready", () => {
  const away = panelRanges(CHAPTERS[6]).find((r) => r.panel.kind === "chat" && r.panel.chat === "away")!;
  const local = (LABELS["ch7.approve"] - away.p0) / (away.p1 - away.p0);
  // The card starts fading at 0.76 of its panel (story-runtime.tsx); the result needs time before that.
  assert.ok(local >= 0.4 && local <= 0.58, `approves at ${local.toFixed(2)} of the panel`);
  assert.equal(sampleStory(LABELS["ch7.approve"] - 0.006).form, 1, "the form waits, filled, before the approval");
});

test("stacked layout: the chapter in view is the last one whose top passed the line", () => {
  assert.equal(chapterInView([80, 900, 1700], 450), 0);
  assert.equal(chapterInView([-700, 64, 900], 450), 1);
  assert.equal(chapterInView([-1500, -700, 449], 450), 2);
  assert.equal(chapterInView([600, 1400], 450), 0, "before the first chapter counts as the first");
});
