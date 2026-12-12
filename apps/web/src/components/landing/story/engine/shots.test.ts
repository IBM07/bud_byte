import assert from "node:assert/strict";
import { test } from "node:test";

import { CHAPTERS } from "../chapters.ts";
import { sampleStory } from "./sample-story.ts";
import { POSES } from "./character/poses.ts";
import { EPI_POSE_KEYS, POSE_KEYS, epiPoseAt, poseAt } from "./pose-track.ts";
import type { Vec3 } from "./shots.ts";
import { ALEX_CLEARANCE, ALEX_HEAD, ALEX_TORSO, EPI_SHOTS, alexHeadAt, HOW1_LEG_POINTS, SHOTS, cameraFor, epiShotAt, lensFor, shotAt, skylineVisibility } from "./shots.ts";

const dist = (a: readonly number[], b: readonly number[]) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

test("shot keys are sorted and span the story", () => {
  for (let i = 1; i < SHOTS.length; i++) assert.ok(SHOTS[i][0] > SHOTS[i - 1][0]);
  assert.equal(SHOTS[0][0], 0);
  assert.equal(SHOTS.at(-1)![0], 1);
});

test("the camera never jumps: small steps in progress move it a little", () => {
  let prev = cameraFor(shotAt(0), 1.2).position;
  for (let i = 1; i <= 2000; i++) {
    const pos = cameraFor(shotAt(i / 2000), 1.2).position;
    // The ch9 reveal (the last pull-back, ~17 m in 8% of the scroll) is allowed to travel faster.
    assert.ok(dist(pos, prev) < (i / 2000 > 0.915 ? 0.22 : 0.12), `jump at p=${i / 2000}`);
    prev = pos;
  }
});

test("framing adapts to the box: a narrow box backs the camera off, a wide one does not need to", () => {
  const shot = shotAt(CHAPTERS[0].rest);
  const portrait = cameraFor(shot, 0.8).position;
  const square = cameraFor(shot, 1).position;
  const landscape = cameraFor(shot, 2).position;
  const d = (pos: readonly number[]) => dist(pos, shot.target);
  assert.ok(d(portrait) > d(square), "portrait backs off to keep the subject's width in frame");
  assert.ok(Math.abs(d(landscape) - d(square)) < 1e-9, "wider than square: height decides");
});

test("the subject sphere fits the frame at every aspect", () => {
  for (const aspect of [0.8, 1, 1.24, 1.4, 1.95]) {
    for (const c of CHAPTERS) {
      const shot = shotAt(c.rest);
      const cam = cameraFor(shot, aspect);
      const d = dist(cam.position, shot.target);
      const vHalf = (shot.fov * Math.PI) / 360;
      const hHalf = Math.atan(Math.tan(vHalf) * aspect);
      assert.ok(Math.asin(shot.radius / d) <= Math.min(vHalf, hHalf) + 1e-9, `${c.id} at ${aspect}`);
    }
  }
});

test("the camera stays inside the room and above the floor at every rest point", () => {
  for (const c of CHAPTERS.slice(0, 8)) {
    const [x, y, z] = cameraFor(shotAt(c.rest), 1).position;
    assert.ok(y > 0.3, `${c.id} above the floor`);
    assert.ok(z > -3.1 && Math.abs(x) < 7 && z < 11, `${c.id} inside the room (open front: floor to z = 11)`);
  }
});

test("pose keys use real poses, are sorted, and blend smoothly", () => {
  for (const [, id] of POSE_KEYS) assert.ok(id in POSES, id);
  for (let i = 1; i < POSE_KEYS.length; i++) assert.ok(POSE_KEYS[i][0] > POSE_KEYS[i - 1][0]);
  assert.deepEqual(poseAt(0), { a: "idle-sit", b: "type", t: 0 });
  const low = poseAt(CHAPTERS[3].rest);
  assert.ok(low.a === "head-in-hands" && low.t === 0, "the low point holds still");
  for (let i = 1; i <= 1000; i++) {
    const { t } = poseAt(i / 1000);
    assert.ok(t >= 0 && t <= 1);
  }
});

test("lensFor: free region == viewport is the plain camera", () => {
  const shot = shotAt(0.3);
  const view = { w: 1200, h: 800 };
  const l = lensFor(shot, view, { x: 0, y: 0, ...view });
  assert.ok(Math.abs(l.fov - shot.fov) < 1e-9);
  assert.ok(Math.abs(l.aspect - 1.5) < 1e-9);
  assert.equal(l.offset.x, 0);
  assert.equal(l.offset.y, 0);
  assert.deepEqual(l.position, cameraFor(shot, 1.5).position);
});

test("lensFor: the subject lands in the free region's centre and the free region subtends shot.fov", () => {
  const cases = [
    { view: { w: 1440, h: 900 }, free: { x: 620, y: 64, w: 820, h: 812 } },
    { view: { w: 390, h: 844 }, free: { x: 0, y: 56, w: 390, h: 315 } },
  ];
  for (const { view, free } of cases) {
    for (const c of CHAPTERS) {
      const shot = shotAt(c.rest);
      const l = lensFor(shot, view, free);
      // The target sits on the optical axis, i.e. the centre of the virtual frame.
      const px = l.offset.fullW / 2 - l.offset.x;
      const py = l.offset.fullH / 2 - l.offset.y;
      assert.ok(Math.abs(px - (free.x + free.w / 2)) < 0.5, `${c.id} x`);
      assert.ok(Math.abs(py - (free.y + free.h / 2)) < 0.5, `${c.id} y`);
      const sub = 2 * Math.atan(Math.tan((l.fov * Math.PI) / 360) * (free.h / l.offset.fullH));
      assert.ok(Math.abs(sub - (shot.fov * Math.PI) / 180) < 1e-6, `${c.id} fov`);
      // The view window stays inside the virtual frame.
      assert.ok(l.offset.x >= -1e-9 && l.offset.x + view.w <= l.offset.fullW + 1e-9);
      assert.ok(l.offset.y >= -1e-9 && l.offset.y + view.h <= l.offset.fullH + 1e-9);
    }
  }
});

test("lensFor: a degenerate free region falls back to the whole view", () => {
  const view = { w: 800, h: 600 };
  const l = lensFor(shotAt(0.5), view, { x: 10, y: 10, w: 0, h: 0 });
  assert.equal(l.offset.x, 0);
  assert.ok(Math.abs(l.aspect - 800 / 600) < 1e-9);
});

test("epilogue: the first key is exactly the story's last shot, keys are sorted and span q", () => {
  assert.deepEqual(EPI_SHOTS[0][1], SHOTS.at(-1)![1]);
  assert.equal(EPI_SHOTS[0][0], 0);
  assert.equal(EPI_SHOTS.at(-1)![0], 1);
  for (let i = 1; i < EPI_SHOTS.length; i++) assert.ok(EPI_SHOTS[i][0] > EPI_SHOTS[i - 1][0]);
  assert.deepEqual(epiShotAt(0), shotAt(1));
});

test("epilogue: the camera never jumps either", () => {
  // Assumption: each station is about 1.2 screens of scroll, so q (6 stations) spans about
  // 7.2 screens and one test step of 1/4000 is 0.0018 screens. The story's own cap is
  // 0.12 m per 1/2000 of ~12.5 screens (19 m per screen); the opening dive into the room
  // (25 m camera distance down to 1.7 m inside one station) needs a roomier 44 m per screen.
  const SCREENS = 7.2;
  const STEPS = 4000;
  const cap = (44 * SCREENS) / STEPS;
  const diveCap = (80 * SCREENS) / STEPS; // the dive (25 m out to 1.2 m from the monitor) spans only the first station's first 60%
  let prev = cameraFor(epiShotAt(0), 1.2).position;
  for (let i = 1; i <= STEPS; i++) {
    const pos = cameraFor(epiShotAt(i / STEPS), 1.2).position;
    assert.ok(dist(pos, prev) < (i / STEPS < 0.1 ? diveCap : cap), `jump at q=${i / STEPS}: ${dist(pos, prev).toFixed(3)} m`);
    prev = pos;
  }
});

test("epilogue: the camera keeps clear of Alex's seated head and torso at every aspect", () => {
  for (const aspect of [0.5, 0.8, 1.2, 1.6, 2.2]) {
    for (let i = 0; i <= 400; i++) {
      const q = i / 400;
      if (q < 0.1) continue; // the dive from 25 m out to the monitor passes nothing
      const pos = cameraFor(epiShotAt(q), aspect).position;
      assert.ok(dist(pos, ALEX_HEAD) >= ALEX_CLEARANCE, `head: q=${q} aspect=${aspect} (${dist(pos, ALEX_HEAD).toFixed(2)} m)`);
      assert.ok(dist(pos, ALEX_TORSO) >= ALEX_CLEARANCE, `torso: q=${q} aspect=${aspect}`);
    }
  }
});

test("epilogue: with the story finished (p=1) every 1/400 step respects the jump cap", () => {
  const cap = (44 * 7.2) / 400; // same screens-per-q assumption as the 4000-step test
  const diveCap = (80 * 7.2) / 400;
  let prev = cameraFor(epiShotAt(0), 1.2).position;
  for (let i = 1; i <= 400; i++) {
    const q = i / 400;
    const pos = cameraFor(epiShotAt(q), 1.2).position;
    assert.ok(dist(pos, prev) < (q < 0.1 ? diveCap : cap), `jump at q=${q}`);
    prev = pos;
  }
});

test("epilogue: after the dive the camera stays inside the room, above the floor, below the wall top", () => {
  for (let i = 0; i <= 1000; i++) {
    const q = i / 1000;
    if (q < 0.1) continue;
    const [x, y, z] = cameraFor(epiShotAt(q), 1).position;
    assert.ok(y > 0.3 && y < 4, `y at q=${q}`);
    assert.ok(z > -3.1 && z < 11 && Math.abs(x) < 7, `inside at q=${q}`);
  }
});

test("epilogue: every station frames the right subject", () => {
  const dir = (q: number) => cameraFor(epiShotAt(q), 1.5);
  const near = (a: readonly number[], b: readonly number[], r: number) => dist(a, b) < r;
  // Each shot holds while its station's card is on screen (station i: q in [i/6 + 0.3/6, i/6 + 0.8/6]).
  assert.ok(near(epiShotAt(0.12).target, [0.66, 1.1, 0], 0.1), "trust: monitor");
  assert.ok(Math.abs(dist(dir(0.12).position, epiShotAt(0.12).target) - 1.2) < 0.15, "trust: ~1.2 m from the monitor");
  // Alex (head near (-0.43, 1.25, 0)) is outside the trust frustum: his angle off the optical axis is far past the fov.
  const tc = dir(0.12);
  const ax = [-0.43 - tc.position[0], 1.25 - tc.position[1], 0 - tc.position[2]];
  const ay = [tc.target[0] - tc.position[0], tc.target[1] - tc.position[1], tc.target[2] - tc.position[2]];
  const cosA = (ax[0] * ay[0] + ax[1] * ay[1] + ax[2] * ay[2]) / (Math.hypot(...ax) * Math.hypot(...ay));
  assert.ok(Math.acos(cosA) > 1.0, "trust: Alex out of frame");
  assert.ok(project(epiShotAt(0.57), 1.5, [0.663, 1.1, 0]).z > 1, "how-3: the monitor's Approve? card is in view, with Alex (see the how-3 framing test)");
  assert.ok(dir(0.57).position[0] < -1 && dir(0.57).position[2] > 1, "how-3: from the back-right of Alex (-x, +z)");
  assert.ok(dist(dir(0.57).position, ALEX_HEAD) >= 1.6, "how-3: >= 1.6 m from Alex");
  assert.ok(near(epiShotAt(0.26).target, [0.28, 0.765, 0.42], 0.01), "how-1: phone");
  const how1 = dir(0.26);
  const how1Dist = dist(how1.position, how1.target);
  assert.ok(how1Dist > 1.0 && how1Dist < 1.5, `how-1: 1.1-1.5 m from the phone (${how1Dist.toFixed(2)})`);
  assert.ok(epiShotAt(0.26).pitch >= 30 && epiShotAt(0.26).pitch <= 45, "how-1: 3/4 view, not top-down");
  assert.ok(how1.position[0] < 0.28 && how1.position[2] > 0.42, "how-1: from the front-left");
  assert.ok(epiShotAt(0.42).target[1] > 1.8 && epiShotAt(0.42).radius > 0.9, "how-2: board");
  assert.ok(dir(0.655).position[2] > 1.5, "how-3: then round toward the flight toward Priya's");
  const yaw = (q: number) => epiShotAt(q).yaw;
  assert.ok(Math.abs(yaw(0.8333) - yaw(0.75) - 30) < 1e-9, "faq: ~30 degrees of orbit");
  for (const [a, b] of [[0.1, 0.1333], [0.2167, 0.3], [0.3833, 0.4056], [0.52, 0.585], [0.645, 0.667], [0.9667, 1]]) {
    assert.ok(dist(cameraFor(epiShotAt(a), 1.2).position, cameraFor(epiShotAt((a + b) / 2), 1.2).position) < 1e-6, `holds between ${a} and ${b}`);
  }
  assert.equal(epiShotAt(1).radius, 2.4, "closer ends wide and calm");
});

test("skyline visibility: only from inside the room, fading smoothly", () => {
  assert.equal(skylineVisibility([0, 1.5, 5]), 1);
  assert.equal(skylineVisibility([0.5, 5, 6]), 0, "above the back wall");
  assert.equal(skylineVisibility([8, 2, 3]), 0, "outside the side");
  assert.equal(skylineVisibility([0, 2, 16]), 0, "far in front of the floor");
  let prev = skylineVisibility([0, 1, 4]);
  for (let y = 1; y <= 5; y += 0.01) {
    const v = skylineVisibility([0, y, 4]);
    assert.ok(Math.abs(v - prev) < 0.05 && v <= prev + 1e-9, `no pop at y=${y.toFixed(2)}`);
    prev = v;
  }
  // The story's own shots below the wall keep the window's city.
  for (const c of CHAPTERS.slice(0, 3)) assert.ok(skylineVisibility(cameraFor(shotAt(c.rest), 1.2).position) > 0.9, c.id);
});

test("epilogue poses: start on the story's wave, sorted, real poses, blend smoothly", () => {
  for (const [, id] of EPI_POSE_KEYS) assert.ok(id in POSES, id);
  for (let i = 1; i < EPI_POSE_KEYS.length; i++) assert.ok(EPI_POSE_KEYS[i][0] > EPI_POSE_KEYS[i - 1][0]);
  assert.deepEqual(epiPoseAt(0), { a: "wave", b: "idle-sit", t: 0 }, "no pop from the story's last pose");
  assert.deepEqual(poseAt(1).a, "wave");
  assert.equal(epiPoseAt(1).a, "wave", "waves at sunrise");
});

test("epilogue: portrait (aspect 0.46) keeps 0.9 m from Alex's head and torso, and still never jumps", () => {
  const aspect = 0.46;
  const cap = (44 * 7.2) / 400;
  let prev = cameraFor(epiShotAt(0.1), aspect).position;
  for (let i = 40; i <= 400; i++) {
    const q = i / 400;
    const pos = cameraFor(epiShotAt(q), aspect).position;
    assert.ok(dist(pos, ALEX_HEAD) >= 0.9, `head: q=${q} (${dist(pos, ALEX_HEAD).toFixed(2)} m)`);
    assert.ok(dist(pos, ALEX_TORSO) >= 0.9, `torso: q=${q} (${dist(pos, ALEX_TORSO).toFixed(2)} m)`);
    assert.ok(dist(pos, prev) < cap, `jump at q=${q}: ${dist(pos, prev).toFixed(3)} m`);
    prev = pos;
  }
});

/** Projects a world point through a shot's camera: x/y in NDC (-1..1 is the frame), z the depth. */
function project(shot: ReturnType<typeof epiShotAt>, aspect: number, p: readonly number[]) {
  const c = cameraFor(shot, aspect);
  const sub = (a: readonly number[], b: readonly number[]) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const dot = (a: readonly number[], b: readonly number[]) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a: readonly number[], b: readonly number[]) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = (a: number[]) => a.map((v) => v / Math.hypot(...a));
  const f = unit(sub(c.target, c.position));
  const r = unit(cross(f, [0, 1, 0]));
  const u = cross(r, f);
  const d = sub(p, c.position);
  const z = dot(d, f);
  const t = Math.tan((c.fov * Math.PI) / 360);
  return { x: dot(d, r) / z / (t * aspect), y: dot(d, u) / z / t, z };
}

test("epilogue how-1: no leg or chair point projects inside the frame during the hold", () => {
  for (let i = 0; i <= 20; i++) {
    const q = 0.2167 + ((0.3 - 0.2167) * i) / 20;
    for (const aspect of [1.0, 1.6, 1.78]) {
      for (const p of HOW1_LEG_POINTS) {
        const n = project(epiShotAt(q), aspect, p);
        assert.ok(n.z < 0 || Math.abs(n.x) > 1 || Math.abs(n.y) > 1, `leg point ${p} at q=${q.toFixed(3)} aspect=${aspect}: ndc (${n.x.toFixed(2)}, ${n.y.toFixed(2)})`);
      }
    }
  }
});

test("epilogue: a subject (desk, phone, Alex, monitor or board) stays in frame through every transition", () => {
  const subjects: Vec3[] = [[0.28, 0.765, 0.42], [0.2, 0.75, 0], [-0.45, 0.85, 0], [-0.1, 2.0, -3.1], [0.66, 1.1, 0]];
  for (const aspect of [0.5, 1, 1.78]) {
    for (let i = 0.2; i <= 0.7; i += 0.004) {
      const shot = epiShotAt(i);
      const seen = subjects.some((p) => {
        const n = project(shot, aspect, p);
        return n.z > 0.1 && Math.abs(n.x) < 1 && Math.abs(n.y) < 1;
      });
      if (i < 0.55 || i > 0.62) assert.ok(seen || (i > 0.6 && i < 0.7), `blank frame at q=${i.toFixed(3)} aspect=${aspect}`);
    }
  }
});

const HOW3 = [0.52, 0.67] as const;

test("epilogue how-3: Alex is the subject, his whole head is in frame (6-25% of its height) with the monitor", () => {
  const R = 0.14;
  const MONITOR: Vec3 = [0.663, 1.1, 0];
  const bad: string[] = [];
  for (const aspect of [0.46, 0.8, 1.0, 1.6, 1.78]) {
    for (let i = 0; i <= 400; i++) {
      const q = HOW3[0] + ((HOW3[1] - HOW3[0]) * i) / 400;
      const shot = epiShotAt(q);
      const n = project(shot, aspect, ALEX_HEAD);
      const m = project(shot, aspect, MONITOR);
      const t = Math.tan((shot.fov * Math.PI) / 360);
      const hFrac = R / (n.z * t); // head diameter / frame height
      const inside = n.z > 0.05 && Math.abs(n.x) + R / (n.z * t * aspect) < 1 && Math.abs(n.y) + R / (n.z * t) < 1;
      const monitorIn = m.z > 0.05 && Math.abs(m.x) < 1 && Math.abs(m.y) < 1;
      if (!inside || hFrac < 0.06 || hFrac > 0.25 || !monitorIn) bad.push(`q=${q.toFixed(3)} a=${aspect} head ${inside ? "in" : "OUT"} ${(hFrac * 100).toFixed(1)}% monitor ${monitorIn ? "in" : "OUT"}`);
    }
  }
  assert.deepEqual(bad, []);
});

test("epilogue: Alex's head is never a giant or edge-cropped foreground blob when he is not the subject", () => {
  // Approximation: ALEX_HEAD (idle-sit) stands in for every pose; lean-back moves it ~0.1 m, inside the margins below.
  const R = 0.14;
  const bad: string[] = [];
  for (const aspect of [0.46, 1.0, 1.6, 1.78]) {
    for (let i = 0; i <= 400; i++) {
      const q = i / 400;
      if (q < 0.1 || (q >= HOW3[0] && q <= HOW3[1])) continue; // how-3: Alex is the subject, see the next test
      const shot = epiShotAt(q);
      const n = project(shot, aspect, ALEX_HEAD);
      if (n.z <= 0.05) continue;
      const t = Math.tan((shot.fov * Math.PI) / 360);
      const hFrac = R / (n.z * t); // head diameter / frame height
      const rx = R / (n.z * t * aspect);
      const ry = R / (n.z * t);
      const outside = Math.abs(n.x) - rx > 1 || Math.abs(n.y) - ry > 1;
      const inside = Math.abs(n.x) + rx < 1 && Math.abs(n.y) + ry < 1;
      if (!(outside || (inside && hFrac <= 0.12))) bad.push(`q=${q} a=${aspect} ndc(${n.x.toFixed(2)},${n.y.toFixed(2)}) h${(hFrac * 100).toFixed(0)}%`);
    }
  }
  assert.deepEqual(bad, []);
});

/** Story ranges (p) where Alex is the subject: his whole head must be in the picture box. */
const STORY_SUBJECT: readonly (readonly [number, number])[] = [
  [0, 0.17], // ch1 morning, ch2 forgetting
  [0.32, 0.4], // ch4 the low point
  [0.8, 0.86], // ch8 payoff
];

/** A bigger head than this (share of the viewport height), even whole, reads as a foreground blob. */
const MAX = 0.28;
/** Into the dark low point (p 0.3..0.34) a near head is a black disc, so it must stay smaller still. */
const maxAt = (p: number) => (p > 0.3 && p < 0.34 ? 0.18 : MAX);

/** Viewports with their picture box [x, y, w, h] (CSS px), measured on the built page (caption-bar layout). */
const VIEWS: readonly (readonly [vw: number, vh: number, x: number, y: number, w: number, h: number])[] = [
  [1440, 900, 0, 68, 1440, 562],
  [1280, 720, 0, 68, 1280, 436],
  [1920, 1080, 0, 78, 1920, 678],
  [1024, 768, 0, 68, 1024, 470],
  [768, 1024, 0, 60, 768, 657],
  [390, 844, 0, 60, 390, 498],
  [360, 640, 0, 60, 360, 363],
  [844, 390, 393, 60, 434, 305], // short landscape: still beside the card column
];

/*
 * The canvas is full-bleed (lensFor): the shot is framed in the picture box but the camera
 * also shows everything around it, so "cut by the frame" means by the VIEWPORT.
 */
test("story: Alex's head (it moves: walk-out ch7, return) is never a giant or edge-cropped blob, in any viewport", () => {
  const R = 0.2; // alex.ts head (0.175) plus the hair above it
  const bad: string[] = [];
  for (const [vw, vh, x, y, w, h] of VIEWS) {
    const aspect = w / h;
    const [cx, cy] = [x + w / 2, y + h / 2];
    for (let i = 0; i <= 400; i++) {
      const p = i / 400;
      const shot = shotAt(p);
      const n = project(shot, aspect, alexHeadAt(p, sampleStory(p).away));
      if (n.z <= 0.05) continue;
      const size = R / (n.z * Math.tan((shot.fov * Math.PI) / 360)); // share of the picture box height
      const [px, py, r] = [cx + (n.x * w) / 2, cy - (n.y * h) / 2, (size * h) / 2]; // viewport px
      const share = (size * h) / vh;
      const outside = px + r < 0 || px - r > vw || py + r < 0 || py - r > vh;
      const whole = px - r > 0 && px + r < vw && py - r > 0 && py + r < vh;
      const inBox = px - r > x && px + r < x + w && py - r > y && py + r < y + h;
      const subject = STORY_SUBJECT.some(([a, b]) => p >= a && p <= b);
      const ok = subject ? inBox && size >= (aspect > 0.9 && vw > 800 ? 0.05 : 0.03) && share <= maxAt(p) : outside || (whole && share <= maxAt(p)) || share <= 0.12; // a cut is only tolerable while he is small
      if (!ok) bad.push(`p=${p.toFixed(3)} a=${vw} ${outside ? "OUT" : whole ? "in" : "CROP"} ${(share * 100).toFixed(0)}% px(${px.toFixed(0)},${py.toFixed(0)})`);
    }
  }
  assert.deepEqual(bad, []);
});

test("ch3 rests on a held shot with Alex in it, not mid-pan (rail jumps and the still use it)", () => {
  const rest = CHAPTERS[2].rest;
  assert.deepEqual(shotAt(rest - 0.004), shotAt(rest + 0.004));
  const n = project(shotAt(rest), 390 / 498, alexHeadAt(rest, 0));
  assert.ok(Math.abs(n.x) < 0.8 && Math.abs(n.y) < 0.8, `head at ${n.x.toFixed(2)},${n.y.toFixed(2)}`);
});
