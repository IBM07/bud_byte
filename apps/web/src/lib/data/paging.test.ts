import assert from "node:assert/strict";
import { test } from "node:test";

import { collectPages, isSoftFailure, MAX_MEMORY_PAGES, pagePath, type Page } from "./paging.ts";

function pager(total: number, size: number) {
  const calls: (string | null)[] = [];
  const fetchPage = async (cursor: string | null): Promise<Page<number> | null> => {
    calls.push(cursor);
    const start = cursor === null ? 0 : Number(cursor);
    const end = Math.min(start + size, total);
    return { items: Array.from({ length: end - start }, (_, i) => start + i), next_cursor: end < total ? String(end) : null };
  };
  return { calls, fetchPage };
}

test("a single page is returned as is", async () => {
  const { calls, fetchPage } = pager(3, 500);
  const got = await collectPages(fetchPage);
  assert.deepEqual(got, { items: [0, 1, 2], truncated: false });
  assert.deepEqual(calls, [null]);
});

test("follows next_cursor until it is null", async () => {
  const { calls, fetchPage } = pager(1_100, 500);
  const got = await collectPages(fetchPage);
  assert.equal(got?.items.length, 1_100);
  assert.equal(got?.truncated, false);
  assert.deepEqual(calls, [null, "500", "1000"]);
});

test("stops at the hard page cap and says it was cut", async () => {
  const { calls, fetchPage } = pager(100_000, 500);
  const got = await collectPages(fetchPage);
  assert.equal(calls.length, MAX_MEMORY_PAGES);
  assert.equal(got?.items.length, MAX_MEMORY_PAGES * 500);
  assert.equal(got?.truncated, true);
});

test("a cursor that never ends cannot loop forever", async () => {
  let n = 0;
  const got = await collectPages(async () => ({ items: [n++], next_cursor: "again" }), 4);
  assert.equal(got?.items.length, 4);
  assert.equal(got?.truncated, true);
});

test("no session on the first or a later page gives null", async () => {
  assert.equal(await collectPages(async () => null), null);
  let first = true;
  const got = await collectPages(async () => {
    if (first) {
      first = false;
      return { items: [1], next_cursor: "x" };
    }
    return null;
  });
  assert.equal(got, null);
});

test("an error from a page propagates", async () => {
  await assert.rejects(
    collectPages(async () => {
      throw new Error("boom");
    }),
    /boom/,
  );
});

test("page paths carry the cursor, encoded", () => {
  assert.equal(pagePath("/memories?limit=500", null), "/memories?limit=500");
  assert.equal(pagePath("/memories?limit=500", "a+b=="), "/memories?limit=500&cursor=a%2Bb%3D%3D");
});

test("only API, timeout and network failures are soft", () => {
  const named = (name: string) => Object.assign(new Error("x"), { name });
  assert.equal(isSoftFailure(named("ApiError")), true);
  assert.equal(isSoftFailure(named("TimeoutError")), true);
  assert.equal(isSoftFailure(new TypeError("fetch failed")), true);
  assert.equal(isSoftFailure(new Error("NEXT_REDIRECT")), false);
  assert.equal(isSoftFailure(Object.assign(new Error("x"), { digest: "NEXT_REDIRECT;replace" })), false);
  assert.equal(isSoftFailure("nope"), false);
  assert.equal(isSoftFailure(null), false);
});
