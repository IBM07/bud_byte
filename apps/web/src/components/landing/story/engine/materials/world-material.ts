import {
  BackSide,
  Color,
  DataTexture,
  MeshBasicMaterial,
  MeshToonMaterial,
  NearestFilter,
  RedFormat,
  type ColorRepresentation,
  type Material,
  type WebGLProgramParametersWithUniforms,
} from "three";

import { U, WORLD_GLSL } from "../uniforms";

/*
 * Every world material goes through `patchWorld`: the shared uniforms plus the per-fragment
 * mood (grade, fog, lamp, lime gate, wipe) replace three's fog. Toon shading comes from
 * MeshToonMaterial with a 3-band ramp; outlines are inverted hulls (one extra draw per hero
 * mesh, no post pass). No textures are downloaded: grain and wipe noise are procedural.
 */

export type WorldHooks = {
  /** Unique per shader variant (three caches programs by this key). */
  key: string;
  vertexHead?: string;
  /** Runs after begin_vertex: may modify `transformed`. */
  vertexTransform?: string;
  fragHead?: string;
  /** Runs right before the world treatment: may modify gl_FragColor or discard. */
  fragBeforeWorld?: string;
  grain?: boolean;
  limeGate?: boolean;
  /** Soft rim light on lit materials: a thin warm edge that separates forms (no glow). A number sets its strength (default 0.18). */
  rim?: boolean | number;
  /** Extra uniforms for this material's hooks (shared by reference). */
  uniforms?: Record<string, { value: unknown }>;
};

export function patchWorld<M extends Material>(mat: M, hooks: WorldHooks): M {
  const limeGate = { value: hooks.limeGate ? 1 : 0 };
  mat.onBeforeCompile = (shader: WebGLProgramParametersWithUniforms) => {
    Object.assign(shader.uniforms, U, { uLimeGate: limeGate }, hooks.uniforms ?? {});
    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>\nvarying vec3 vWorldPos;\nvarying float vViewDist;\n${hooks.vertexHead ?? ""}`,
      )
      .replace("#include <begin_vertex>", `#include <begin_vertex>\n${hooks.vertexTransform ?? ""}`)
      .replace(
        "#include <project_vertex>",
        `#include <project_vertex>
        vec4 bbWp = vec4(transformed, 1.0);
        #ifdef USE_INSTANCING
          bbWp = instanceMatrix * bbWp;
        #endif
        vWorldPos = (modelMatrix * bbWp).xyz;
        vViewDist = -mvPosition.z;`,
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>\nvarying vec3 vWorldPos;\nvarying float vViewDist;\nuniform float uLimeGate;\n${WORLD_GLSL}\n${hooks.fragHead ?? ""}`,
      )
      .replace(
        "#include <opaque_fragment>",
        hooks.rim
          ? `outgoingLight += mix(vec3(1.0, 0.95, 0.86) * ${(typeof hooks.rim === "number" ? hooks.rim : 0.18).toFixed(3)}, vec3(0.70, 0.15, 0.12) * 0.42, uAlarm) * pow(1.0 - clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0), 3.0);
        #include <opaque_fragment>`
          : "#include <opaque_fragment>",
      )
      .replace(
        "#include <fog_fragment>",
        `${hooks.fragBeforeWorld ?? ""}
        ${hooks.grain ? "gl_FragColor.rgb *= 1.0 - (bbNoise(vec2(vWorldPos.x + vWorldPos.z * 0.71, vWorldPos.y + vWorldPos.z * 0.37) * 46.0) * 0.6 + bbNoise(vWorldPos.xz * 23.0) * 0.4) * 0.05;" : ""}
        gl_FragColor.rgb = bbWorld(gl_FragColor.rgb, vWorldPos, vViewDist, gl_FragCoord.xy, uLimeGate);`,
      );
  };
  mat.customProgramCacheKey = () => `bb-${hooks.key}`;
  return mat;
}

let ramp: DataTexture | null = null;
/**
 * 3-band toon ramp, shared. Bands switch at ~0.45 and ~0.6 of the light's cosine (not even
 * thirds), so the shadow side, a thin mid band and the lit side read as distinct values.
 */
export function toonRamp() {
  if (ramp) return ramp;
  const texels = new Uint8Array(20);
  for (let i = 0; i < 20; i++) texels[i] = i < 9 ? 92 : i < 12 ? 172 : 255;
  ramp = new DataTexture(texels, 20, 1, RedFormat);
  ramp.minFilter = NearestFilter;
  ramp.magFilter = NearestFilter;
  ramp.needsUpdate = true;
  return ramp;
}

/*
 * Value design for the room shell, by world position (the colours are baked in office.ts,
 * so this separates values without touching them): floor a step darker and warmer, side wall
 * one step darker than the back wall, which stays the lightest plane. At golden hour the
 * walls take the peach, the floor stays sage.
 */
const ROOM_VALUES = /* glsl */ `
{
  vec3 bbUp = (viewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
  vec3 bbFwd = (viewMatrix * vec4(0.0, 0.0, 1.0, 0.0)).xyz;
  vec3 bbRight = (viewMatrix * vec4(1.0, 0.0, 0.0, 0.0)).xyz;
  float bbFloor = step(0.9, dot(normal, bbUp)) * (1.0 - smoothstep(0.015, 0.04, vWorldPos.y));
  float bbBack = step(0.9, dot(normal, bbFwd)) * (1.0 - smoothstep(0.006, 0.014, abs(vWorldPos.z + 3.2)));
  float bbSide = step(0.9, dot(normal, bbRight)) * (1.0 - smoothstep(0.006, 0.014, abs(vWorldPos.x + 5.45)));
  gl_FragColor.rgb *= mix(vec3(1.0), vec3(0.84, 0.80, 0.74), bbFloor);
  gl_FragColor.rgb *= mix(vec3(1.0), vec3(0.88, 0.89, 0.9), bbSide);
  vec3 bbPeach = mix(vec3(1.0), vec3(1.05, 0.95, 0.86), uWarm);
  gl_FragColor.rgb *= mix(vec3(1.0), bbPeach, max(bbBack, bbSide));
  gl_FragColor.rgb *= mix(vec3(1.0), vec3(0.97, 1.0, 0.96), bbFloor * uWarm);
}`;

export function toon(color: ColorRepresentation, opts: { lime?: boolean; vertexColors?: boolean; key?: string; rim?: number } = {}) {
  const mat = new MeshToonMaterial({
    color: new Color(color),
    gradientMap: toonRamp(),
    vertexColors: opts.vertexColors ?? false,
    fog: false,
  });
  // Programs are cached by key, so a custom rim strength needs its own.
  const key = (opts.key ?? `toon${opts.vertexColors ? "-vc" : ""}`) + (opts.rim ? `-r${opts.rim}` : "");
  // Room values only on vertex-coloured shells (the office); props and characters skip the extra ALU.
  return patchWorld(mat, { key, grain: true, rim: opts.rim ?? true, limeGate: opts.lime, fragBeforeWorld: opts.vertexColors ? ROOM_VALUES : undefined });
}

export function flat(color: ColorRepresentation, opts: { lime?: boolean; transparent?: boolean; key?: string } = {}) {
  const mat = new MeshBasicMaterial({ color: new Color(color), fog: false, transparent: opts.transparent ?? false });
  return patchWorld(mat, { key: opts.key ?? "flat", limeGate: opts.lime });
}

/** Inverted-hull outline: back faces pushed out along normals, drawn in ink. */
export function outline(color: ColorRepresentation, width = 0.018) {
  const mat = new MeshBasicMaterial({ color: new Color(color), side: BackSide, fog: false });
  const w = { value: width };
  const patched = patchWorld(mat, {
    key: "outline",
    vertexHead: "uniform float uOutline;",
    // Width grows with camera distance so the line stays ~2-3 px in wide shots (it thins to
    // a blob otherwise) and eases off in close-ups: x0.55 up to 6 m... x2.6 at 23 m.
    vertexTransform: `float bbOd = -(modelViewMatrix * vec4(position, 1.0)).z;
    transformed += normalize(normal) * uOutline * clamp(bbOd / 9.0, 0.55, 2.6);`,
  });
  const inner = patched.onBeforeCompile;
  patched.onBeforeCompile = (shader, renderer) => {
    inner.call(patched, shader, renderer);
    shader.uniforms.uOutline = w;
  };
  return patched;
}
