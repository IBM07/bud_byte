import { POSES, type Pose, type PoseId } from "./character/poses.ts";
import { poseAt } from "./pose-track.ts";
import { lerp, smoothstep } from "./tracks.ts";

/*
 * Camera shots (spec §4 camera path), as data. A shot says WHAT must be in frame, not
 * where the camera stands: a target point, a direction to look from (yaw/pitch), and a
 * subject radius. `cameraFor` turns that into a position for any picture box shape, so
 * the same shot frames correctly in a 0.8 portrait box and a 2.0 landscape box with no
 * per-device tuning (owner rule: phone framing is designed, never a cropped desktop shot).
 *
 * World: metres, y up. Alex sits at the origin facing +x; back wall at z = -3.2. The room
 * is an open-front diorama: the floor runs to z = +11 so wide shots stay grounded.
 * Yaw 0 looks from +z toward -z; positive yaw swings the camera toward +x.
 */

const rad = (d: number) => (d * Math.PI) / 180;

export type Vec3 = readonly [number, number, number];

export type Shot = {
  target: Vec3;
  /** Degrees. */
  yaw: number;
  pitch: number;
  /** Radius (m) of the sphere around target that must stay in frame. */
  radius: number;
  /** Vertical field of view, degrees. */
  fov: number;
};

export type ShotKey = readonly [p: number, shot: Shot];

const S = (target: Vec3, yaw: number, pitch: number, radius: number, fov = 34): Shot => ({ target, yaw, pitch, radius, fov });

/** Keyframes. Between keys every component eases (cubic in-out), so the camera settles. */
export const SHOTS: readonly ShotKey[] = [
  // ch1 the morning: a poster frame. Low (7 deg), long lens (29), tight (r 1.3), and the
  // target sits down-left of Alex so his head lands on the upper-right thirds crossing; the
  // clock (left) and the window light (right) stay behind him. Holds to p 0.012 (the idle
  // push-in in create-world plays here), then in to Alex.
  [0, S([-0.89, 0.75, 0.19], 22, 7, 1.3, 29)],
  [0.012, S([-0.89, 0.75, 0.19], 22, 7, 1.3, 29)],
  [0.05, S([0.05, 1.12, -0.05], 28, 12, 1.05)],
  [0.075, S([0.05, 1.15, -0.05], 26, 11, 1.0)],
  // ch2 forgetting: tilt up and back so the thoughts above Alex's head read.
  [0.11, S([-0.35, 1.75, 0.2], 20, 8, 1.25)],
  [0.15, S([-0.35, 1.8, 0.2], 14, 6, 1.25)],
  [0.175, S([0.087, 1.302, -0.237], 47.467, 10.099, 1.522, 40.428)], // pulls wide on the way out, so Alex leaves the frame small
  // ch3 consequences, three handheld beats on one rail:
  // (a) the 11:00 has started; the chair facing us is Alex's, empty.
  [0.19, S([2.1568, 0.9705, -1.403], 7.1685, 12.6439, 1.2874, 42.3214)], // waypoint (searched against the story head test)
  [0.2, S([2.75, 0.8, -1.95], 8, 14, 1.05, 40)],
  [0.211, S([2.75, 0.8, -1.95], 2, 13, 1.0, 40)],
  [0.224, S([2.7399, 0.9668, -0.852], -10.5302, 13.2478, 1.0113, 42.6459)], // waypoint: Alex enters the frame whole
  [0.233, S([1.758, 1.156, -0.141], -2.425, 17.587, 1.03, 42.209)], // waypoint (searched against the story head test)
  // (b) over Alex's shoulder: the inbox climbing, sticky notes piling up.
  [0.242, S([0.198, 1.265, -0.006], 4.327, 21.678, 1.026, 42.514)],
  [0.257, S([0.198, 1.265, -0.006], 4.327, 21.678, 1.026, 42.514)],
  // (c) the plane lands on Priya's desk, the manager in the door, Alex turns.
  [0.268, S([-1.6417, 1.2946, -0.5322], 9.7528, 15.7643, 1.1761, 44)], // waypoint (searched against the story head test)
  [0.279, S([-3.2418, 1.1773, -1.9109], 29.4392, 12.9382, 1.2471, 42.6032)],
  [0.303, S([-3.2418, 1.1773, -1.9109], 29.4392, 12.9382, 1.2471, 42.6032)],
  [0.308, S([-3.0364, 1.6404, -1.407], 37.6344, 13.7661, 1.0839, 39.0915)], // waypoint (searched against the story head test)
  [0.313, S([-2.2486, 1.9937, -1.0105], 28.535, 11.597, 1.1584, 43.6944)], // waypoint (searched against the story head test)
  [0.318, S([-1.4501, 2.076, -1.1295], 24.1187, 15.5423, 1.2001, 43.811)], // waypoint (searched against the story head test)
  [0.322, S([-1.293, 1.016, -0.356], 30.843, 30.262, 1.212, 44)], // waypoint: no giant head on the way back to the desk
  // ch4 the low point: low and close, still. The target sits between slumped Alex and the
  // lamp's pool so he reads inside it (a high 46 deg view lost him in the dark).
  [0.34, S([0.15, 0.88, -0.2], 43, 30, 1.12)],
  [0.39, S([0.15, 0.88, -0.2], 43, 30, 1.12)],
  [0.4, S([0.455, 0.87, -0.09], 26.95, 40.065, 0.91, 34.003)], // waypoint up from the low point
  // ch5 discovery: pulled back first so desk, crumpled paper and phone read together, then
  // down onto the phone and back out as the room clears.
  [0.407, S([0.406, 0.475, -0.1352], 34.6348, 47.2477, 0.8429, 36.1899)], // waypoint (searched against the story head test)
  [0.41, S([0.7176, 0.2794, 0.891], 56.0733, 57.5671, 0.6671, 35.5353)],
  [0.421, S([0.6, 0.72, 0.35], 13.727, 63.983, 0.35, 35.697)], // waypoint down onto the phone
  [0.432, S([0.28, 0.77, 0.42], 20, 78, 0.12)], // into the phone: the chat fills the frame
  [0.446, S([0.28, 0.77, 0.42], 20, 80, 0.108)],
  [0.457, S([0.513, 0.82, 0.98], 21.237, 68.301, 0.25, 30.806)], // waypoint out of the phone, past Alex without framing him half
  [0.472, S([1.1052, 0.2551, 1.0049], 23.2839, 45.9116, 0.7614, 34.6493)], // waypoint (searched against the story head test)
  [0.482, S([0.934, 0.415, 0.714], 28.81, 21.92, 0.933, 35.82)], // waypoint (searched against the story head test)
  [0.502, S([0.216, 1.044, -0.62], 33.792, 18.023, 1.6, 34.5)],
  // ch6 recall: Alex in front, the memory board on the wall behind.
  [0.55, S([0.1, 1.55, -1.3], 12, 10, 1.75, 34)],
  [0.612, S([0.05, 1.6, -1.4], 8, 9, 1.7, 34)], // holds on the board through the four features
  // ch7 the turnaround: the nudge on the phone, Alex walks out of the door, and the PC
  // (Alex's chair empty) fills in the form and waits for the OK from the phone.
  [0.662, S([0.111, 0.88, 0.36], 5.352, 24.327, 0.951, 36.95)],
  [0.688, S([0.111, 0.88, 0.36], 5.352, 24.327, 0.951, 36.95)],
  [0.696, S([-1.2, 0.93, -0.7], 16.7, 20.294, 1.02, 37.183)], // waypoint: Alex walks out whole, never cropped close
  [0.705, S([-2.8, 1.0, -2.0], 20, 11, 1.6, 44)],
  [0.713, S([-2.8, 1.0, -2.0], 18, 11, 1.6, 44)],
  [0.738, S([0.5, 1.03, 0.02], -27, 22, 0.48, 28)],
  [0.749, S([0.5, 1.03, 0.02], -28, 23, 0.5, 28)],
  // ch8 payoff: a slow arc in golden light, tight (Alex ~40% of the frame height).
  [0.782, S([0.15, 1.068, 0.026], 1.045, 14.469, 1.209, 36.911)], // waypoint (searched against the story head test)
  [0.812, S([0.2, 1.1, -0.2], 46, 14, 1.35, 36)],
  [0.86, S([0.2, 1.1, -0.35], 54, 10, 1.5, 36)],
  // ch9 invitation: a calm drift out first, then the big pull-back over the last stretch
  // only (a reveal, not drift).
  [0.915, S([0.25, 1.1, -0.4], 50, 12, 2.3, 36)],
  [1, S([0.5, 1.0, -0.8], 36, 34, 6.5)],
];

/*
 * The epilogue's cameras, keyed by page progress q (stations: trust 0..1/6, how-1, how-2,
 * how-3, faq, closer). q is measured from each station's ENTRY line (chapters.ts
 * pageProgress), so station i's card arrives at q = i/6: its shot is fully in place by ~30%
 * of the station and holds to ~80%, and the move to the next shot spans the rest of it plus
 * the next station's first 30% (while one card hands over to the next). The first key IS
 * the last SHOTS key (no jump at the hand-over); the trust shot is the long dive into the
 * room, so it gets 60% of its station to arrive. Positions are copied from props/office.ts
 * (OFFICE and BOARD_SLOTS), which can't be imported here because it pulls in three.
 */
const LAST = SHOTS[SHOTS.length - 1][1];
export const EPI_SHOTS: readonly ShotKey[] = [
  [0, LAST],
  // trust: one long dive in (a single ease keeps the speed even), then ~1.1 m from Alex's
  // monitor (screen faces -x), centred, from the front-left through an 18 deg lens (a wider one
  // showed the void past the open side of the diorama on desktop). The camera stands beside Alex's
  // shoulder line, so he is far outside the frustum and the tier rows own the frame.
  [0.1, S([0.663, 1.115, 0], -34, 5, 0.155, 18)],
  [0.1333, S([0.663, 1.115, 0], -34, 5, 0.155, 18)],
  // how-1: the phone on the desk (OFFICE.phone) from the front-left, ~1.1 m away at 36 deg
  // down, through a tight 16 deg lens: Alex (x -0.48, facing +x) and his chair sit behind and
  // left of the camera, and no leg or chair point (HOW1_LEG_POINTS) projects inside the frame
  // at aspects 1.0, 1.6 and 1.78 through the hold. Searched numerically: the wide 34 deg lens
  // could not push the tucked legs out of a 1.6+ frame. The trust shot ends near
  // (-0.13, 1.2, 0.9), so the move between them is short.
  [0.2167, S([0.28, 0.765, 0.42], -55, 36, 0.135, 16)],
  [0.3, S([0.28, 0.765, 0.42], -55, 36, 0.135, 16)],
  // how-2: the memory board, near square-on from just right of centre so it sits mid-picture. Alex is
  // never the subject here: his head (ALEX_HEAD, 0.14 m) must be fully outside the frame
  // or a small (<= 12% of frame height) whole head, never an edge-cropped giant (tested at
  // aspects 0.46..1.78). Waypoints below were searched numerically against that test, the
  // never-jump cap, clearance and subject-in-frame tests. The way out of how-1 first looks
  // across the desk to the right (Alex out of frame), then swings wide before the board;
  // the way on to the monitor rises high over the desk.
  [0.31, S([0.4, 0.78, 0.3], -10, 32, 0.3, 28)], // opens the lens off the phone so a subject stays in frame (portrait) on the way to how-2
  [0.32, S([1.41, 1.82, 0.46], 12.74, 11.98, 0.3)],
  [0.345, S([1.26, 2.62, -1.84], 55.22, 19.64, 0.52)],
  [0.3833, S([-0.06, 1.9, -3.12], 20, 11, 1)],
  [0.4056, S([-0.06, 1.9, -3.12], 20, 11, 1)],
  // The way from the board to how-3: a waypoint high over the desk (searched numerically
  // against the head, jump, clearance and subject tests), so no giant head ever sweeps in.
  [0.4925, S([0.12, 3.68, 0.78], 3.31, 7.47, 0.35)],
  // how-3: Alex is the SUBJECT here (tested: his whole head in frame, 6-25% of the frame
  // height, the monitor in frame too, at every aspect). A 3/4 over-the-shoulder from the
  // back-right (Alex faces +x, the camera stands at -x / +z, >= 1.6 m away), so we see Alex
  // working and the monitor's Approve? card at once. Held to the click (q 0.585), then it
  // eases round a little so the lime plane's flight toward Priya (-x) crosses the frame.
  [0.52, S([-1.67, 2.0, 2.51], -33.7, 18.86, 0.514)],
  [0.585, S([-1.67, 2.0, 2.51], -33.7, 18.86, 0.514)],
  [0.645, S([-0.92, 1.76, 1.54], -20.1, 27.4, 0.716)],
  [0.667, S([-0.92, 1.76, 1.54], -20.1, 27.4, 0.716)],
  // faq: night, a slow orbit round the desk (yaw +30 across the station, one smooth ease).
  [0.75, S([0.2, 1.0, -0.1], 20, 14, 2.0)], // arrives a bit later so the wide portrait move stays under the jump cap
  [0.8333, S([0.2, 1.0, -0.1], 50, 14, 2.0)],
  // closer: the door and the desk as Alex walks in, then a calm wide composition that holds.
  [0.8833, S([-2.2, 1.0, -1.6], 28, 12, 2.6, 38)],
  [0.9667, S([-0.6, 1.0, -0.6], 22, 14, 2.4, 38)],
  [1, S([-0.6, 1.0, -0.6], 22, 14, 2.4, 38)],
];

/**
 * Alex's seated head centre (m): OFFICE.alex (-0.48, 0, 0) plus the idle-sit pose (hips 0.52,
 * chest +0.07, head joint +0.52, head sphere +0.19, leaning slightly toward the monitor).
 * The epilogue camera keeps well clear of it (a head at arm's length fills the frame).
 */
export const ALEX_HEAD: Vec3 = [-0.43, 1.25, 0];
/** Alex's seated torso centre, same source. */
export const ALEX_TORSO: Vec3 = [-0.45, 0.85, 0];
/** Closest the epilogue camera may come to ALEX_HEAD / ALEX_TORSO (m). */
export const ALEX_CLEARANCE = 0.55;

/**
 * World points (m) of Alex's legs and chair in the `lean-back` pose, for the how-1 framing
 * test: NONE may project inside the frame during the how-1 hold.
 * Derivation (character/alex.ts + character/poses.ts): the character faces local +z, which
 * stands at world +x (OFFICE.alex = (-0.48, 0, 0)), so local (x, y, z) -> world (-0.48 + z, y, -x).
 * Hips are 0.52 high; thigh joints at hips + (+-0.1, -0.04, 0), so world z = -+0.1. Thigh rotation
 * x = -75 swings the leg forward: the knee joint is 0.43 m down the thigh, i.e. local (y, z) =
 * (-0.43 cos 75, +0.43 sin 75) = (-0.111, +0.415) from the thigh joint -> knee (-0.065, 0.369, +-0.1).
 * The shin's total x rotation is -75 + 100 = +25; the foot box sits at shin-local (y, z) =
 * (-0.42, +0.05), which rotated by 25 deg is (-0.402, -0.132) -> foot (-0.197, -0.033, +-0.1).
 * (The old points put the knee at y 0.52 and the foot at y 0.08.) Mid-thigh / mid-shin points
 * and the chair (seat 0.46 x 0.46 at y 0.475 centred x -0.5; back plane at x = -0.72, y 0.56-1.04
 * after the chair's -90 deg turn) are included because they filled the old frame too.
 */
const sides = [1, -1] as const;
export const HOW1_LEG_POINTS: readonly Vec3[] = sides.flatMap((s): Vec3[] => [
  [-0.065, 0.369, 0.1 * s], // knee
  [-0.197, -0.033, 0.1 * s], // foot
  [-0.27, 0.45, 0.1 * s], // mid-thigh
  [-0.13, 0.18, 0.1 * s], // mid-shin
  [-0.48, 0.52, 0.15 * s], // hip
  [-0.27, 0.475, 0.23 * s], // seat front corner
  [-0.73, 0.475, 0.23 * s], // seat back corner
  [-0.72, 1.04, 0.22 * s], // chair back, top
  [-0.72, 0.6, 0.22 * s], // chair back, bottom
]);

/**
 * Alex's head centre in the STORY as a function of p (his pose, pose-track.ts) and `away`
 * (sample-story.ts: 0 seated, 0.15 standing, 1 out of the door). Seated, it follows the
 * pose: a slump carries the head up to 0.4 m forward and 0.2 m down from ALEX_HEAD, which a
 * fixed point misses. Joint offsets from character/alex.ts (hips -> chest 0.07 -> neck 0.52
 * -> head centre 0.19), forward lean only. Walking mirrors create-world's PATH.
 */
const WALK_PATH: readonly (readonly [number, number])[] = [
  [-0.63, 0.25],
  [-1.4, 0.45],
  [-3.2, -0.25],
  [-3.6, -2.5],
  [-3.6, -3.7],
];

/** Seated or standing-up head: forward (world +x) and height from one pose's data. */
function poseHead(id: PoseId): readonly [x: number, y: number] {
  const { joints, hipsY } = POSES[id] as Pose;
  const chest = rad(joints.chest?.[0] ?? 0);
  const neck = chest + rad(joints.head?.[0] ?? 0);
  return [0.52 * Math.sin(chest) + 0.19 * Math.sin(neck), hipsY + 0.07 + 0.52 * Math.cos(chest) + 0.19 * Math.cos(neck)];
}

export function alexHeadAt(p: number, away = 0): Vec3 {
  const { a, b, t } = poseAt(p);
  const ha = poseHead(a);
  const hb = poseHead(b);
  const seated: Vec3 = [-0.48 + lerp(ha[0], hb[0], t), lerp(ha[1], hb[1], t), 0];
  if (away <= 0) return seated;
  const up = smoothstep(0, 0.15, away);
  const walk = smoothstep(0.15, 1, away);
  const stand = poseHead("stand")[1];
  if (walk <= 0) return [lerp(seated[0], -0.63, up), lerp(seated[1], stand, up), 0.25 * up];
  const segs = WALK_PATH.slice(1).map((pt, i) => Math.hypot(pt[0] - WALK_PATH[i][0], pt[1] - WALK_PATH[i][1]));
  let rest = walk * segs.reduce((sum, d) => sum + d, 0);
  let i = 0;
  while (i < segs.length - 1 && rest > segs[i]) rest -= segs[i++];
  const u = Math.min(1, rest / segs[i]);
  const [ax, az] = WALK_PATH[i];
  const [bx, bz] = WALK_PATH[i + 1];
  return [lerp(ax, bx, u), stand, lerp(az, bz, u)];
}

export const epiShotAt = (q: number): Shot => shotAt(q, EPI_SHOTS);

/**
 * How much of the skyline may show from a camera at (x, y, z): the city belongs behind the
 * window only. Above the back wall (4 m) it would show over the open front, and outside the
 * room box it would show around the diorama. Smooth, so crossing the edge never pops.
 */
export function skylineVisibility([x, y, z]: Vec3): number {
  const high = 1 - smoothstep(3.3, 3.9, y);
  const wide = 1 - smoothstep(6.2, 7.2, Math.abs(x));
  const near = 1 - smoothstep(12, 15, z);
  return high * wide * near;
}

/**
 * Cubic in-out with long soft ends: the mean of smoothstep (3u^2 - 2u^3) and smootherstep
 * (6u^5 - 15u^4 + 10u^3). Softer at the keys than smoothstep alone, so the camera holds
 * near a key and travels in between, while its peak speed (1.7x linear) stays inside what
 * the never-jumps tests allow (the real (0.65, 0, 0.35, 1) bezier peaks at 2.9x).
 */
export function easeInOut(u: number): number {
  const t = Math.min(1, Math.max(0, u));
  return 0.5 * (t * t * (3 - 2 * t)) + 0.5 * (t * t * t * (t * (t * 6 - 15) + 10));
}

export function shotAt(p: number, keys: readonly ShotKey[] = SHOTS): Shot {
  if (p <= keys[0][0]) return keys[0][1];
  const last = keys[keys.length - 1];
  if (p >= last[0]) return last[1];
  let i = 1;
  while (keys[i][0] < p) i++;
  const [p0, a] = keys[i - 1];
  const [p1, b] = keys[i];
  const t = easeInOut((p - p0) / (p1 - p0));
  return {
    target: [lerp(a.target[0], b.target[0], t), lerp(a.target[1], b.target[1], t), lerp(a.target[2], b.target[2], t)],
    yaw: lerp(a.yaw, b.yaw, t),
    pitch: lerp(a.pitch, b.pitch, t),
    radius: lerp(a.radius, b.radius, t),
    fov: lerp(a.fov, b.fov, t),
  };
}



/**
 * Camera position for a shot in a box of the given aspect (width / height): far enough
 * that the subject sphere fits the narrower of the two fields of view, with a margin.
 */
export function cameraFor(shot: Shot, aspect: number, margin = 1.12): { position: Vec3; target: Vec3; fov: number } {
  const vFov = rad(shot.fov);
  const hFov = 2 * Math.atan(Math.tan(vFov / 2) * aspect);
  const fit = Math.min(vFov, hFov);
  const dist = (shot.radius * margin) / Math.sin(fit / 2);
  const yaw = rad(shot.yaw);
  const pitch = rad(shot.pitch);
  const [tx, ty, tz] = shot.target;
  return {
    position: [tx + dist * Math.sin(yaw) * Math.cos(pitch), ty + dist * Math.sin(pitch), tz + dist * Math.cos(yaw) * Math.cos(pitch)],
    target: shot.target,
    fov: shot.fov,
  };
}

export type Rect = { x: number; y: number; w: number; h: number };

/**
 * Full-bleed framing. The canvas fills the whole viewport but the subject must sit in the
 * free region (the old picture box, CSS px, y down). Frame the shot for the free region's
 * aspect, then widen the projection into a virtual frame centred on the free region that
 * covers the viewport; `offset` is exactly three's setViewOffset(fullW, fullH, x, y, w, h).
 * The shot's fov keeps its meaning: the vertical fov across the FREE region.
 */
export function lensFor(shot: Shot, view: { w: number; h: number }, free: Rect, margin = 1.12) {
  const ok = free.w >= 1 && free.h >= 1;
  const f: Rect = ok ? free : { x: 0, y: 0, w: view.w, h: view.h };
  const cx = f.x + f.w / 2;
  const cy = f.y + f.h / 2;
  const fullW = 2 * Math.max(cx, view.w - cx);
  const fullH = 2 * Math.max(cy, view.h - cy);
  const cam = cameraFor(shot, f.w / f.h, margin);
  const fov = (2 * Math.atan(Math.tan(rad(shot.fov) / 2) * (fullH / f.h)) * 180) / Math.PI;
  return {
    position: cam.position,
    target: cam.target,
    fov,
    aspect: fullW / fullH,
    offset: { fullW, fullH, x: fullW / 2 - cx, y: fullH / 2 - cy, w: view.w, h: view.h },
  };
}
