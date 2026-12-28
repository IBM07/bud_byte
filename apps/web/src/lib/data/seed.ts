/**
 * Preview data for what still has no backend: approvals and devices (Phase 6). Times are relative to `now`, so the UI always looks current.
 * Copy is written in BudByte's voice (see design-system MASTER.md §7).
 */
import type { Approval, Device } from "./types";

const MIN = 60_000;
const DAY = 24 * 60 * MIN;

export function seed(now: number) {
  const at = (offsetMs: number) => new Date(now + offsetMs).toISOString();
  const approvals: Approval[] = [
    { id: "a1", summary: "Open Figma and the landing page file", detail: "figma://file/budbyte-landing", tier: 1, device: "Desk PC", reason: "You asked: \"open the landing design so I can send it to Priya\"", requestedAt: at(-2 * MIN), expiresAt: at(13 * MIN) },
    { id: "a2", summary: "Install VLC media player", detail: "winget install --exact --id VideoLAN.VLC", tier: 2, device: "Desk PC", reason: "You asked: \"get me something that plays mkv files\"", requestedAt: at(-6 * MIN), expiresAt: at(9 * MIN) },
  ];

  const devices: Device[] = [
    { id: "d1", name: "Desk PC", status: "online", lastSeenAt: at(-1 * MIN), pairedAt: at(-14 * DAY) },
    { id: "d2", name: "Laptop", status: "offline", lastSeenAt: at(-2 * DAY), pairedAt: at(-40 * DAY) },
  ];

  return { approvals, devices };
}
