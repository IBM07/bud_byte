/*
 * Alex's pose library (spec §4). Pure data: joint rotations in degrees (XYZ Euler,
 * character faces +z; +x on a limb swings it back, -x swings it forward; +x on the head
 * looks down; +z on the left arm lifts it outward, -z on the right arm). Blending happens
 * in alex.ts with quaternions, so any two poses mix cleanly and scrub backwards.
 */

export const JOINTS = [
  "hips",
  "chest",
  "head",
  "uArmL",
  "fArmL",
  "uArmR",
  "fArmR",
  "thighL",
  "shinL",
  "thighR",
  "shinR",
] as const;
export type Joint = (typeof JOINTS)[number];
export type Euler3 = readonly [number, number, number];

export type Face = {
  /** -1 worried/sad .. 0 neutral .. 1 raised (surprise, delight). */
  brow: number;
  /** -1 frown .. 0 flat .. 1 smile. */
  mouth: number;
  /** Eye openness 0 (closed arc) .. 1 (open). Default 1. */
  eyes?: number;
  /** Extra brow roll: + inner ends up (worry, sad), - inner ends down (determined). Default 0. */
  tilt?: number;
};

export type Pose = {
  joints: Partial<Record<Joint, Euler3>>;
  /** Hip height in metres (standing 0.95, seated ~0.52). */
  hipsY: number;
  face: Face;
};

const SIT = { hipsY: 0.52, thighL: [-90, 0, 4] as Euler3, thighR: [-90, 0, -4] as Euler3, shinL: [90, 0, 0] as Euler3, shinR: [90, 0, 0] as Euler3 };

export const POSES = {
  stand: { hipsY: 0.95, joints: { uArmL: [0, 0, 6], uArmR: [0, 0, -6] }, face: { brow: 0.05, mouth: 0.1, tilt: -0.5 } },
  "idle-sit": {
    hipsY: SIT.hipsY,
    joints: { ...SIT, chest: [4, 0, 0], uArmL: [-28, 0, 8], fArmL: [-50, 0, 0], uArmR: [-28, 0, -8], fArmR: [-50, 0, 0] },
    face: { brow: 0.05, mouth: 0.45 },
  },
  type: {
    hipsY: SIT.hipsY,
    joints: { ...SIT, chest: [8, 0, 0], head: [8, 0, 0], uArmL: [-38, 0, 12], fArmL: [-62, 0, -8], uArmR: [-38, 0, -12], fArmR: [-62, 0, 8] },
    face: { brow: -0.05, mouth: 0.05, eyes: 0.8, tilt: -0.35 },
  },
  "reach-up": {
    hipsY: SIT.hipsY,
    joints: { ...SIT, chest: [-6, 8, 0], head: [-26, 10, 0], uArmL: [-28, 0, 8], fArmL: [-50, 0, 0], uArmR: [-158, 0, -6], fArmR: [-14, 0, 0] },
    face: { brow: 0.35, mouth: -0.35, tilt: 0.9 },
  },
  slump: {
    hipsY: SIT.hipsY - 0.05,
    joints: { ...SIT, chest: [20, 0, 7], head: [28, 0, 12], uArmL: [-8, 0, -4], fArmL: [-20, 0, 0], uArmR: [-8, 0, 4], fArmR: [-20, 0, 0] },
    face: { brow: -0.6, mouth: -0.8, eyes: 0.55, tilt: 0.8 },
  },
  "head-in-hands": {
    hipsY: SIT.hipsY - 0.02,
    joints: { ...SIT, chest: [30, 0, 5], head: [38, 0, -8], uArmL: [-62, 0, -14], fArmL: [-112, 0, 0], uArmR: [-62, 0, 14], fArmR: [-112, 0, 0] },
    face: { brow: -1, mouth: -1, eyes: 0.35, tilt: 1 },
  },
  "phone-look": {
    hipsY: SIT.hipsY,
    joints: { ...SIT, chest: [6, 0, 0], head: [24, 0, 0], uArmL: [-26, 0, -10], fArmL: [-84, 0, 0], uArmR: [-26, 0, 10], fArmR: [-84, 0, 0] },
    face: { brow: 0.3, mouth: 0.15, tilt: 0.1 },
  },
  // The discovery lands: same hold as phone-look, but eased and smiling (relief).
  "phone-relief": {
    hipsY: SIT.hipsY,
    joints: { ...SIT, chest: [3, 0, 0], head: [16, 0, 0], uArmL: [-26, 0, -10], fArmL: [-84, 0, 0], uArmR: [-26, 0, 10], fArmR: [-84, 0, 0] },
    face: { brow: 0.35, mouth: 0.9, eyes: 0.85 },
  },
  // Epilogue how-1: leaning back in the chair, arms down and hands resting in the lap, so
  // nothing of him reaches across the desk between the camera and the phone (HOW1_LEG_POINTS in shots.ts).
  "lean-back": {
    hipsY: SIT.hipsY,
    // Legs tucked: knees a little lower, shins swung back so the feet sit under the chair.
    joints: { ...SIT, thighL: [-75, 0, 4], thighR: [-75, 0, -4], shinL: [100, 0, 0], shinR: [100, 0, 0], chest: [-12, 0, 0], head: [-4, 0, 0], uArmL: [-6, 0, 4], fArmL: [-34, 0, 14], uArmR: [-6, 0, -4], fArmR: [-34, 0, -14] },
    face: { brow: 0.1, mouth: 0.5, eyes: 0.9 },
  },
  "phone-call": {
    hipsY: SIT.hipsY,
    joints: { ...SIT, chest: [-4, -6, 0], head: [-4, 0, -8], uArmL: [-28, 0, 8], fArmL: [-50, 0, 0], uArmR: [-28, 0, -42], fArmR: [-138, 0, 0] },
    face: { brow: 0.4, mouth: 1, eyes: 0.8 },
  },
  "fist-pump": {
    hipsY: 0.95,
    joints: { chest: [-4, 0, 0], head: [-6, 0, 0], uArmL: [0, 0, 6], uArmR: [-44, 0, -18], fArmR: [-128, 0, 0] },
    face: { brow: 0.5, mouth: 1, eyes: 0.85, tilt: -0.3 },
  },
  wave: {
    hipsY: 0.95,
    joints: { uArmL: [0, 0, 6], uArmR: [0, 0, -150], fArmR: [0, 0, -18] },
    face: { brow: 0.5, mouth: 1 },
  },
  stretch: {
    hipsY: SIT.hipsY,
    joints: { ...SIT, chest: [-12, 0, 0], head: [-16, 0, 0], uArmL: [-172, 0, 10], fArmL: [-8, 0, 0], uArmR: [-172, 0, -10], fArmR: [-8, 0, 0] },
    face: { brow: 0.3, mouth: 1, eyes: 0.08 },
  },
  walk: { hipsY: 0.95, joints: {}, face: { brow: 0.05, mouth: 0.3, tilt: -0.3 } },
} satisfies Record<string, Pose>;

export type PoseId = keyof typeof POSES;

/** Procedural walk at phase t (cycles), layered on the `walk` pose. */
export function walkPose(t: number, face: Face = POSES.walk.face): Pose {
  const s = Math.sin(t * Math.PI * 2);
  const c = Math.cos(t * Math.PI * 2);
  const k = (x: number) => Math.max(0, x);
  return {
    // Body bob at twice the step rate (each footfall dips ~2 cm), arms swing opposite the legs.
    hipsY: 0.95 - Math.abs(c) * 0.02,
    joints: {
      chest: [4, s * 5, 0],
      head: [2, -s * 3, 0],
      thighL: [-s * 28, 0, 2],
      thighR: [s * 28, 0, -2],
      shinL: [k(s) * 40 + 4, 0, 0],
      shinR: [k(-s) * 40 + 4, 0, 0],
      uArmL: [s * 26, 0, 6],
      uArmR: [-s * 26, 0, -6],
      fArmL: [-18 - k(-s) * 14, 0, 0],
      fArmR: [-18 - k(s) * 14, 0, 0],
    },
    face,
  };
}

export const lerpFace = (a: Face, b: Face, t: number): Face => ({
  brow: a.brow + (b.brow - a.brow) * t,
  mouth: a.mouth + (b.mouth - a.mouth) * t,
  eyes: (a.eyes ?? 1) + ((b.eyes ?? 1) - (a.eyes ?? 1)) * t,
  tilt: (a.tilt ?? 0) + ((b.tilt ?? 0) - (a.tilt ?? 0)) * t,
});
