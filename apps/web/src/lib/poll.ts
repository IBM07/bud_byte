/**
 * How often an open page asks the server for news. An idle open tab must not keep the free database
 * awake all day (docs/status/decisions.md, 2026-12-09).
 */
export const POLL_ACTIVE_MS = 5_000;
const POLL_IDLE_MS = 30_000;
const ACTIVE_FOR_MS = 2 * 60_000;
const STOP_AFTER_MS = 15 * 60_000;

/** Signs of someone at the screen, including just moving the mouse. */
export const ACTIVITY = ["pointerdown", "pointermove", "keydown", "wheel", "scroll"] as const;

/** The wait before the next request. null = stop until the next activity. */
export function pollWait(idleMs: number): number | null {
  if (idleMs >= STOP_AFTER_MS) return null;
  return idleMs >= ACTIVE_FOR_MS ? POLL_IDLE_MS : POLL_ACTIVE_MS;
}
