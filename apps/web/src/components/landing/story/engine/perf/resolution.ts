/*
 * Dynamic resolution: the drawing buffer's pixel ratio follows the frame time, continuously,
 * between a floor and a cap. Changing it is cheap (a resize, no rebuild), so it is the
 * first thing to give when frames are slow; the discrete governor (governor.ts) only
 * steps once the ratio is already at its floor. Pure and unit-tested.
 *
 * Frame times come from requestAnimationFrame, which snaps to the display's refresh, so
 * "14 ms of GPU work" is not observable directly. A band does the same job: shrink when
 * the smoothed frame time is clearly past one 60 Hz frame, grow only while it sits on
 * it. Drops are fast (10% every 500 ms), growth is slow (5% every 1.5 s, and not at all
 * for 5 s after a drop), so the ratio settles instead of sawing.
 */

export type ResolutionOptions = {
  floor: number;
  cap: number;
  /** Starting ratio (clamped); default: the cap. */
  start?: number;
  /** Shrink while the smoothed frame time is above this (ms). */
  downMs?: number;
  /** Grow while it is below this (ms). */
  upMs?: number;
  stepDown?: number;
  stepUp?: number;
  downEveryMs?: number;
  upEveryMs?: number;
  /** No growth this long after a drop. */
  holdAfterDropMs?: number;
  /** The smoothed frame time must stay above `downMs` this long before a drop. */
  sustainMs?: number;
  /** Frames longer than this (stalls, compiles, tab switches) are not samples at all. */
  spikeMs?: number;
};

const SMOOTHING = 0.08;
/** One long frame must not look like a trend. */
const SAMPLE_MAX_MS = 40;
/** The frame that pays for a buffer reallocation is not representative. */
const SETTLE_FRAMES = 3;

export function createResolution(o: ResolutionOptions) {
  const downMs = o.downMs ?? 19;
  const upMs = o.upMs ?? 17.5;
  const stepDown = o.stepDown ?? 0.1;
  const stepUp = o.stepUp ?? 0.05;
  const downEvery = o.downEveryMs ?? 500;
  const upEvery = o.upEveryMs ?? 1500;
  const hold = o.holdAfterDropMs ?? 5000;
  const sustain = o.sustainMs ?? 400;
  const spike = o.spikeMs ?? 250;
  let overSince = -1;
  let floor = o.floor;
  let cap = o.cap;
  let ratio = Math.min(cap, Math.max(floor, o.start ?? cap));
  let ema: number | null = null;
  let skip = 0;
  let lastChange = -Infinity;
  let lastDrop = -Infinity;

  const change = (next: number, now: number) => {
    ratio = next;
    lastChange = now;
    ema = null;
    skip = SETTLE_FRAMES;
    return ratio;
  };

  return {
    get ratio() {
      return ratio;
    },
    get atFloor() {
      return ratio <= floor + 1e-6;
    },
    get atCap() {
      return ratio >= cap - 1e-6;
    },
    /** Returns the new ratio when it changes, else null. `now` is a monotonic clock in ms. */
    frame(ms: number, now: number): number | null {
      if (skip > 0) {
        skip--;
        return null;
      }
      if (ms > spike) return null;
      const sample = Math.min(SAMPLE_MAX_MS, ms);
      ema = ema === null ? sample : ema + (sample - ema) * SMOOTHING;
      if (ema > downMs) {
        if (overSince < 0) overSince = now;
      } else overSince = -1;
      if (ema > downMs && ratio > floor && now - lastChange >= downEvery && now - overSince >= sustain) {
        lastDrop = now;
        return change(Math.max(floor, ratio * (1 - stepDown)), now);
      }
      if (ema < upMs && ratio < cap && now - lastChange >= upEvery && now - lastDrop >= hold) {
        return change(Math.min(cap, ratio * (1 + stepUp)), now);
      }
      return null;
    },
    /** Ignore the next n frames (a rebuild, a resize). */
    skip(n: number) {
      skip = Math.max(skip, n);
      ema = null;
      overSince = -1;
    },
    /** New bounds (level or viewport change); the ratio is clamped, never raised. */
    setBounds(nextFloor: number, nextCap: number) {
      floor = nextFloor;
      cap = Math.max(nextFloor, nextCap);
      ratio = Math.min(cap, Math.max(floor, ratio));
    },
  };
}

/**
 * The ratio range a level allows on this display: the device ratio, the level's cap and the
 * pixel budget bound it; the level's floor never lifts above the cap. Resolution is the
 * first thing to give but a soft picture is the worst failure, so full tiers floor at 1.
 */
export function ratioRange(o: { dpr: number; dprCap: number; pixels: number; w: number; h: number; floor: number }) {
  const cap = Math.max(0.5, Math.min(o.dpr, o.dprCap, Math.sqrt(o.pixels / (o.w * o.h))));
  return { floor: Math.min(o.floor, cap), cap };
}
