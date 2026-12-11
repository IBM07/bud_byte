/*
 * When to redraw the sun's shadow map. A redraw re-renders every caster, so it is the most
 * expensive thing a scroll frame can do. While the story moves it redraws on every 3rd
 * frame; during a fast scroll (large |dp| per frame) not at all, with ONE catch-up redraw as
 * soon as it settles; idle motion (breathing, blinks) redraws now and then. Pure, tested.
 */

export type ShadowScheduleOptions = {
  /** Skip redraws while the per-frame progress change exceeds this (fast scroll). */
  fast?: number;
  /** Redraw every n-th moving frame. */
  every?: number;
  /** Redraw every n-th idle frame (when not paused). */
  idleEvery?: number;
};

export function createShadowSchedule(o: ShadowScheduleOptions = {}) {
  const fast = o.fast ?? 0.004;
  const every = o.every ?? 3;
  const idleEvery = o.idleEvery ?? 6;
  let first = true;
  let stale = false; // the map is out of date and a redraw is owed
  let moving = 0;
  let idle = 0;
  return {
    /** Forces a redraw on the next call (level change, rebuild). */
    reset() {
      first = true;
    },
    /** `dp` = |change of p + q| since the previous frame. Returns true to redraw now. */
    step(dp: number, paused = false): boolean {
      if (first) {
        first = false;
        stale = false;
        return true;
      }
      if (dp > fast) {
        stale = true;
        return false;
      }
      if (dp > 1e-6) {
        if (++moving % every === 0) {
          stale = false;
          return true;
        }
        stale = true;
        return false;
      }
      if (stale) {
        stale = false; // settled: the one catch-up redraw
        return true;
      }
      return !paused && ++idle % idleEvery === 0;
    },
  };
}
