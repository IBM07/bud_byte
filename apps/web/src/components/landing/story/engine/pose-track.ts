import type { PoseId } from "./character/poses.ts";
import { smoothstep } from "./tracks.ts";

/*
 * Alex's acting as a pure function of progress: which two poses blend, and how far.
 * Each key holds a pose from its p until the next key, blending over `blend` before it.
 */

export type PoseKey = readonly [p: number, pose: PoseId];

export const POSE_KEYS: readonly PoseKey[] = [
  [0, "idle-sit"],
  [0.03, "type"],
  [0.11, "reach-up"],
  [0.2, "type"],
  [0.27, "slump"],
  [0.34, "head-in-hands"],
  [0.41, "phone-look"],
  [0.5, "idle-sit"],
  [0.655, "phone-relief"], // the nudge buzzes: relief
  [0.69, "stand"], // gets up and leaves (create-world walks them out and back)
  [0.795, "idle-sit"],
  [0.805, "phone-call"], // calls Sam, laughs
  [0.836, "stretch"], // the last card ticks: done
  [0.87, "idle-sit"],
  [0.93, "wave"], // waves from the diorama
];

const BLEND = 0.018;

export function poseAt(p: number, keys: readonly PoseKey[] = POSE_KEYS): { a: PoseId; b: PoseId; t: number } {
  let i = 0;
  while (i + 1 < keys.length && keys[i + 1][0] <= p) i++;
  const next = keys[i + 1];
  if (!next) return { a: keys[i][1], b: keys[i][1], t: 0 };
  // Blend in the window just before the next key starts.
  const t = smoothstep(next[0] - BLEND, next[0], p);
  return { a: keys[i][1], b: next[1], t };
}

/**
 * The epilogue's acting, keyed by page progress q (see chapters.ts EPILOGUE). It starts on
 * the story's last pose (wave) so the hand-over is seamless. create-world overrides the
 * pose while Alex is walking out or in (away > 0).
 */
export const EPI_POSE_KEYS: readonly PoseKey[] = [
  [0, "wave"],
  [0.05, "idle-sit"], // trust: relaxed at the desk
  // how-1: leans back, hands in his lap (blending in from q 0.132, out by 0.4), so he never
  // crosses between the camera and the phone, through both transitions either side.
  [0.15, "lean-back"],
  [0.4, "idle-sit"],
  [0.52, "type"], // how-3: back to work while the plane flies
  [0.64, "idle-sit"],
  [0.96, "wave"], // sunrise: back at the desk, waving
];

export const epiPoseAt = (q: number) => poseAt(q, EPI_POSE_KEYS);
