/*
 * Live quality governor (spec §7). Feed it every frame's duration; it returns a quality
 * level when one should change. Levels, best first, are the REBUILD steps create-world
 * knows how to turn off (shadows, then outlines and detail): each step down is cheaper
 * than the last. Resolution is not a level: resolution.ts adjusts it continuously and
 * cheaply, and this governor waits until it is at its floor. Pure and unit-tested.
 */

export const LEVELS = ["ultra", "full", "no-shadows", "no-outlines", "lite"] as const;
export type Level = (typeof LEVELS)[number];

export type GovernorOptions = {
  /** Frames in the rolling window. */
  window?: number;
  /**
   * Step down when the p75 frame time (so a quarter of the frames, not one stall, must be
   * slow) exceeds this (ms) for `sustainMs`. The window is 90 frames (1.5 s at 60 Hz) and
   * the sustain clock needs 3 s of consecutive slow windows, so one scroll jump or one
   * shader compile cannot cost a level.
   */
  slowMs?: number;
  sustainMs?: number;
  /**
   * The last step, to `lite`, is a big visual loss: from a tier 2+ start it needs the p75
   * above this for `liteSustainMs`. A lite-tier start is already there.
   */
  liteMs?: number;
  liteSustainMs?: number;
  /**
   * Step up when p90 stays under this (ms) for `fastHoldMs` at maximum resolution. Frames
   * come from requestAnimationFrame, which snaps to the refresh (16.7 ms at 60 Hz), so
   * "within budget" means just over one vsync, not a time no 60 Hz display can show.
   */
  fastMs?: number;
  fastHoldMs?: number;
  /** Ignore frames longer than this (rebuild stalls, tab switches, GC after idle, shader compiles). */
  outlierMs?: number;
  /** Frames to ignore after a level change: the rebuild's own hitches are not evidence. */
  settleFrames?: number;
  maxStepUps?: number;
  /** Frames to ignore right after a spike (the frame that follows a stall is usually odd too). */
  spikeRecoveryFrames?: number;
  /** Time (ms of frames) to ignore at construction: the initial build's compiles and uploads. */
  initialSettleMs?: number;
};

export type ResolutionState = { atFloor: boolean; atCap: boolean };

export function createGovernor(start: Level, opts: GovernorOptions = {}) {
  const size = opts.window ?? 90;
  const slow = opts.slowMs ?? 24;
  const sustain = opts.sustainMs ?? 3000;
  const liteMs = opts.liteMs ?? 33;
  const liteSustain = opts.liteSustainMs ?? 4000;
  const fast = opts.fastMs ?? 18.5;
  const hold = opts.fastHoldMs ?? 8000;
  const outlier = opts.outlierMs ?? 100;
  const settle = opts.settleFrames ?? 60;
  const maxStepUps = opts.maxStepUps ?? 2;
  const recovery = opts.spikeRecoveryFrames ?? 2;
  const frames: number[] = [];
  let level = LEVELS.indexOf(start);
  const ceiling = level; // never climb above the tier we started at
  let stepUps = 0;
  let fastFor = 0;
  let slowFor = 0;
  let veryFor = 0;
  let ignore = 0;
  let ignoreMs = opts.initialSettleMs ?? 0;
  let bucket = -1;

  const pct = (q: number) => {
    const s = [...frames].sort((a, b) => a - b);
    return s[Math.min(s.length - 1, Math.floor(s.length * q))];
  };
  const p95 = () => pct(0.95);
  const reset = () => {
    frames.length = 0;
    fastFor = 0;
    slowFor = 0;
    veryFor = 0;
  };
  const move = (to: number) => {
    level = to;
    reset();
    ignore = settle;
    return LEVELS[level];
  };

  return {
    get level(): Level {
      return LEVELS[level];
    },
    /** Returns the new level when it changes, else null. */
    frame(ms: number, res: ResolutionState = { atFloor: true, atCap: true }): Level | null {
      if (ignoreMs > 0) {
        ignoreMs -= ms;
        return null;
      }
      if (ignore > 0) {
        ignore--;
        return null;
      }
      if (ms > outlier) {
        ignore = Math.max(ignore, recovery);
        return null;
      }
      // Frames measured while the resolution was still moving say nothing about the floor.
      const b = (res.atFloor ? 1 : 0) | (res.atCap ? 2 : 0);
      if (b !== bucket) {
        bucket = b;
        reset();
      }
      frames.push(ms);
      if (frames.length > size) frames.shift();
      if (frames.length < size) return null;
      const p = pct(0.75);
      // Slowness must last (sustainMs of frames), not just fill one window: a scroll-jump or
      // a one-off stall is not a reason to lose shadows or outlines.
      const isSlow = p > slow && res.atFloor;
      slowFor = isSlow ? slowFor + ms : 0;
      veryFor = p > liteMs && res.atFloor ? veryFor + ms : 0;
      if (isSlow && slowFor >= sustain && level < LEVELS.length - 1) {
        const toLite = LEVELS[level + 1] === "lite" && ceiling < LEVELS.indexOf("lite");
        if (!toLite || veryFor >= liteSustain) return move(level + 1);
      }
      // Climb back a notch after sustained headroom (p90 within budget) at full resolution;
      // twice per page at most. Hysteresis: down needs p75 > 24 ms for 3 s, up needs p90 <
      // 18.5 ms for 8 s, and the 2-climb cap bounds any thrash.
      if (pct(0.9) < fast && res.atCap && stepUps < maxStepUps && level > ceiling) {
        fastFor += ms;
        if (fastFor >= hold) {
          stepUps++;
          return move(level - 1);
        }
      } else fastFor = 0;
      return null;
    },
    /** Ignore the next n frames (a resize, a rebuild). */
    skip(n: number) {
      ignore = Math.max(ignore, n);
      reset();
    },
    /** Ignore the next `ms` of frame time (a rebuild's compiles and uploads). */
    skipFor(ms: number) {
      ignoreMs = Math.max(ignoreMs, ms);
      reset();
    },
    p95,
  };
}

export function startLevel(tier: 1 | 2 | 3): Level {
  return tier === 3 ? "ultra" : tier === 2 ? "full" : "lite";
}

/**
 * Scroll-jump gate: frames during (and for `settleMs` after) a big eased jump of p or q in
 * one frame (a rail click, an anchor, a seek) are slow for reasons that say nothing about
 * the GPU (new textures, a big camera move, shadow redraws), so neither controller counts
 * them. Pass the frame's |dp| + |dq| and a monotonic clock; true = ignore this frame.
 */
export function createJumpGate(jump = 0.02, settleMs = 500) {
  let until = -Infinity;
  return (dp: number, now: number): boolean => {
    if (dp > jump) until = now + settleMs;
    return now < until;
  };
}

/** Median of the last `n` values: a frame time that one stall or one fast frame cannot move. */
export function createMedian(n = 30) {
  const buf: number[] = [];
  return (v: number): number => {
    buf.push(v);
    if (buf.length > n) buf.shift();
    const s = [...buf].sort((a, b) => a - b);
    return s[Math.floor(s.length / 2)];
  };
}
