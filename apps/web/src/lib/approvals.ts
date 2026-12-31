import type { Approval } from "./data/types";

/** Longer than the pause between two checks (`CHECK_EVERY_MS` on the approvals page). */
const SEEN_TO_THE_END_MS = 15_000;

/**
 * What the page shows after asking the server again. A request that left the list before its time was
 * answered elsewhere. One we watched until its end stays, so the page can say it timed out. About one
 * that ended while nobody looked we know nothing, so it just goes.
 */
export function mergeApprovals(
  shown: readonly Approval[],
  fresh: readonly Approval[],
  { now, checked }: { now: number; checked: number },
): { waiting: Approval[]; answered: Approval[] } {
  const listed = new Set(fresh.map((a) => a.id));
  const known = new Set(shown.map((a) => a.id));
  const left = shown.filter((a) => !listed.has(a.id));
  const ends = (a: Approval) => Date.parse(a.expiresAt);
  const timedOut = new Set(left.filter((a) => ends(a) <= now && checked >= ends(a) - SEEN_TO_THE_END_MS).map((a) => a.id));
  return {
    waiting: [...shown.filter((a) => listed.has(a.id) || timedOut.has(a.id)), ...fresh.filter((a) => !known.has(a.id))],
    answered: left.filter((a) => ends(a) > now),
  };
}

/** A pairing code as the server knows it (ABCD-EFGH), however it was typed or pasted. */
export function cleanCode(said: string): string {
  const letters = said
    .trim()
    .replace(/^\/pair\b/i, "")
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "");
  return letters.length > 4 ? `${letters.slice(0, 4)}-${letters.slice(4)}` : letters;
}
