import assert from "node:assert/strict";
import { test } from "node:test";

import { parseForced, scoreTier, type DeviceFacts } from "./device-tier.ts";

const laptop: DeviceFacts = {
  webgl: 2,
  renderer: "angle (intel, intel(r) iris(r) xe graphics direct3d11 vs_5_0 ps_5_0, d3d11)",
  reducedMotion: false,
  saveData: false,
  memoryGb: 8,
  cores: 8,
  coarsePointer: false,
  screenPx: 2880,
};

test("typical laptop integrated GPU gets the full scene", () => {
  assert.equal(scoreTier(laptop), 2);
});

test("reduced motion, Save-Data and no WebGL always get stills", () => {
  assert.equal(scoreTier({ ...laptop, reducedMotion: true }), 0);
  assert.equal(scoreTier({ ...laptop, saveData: true }), 0);
  assert.equal(scoreTier({ ...laptop, webgl: 0 }), 0);
});

test("software renderers (SwiftShader, llvmpipe) get stills", () => {
  assert.equal(scoreTier({ ...laptop, renderer: "angle (google, vulkan 1.3.0 (swiftshader device (subzero)), swiftshader driver)" }), 0);
  assert.equal(scoreTier({ ...laptop, renderer: "llvmpipe (llvm 15.0.7, 256 bits)" }), 0);
});

test("phones get the lite scene; very weak phones get stills", () => {
  assert.equal(scoreTier({ ...laptop, coarsePointer: true, renderer: "adreno (tm) 730", memoryGb: 8 }), 1);
  assert.equal(scoreTier({ ...laptop, coarsePointer: true, renderer: "mali-t720" }), 0);
  assert.equal(scoreTier({ ...laptop, memoryGb: 1 }), 0);
});

test("WebGL1 only gets the stills: the 3D renderer needs WebGL2", () => {
  assert.equal(scoreTier({ ...laptop, webgl: 1 }), 0);
});

test("low memory or few cores drops to lite", () => {
  assert.equal(scoreTier({ ...laptop, memoryGb: 2 }), 1);
  assert.equal(scoreTier({ ...laptop, cores: 2 }), 1);
});

test("strong discrete GPUs on big machines get ultra", () => {
  assert.equal(scoreTier({ ...laptop, renderer: "angle (nvidia, nvidia geforce rtx 4070 direct3d11)", cores: 16 }), 3);
  assert.equal(scoreTier({ ...laptop, renderer: "apple m2" }), 3);
});

test("hidden memory/cores (Safari, Firefox) do not block a decent tier", () => {
  assert.equal(scoreTier({ ...laptop, memoryGb: undefined, cores: undefined }), 2);
});

test("explicit overrides win", () => {
  assert.equal(scoreTier({ ...laptop, forced: 0 }), 0);
  assert.equal(scoreTier({ ...laptop, reducedMotion: true, forced: 3 }), 3);
  assert.equal(parseForced("?story=static"), 0);
  assert.equal(parseForced("?tier=1&debug"), 1);
  assert.equal(parseForced("?tier=9"), undefined);
  assert.equal(parseForced(""), undefined);
});
