/**
 * Taking over a newer list from the server without undoing what the user is doing.
 *
 * Next keeps visited pages alive with their state, so a page can get a fresh list at any time: on
 * return, or when the window gets the focus. That list may be a moment older than a change made here.
 */

/** How long after an answer our own version still wins: a list may have been read just before it. */
const SETTLE_MS = 5000;

/** Which items have a change on its way to the server, or had one a moment ago. */
export function trackSaves(now: () => number = Date.now) {
  const running = new Map<string, number>();
  const ended = new Map<string, number>();
  return {
    start(id: string) {
      running.set(id, (running.get(id) ?? 0) + 1);
    },
    end(id: string) {
      const left = (running.get(id) ?? 1) - 1;
      if (left > 0) running.set(id, left);
      else running.delete(id);
      ended.set(id, now());
    },
    has(id: string) {
      return running.has(id) || now() - (ended.get(id) ?? -Infinity) < SETTLE_MS;
    },
  };
}

/**
 * The fresh list, except: an item being saved here stays as shown, and one that must stay on screen
 * (being saved, or open for editing) is kept when the fresh list doesn't have it.
 */
export function mergeFresh<T extends { id: string }>(
  fresh: readonly T[],
  shown: readonly T[],
  saving: (id: string) => boolean,
  open: (id: string) => boolean = () => false,
): T[] {
  const mine = new Map(shown.map((item) => [item.id, item]));
  const known = new Set(fresh.map((item) => item.id));
  return [
    ...fresh.map((item) => (saving(item.id) ? (mine.get(item.id) ?? item) : item)),
    ...shown.filter((item) => !known.has(item.id) && (saving(item.id) || open(item.id))),
  ];
}
