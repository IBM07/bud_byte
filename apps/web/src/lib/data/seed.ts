/**
 * Preview data for what still has no backend: devices (Phase 6). Times are relative to `now`, so the UI always looks current.
 * Copy is written in BudByte's voice (see design-system MASTER.md §7).
 */
import type { Device } from "./types";

const MIN = 60_000;
const DAY = 24 * 60 * MIN;

export function seed(now: number) {
  const at = (offsetMs: number) => new Date(now + offsetMs).toISOString();
  const devices: Device[] = [
    { id: "d1", name: "Desk PC", status: "online", lastSeenAt: at(-1 * MIN), pairedAt: at(-14 * DAY) },
    { id: "d2", name: "Laptop", status: "offline", lastSeenAt: at(-2 * DAY), pairedAt: at(-40 * DAY) },
  ];

  return { devices };
}
