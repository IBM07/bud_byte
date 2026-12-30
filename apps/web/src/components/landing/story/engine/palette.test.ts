import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { readPalette } from "./palette.ts";

const tokens = readFileSync(new URL("../../../../styles/tokens.css", import.meta.url), "utf8");
/** A token's value per theme, in file order: light, dark. */
const token = (name: string) => [...tokens.matchAll(new RegExp(`--${name}:\\s*(#[0-9a-f]{6})`, "gi"))].map((m) => m[1].toLowerCase());

/** The page as a browser would answer in one theme. */
function page(theme: 0 | 1) {
  Object.assign(globalThis, {
    document: { documentElement: { classList: { contains: () => theme === 1 } }, body: {} },
    getComputedStyle: () => ({ fontFamily: "Test", getPropertyValue: (n: string) => token(n.slice(2))[theme] ?? "" }),
  });
}

test("things in the room keep their colours in the dark theme: only the light changes", () => {
  page(0);
  const light = readPalette();
  page(1);
  const dark = readPalette();
  assert.equal(dark.dark, true);
  assert.deepEqual({ ...dark, dark: false }, light);
});

test("they are the light theme's tokens", () => {
  page(1);
  const p = readPalette();
  assert.deepEqual([p.paper, p.ink, p.mark, p.primary], ["paper", "paper-ink", "highlight", "primary"].map((n) => token(n)[0]));
});
