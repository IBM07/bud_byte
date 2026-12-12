import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

/* The highlighter stroke is an SVG data-URI, so its fill cannot read --highlight. This keeps
   the baked hex values equal to the tokens (light = :root, dark = .dark). */
const css = readFileSync(new URL("./globals.css", import.meta.url), "utf8");
const tokens = readFileSync(new URL("../styles/tokens.css", import.meta.url), "utf8");

const tokenHex = [...tokens.matchAll(/--highlight:\s*(#[0-9a-f]{6})/gi)].map((m) => m[1].toLowerCase());

test("highlight stroke fills match the --highlight tokens", () => {
  assert.equal(tokenHex.length, 2);
  const [light, dark] = tokenHex;
  const fills = [...css.matchAll(/fill='%23([0-9a-f]{6})'/gi)].map((m) => `#${m[1].toLowerCase()}`);
  assert.ok(fills.includes(light), `light fill ${light} baked into globals.css`);
  assert.ok(fills.includes(dark), `dark fill ${dark} baked into globals.css`);
});
