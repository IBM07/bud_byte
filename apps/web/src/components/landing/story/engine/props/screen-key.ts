/** What the monitor is showing, coarse enough that it is redrawn only when the picture changes. */
export function screenKey(s: { count: number; form: number; approved: boolean; tiers: number; ask: boolean }) {
  if (s.tiers > 0.02) return `tiers:${Math.round(s.tiers * 24)}`;
  if (s.ask) return `ask:${s.approved}`;
  // floor, not round: the finished form (which adds the banner) needs its own key.
  if (s.form > 0) return `form:${Math.floor(s.form * 30)}:${s.approved}`;
  return `inbox:${s.count}`;
}
