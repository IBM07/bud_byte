/**
 * Following a keyset-paged list endpoint (`{ items, next_cursor }`) to the end. Pure, so it is
 * unit-tested without the server runtime. The hard page cap keeps a runaway cursor loop from
 * hanging a page render.
 */

export const MEMORY_PAGE_SIZE = 500;
export const MAX_MEMORY_PAGES = 10;

export type Page<T> = { items: T[]; next_cursor: string | null };

export type Collected<T> = { items: T[]; truncated: boolean };

/** The path for one page: `base` already carries the query string. */
export function pagePath(base: string, cursor: string | null): string {
  return cursor === null ? base : `${base}&cursor=${encodeURIComponent(cursor)}`;
}

/**
 * Fetch pages until `next_cursor` is null or `maxPages` is reached. Returns null when the first
 * page is null (no session); a null page later means the session ended mid-way, also null.
 */
export async function collectPages<T>(
  fetchPage: (cursor: string | null) => Promise<Page<T> | null>,
  maxPages: number = MAX_MEMORY_PAGES,
): Promise<Collected<T> | null> {
  const items: T[] = [];
  let cursor: string | null = null;
  for (let n = 0; n < maxPages; n += 1) {
    const page = await fetchPage(cursor);
    if (!page) return null;
    items.push(...page.items);
    if (page.next_cursor === null) return { items, truncated: false };
    cursor = page.next_cursor;
  }
  return { items, truncated: true };
}

/**
 * True for the failures a secondary request may show as "nothing to show" rather than breaking
 * the page: an HTTP error status from the API, a timeout or a refused connection. Anything else
 * (including the framework's own control-flow errors) must keep propagating.
 */
export function isSoftFailure(error: unknown): boolean {
  if (typeof error !== "object" || error === null) return false;
  const e = error as { name?: unknown };
  return e.name === "ApiError" || e.name === "TimeoutError" || e.name === "AbortError" || e.name === "TypeError";
}
