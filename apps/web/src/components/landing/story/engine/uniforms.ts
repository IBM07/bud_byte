import { Color, Vector2, Vector3, Vector4 } from "three";

/*
 * The one uniform block every world material shares (spec §5). Values are written once
 * per frame from StoryState; materials hold references, so nothing is re-uploaded per mesh.
 *
 * The wipe interpolates a small "mood vector" per fragment: left of the highlighter's
 * edge the world shows `to`, right of it `from`. Outside the wipe both are equal, so a
 * single code path serves every chapter.
 */
export const U = {
  uTime: { value: 0 },
  uResolution: { value: new Vector2(1, 1) },
  /** The canvas covers only the picture box; the wipe is drawn in VIEWPORT space so its
   *  edge lines up with the full-screen highlighter band (story-stage.tsx). Device px. */
  uViewport: { value: new Vector2(1, 1) },
  /** Canvas left, top, width, height in the viewport (device px, y down). */
  uCanvasRect: { value: new Vector4(0, 0, 1, 1) },
  /** Clarity before / after the wipe edge (0 chaos .. 1 clarity). */
  uClarityFrom: { value: 0.45 },
  uClarityTo: { value: 0.45 },
  /** Has BudByte arrived (lime allowed) before / after the wipe edge. */
  uArrivedFrom: { value: 0 },
  uArrivedTo: { value: 0 },
  /** Wipe edge position, 0 (off left) .. 1 (past the right edge). */
  uWipe: { value: 0 },
  /** 0 neutral .. 1 golden: warmth of the light, from the clock (sun). */
  uWarm: { value: 0 },
  /** Desk lamp, added after the grade so it still reads in the dark. */
  uLampPos: { value: new Vector3(0, 1.4, 0) },
  /** The desk point the lamp is aimed at: the pool leans from the shade toward it. */
  uLampAim: { value: new Vector3(0, 0, 0) },
  uLampColor: { value: new Color("#F2C77A").convertLinearToSRGB() }, // sRGB, like the chunk
  uLampIntensity: { value: 0 },
  /** Night 0..1 (the epilogue's faq): a navy cast, navy fog, and the desk lamp shows even in full clarity. */
  uNight: { value: 0 },
  /** Alarm-red rim accents of the chaos chapters (0..1); never alongside lime. */
  uAlarm: { value: 0 },
  /** 1 in the dark theme: fog/background ramps shift to the night tokens. */
  uDark: { value: 0 },
  /** Screen-space finish, done per fragment (no post pass, no render target). */
  uVignette: { value: 0.3 },
  uGrain: { value: 0 },
};

export type WorldUniforms = typeof U;

/** GLSL shared by every world material and the backdrop. */
export const WORLD_GLSL = /* glsl */ `
uniform float uTime;
uniform vec2 uResolution;
uniform vec2 uViewport;
uniform vec4 uCanvasRect;
uniform float uClarityFrom, uClarityTo, uArrivedFrom, uArrivedTo, uWipe, uWarm, uLampIntensity, uNight, uDark, uVignette, uGrain, uAlarm;
uniform vec3 uLampPos, uLampAim, uLampColor;

float bbHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
float bbNoise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(bbHash(i), bbHash(i + vec2(1, 0)), u.x), mix(bbHash(i + vec2(0, 1)), bbHash(i + vec2(1, 1)), u.x), u.y);
}

// The highlighter's edge, in viewport space, matching the CSS band exactly: the band is
// translateX(-40vw + wipe * 180vw), 34vw wide, skewX(-12deg) about its centre, so its right
// edge at viewport row y sits at x = -0.06 + 1.8 * wipe - tan(12deg) * (y - h/2) / w.
// 1 = already wiped (left of the edge).
vec2 bbScreen(vec2 frag) { return vec2(uCanvasRect.x + frag.x, uCanvasRect.y + (uCanvasRect.w - frag.y)); }
float bbWipeX(vec2 frag) {
  vec2 s = bbScreen(frag);
  return s.x / uViewport.x + 0.2126 * (s.y - uViewport.y * 0.5) / uViewport.x;
}
float bbWipeEdge() { return -0.06 + 1.8 * uWipe; }
float bbWiped(vec2 frag) { return 1.0 - smoothstep(bbWipeEdge() - 0.002, bbWipeEdge() + 0.002, bbWipeX(frag)); }

vec2 bbMood(vec2 frag) {
  float m = bbWiped(frag);
  return vec2(mix(uClarityFrom, uClarityTo, m), mix(uArrivedFrom, uArrivedTo, m));
}

// Piecewise ramp over clarity: night -> grey fog -> sage haze -> paper.
vec3 bbFogColor(float c) {
  // A lifted navy, never near-black: the low point and the night must stay legible (mirror: sample-story.ts RAMP).
  vec3 night = mix(vec3(0.09, 0.12, 0.19), vec3(0.04, 0.055, 0.09), uDark);
  vec3 grey = mix(vec3(0.557, 0.588, 0.565), vec3(0.09, 0.12, 0.18), uDark);
  vec3 sage = mix(vec3(0.788, 0.816, 0.796), vec3(0.07, 0.1, 0.14), uDark);
  vec3 paper = mix(vec3(0.949, 0.957, 0.941), vec3(0.055, 0.078, 0.071), uDark); // = page bg, so the canvas melts into the page
  vec3 golden = mix(vec3(0.957, 0.922, 0.867), vec3(0.1, 0.1, 0.1), uDark);
  vec3 col = mix(night, grey, smoothstep(0.0, 0.2, c));
  col = mix(col, sage, smoothstep(0.2, 0.45, c));
  col = mix(col, paper, smoothstep(0.45, 0.85, c));
  col = mix(col, golden, uWarm * smoothstep(0.85, 1.0, c));
  return mix(col, mix(vec3(0.114, 0.149, 0.251), vec3(0.071, 0.102, 0.18), uDark), uNight);
}
float bbFogDensity(float c) {
  float d = mix(0.13, 0.11, smoothstep(0.0, 0.15, c));
  d = mix(d, 0.07, smoothstep(0.15, 0.25, c));
  d = mix(d, 0.035, smoothstep(0.25, 0.45, c));
  d = mix(d, 0.024, smoothstep(0.45, 0.8, c));
  return mix(d, 0.018, smoothstep(0.8, 1.0, c));
}

vec3 bbGrade(vec3 col, float c) {
  float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
  col = mix(vec3(l), col, mix(0.25, 1.05, sqrt(max(c, 0.0)))); // neutral 0.45 -> ~0.79 saturation
  vec3 cool = vec3(0.9, 0.97, 1.06);
  // Golden hour warms the KEY light (create-world), not the whole picture: a mild cast here keeps sage in the shadows.
  vec3 warm = vec3(1.035, 1.0, 0.95);
  col *= mix(vec3(1.0), vec3(0.93, 0.95, 1.02), uNight); // night: a faint cool cast (ink navy, not electric blue)
  col *= mix(cool, mix(vec3(1.0), warm, uWarm), smoothstep(0.15, 0.9, c));
  col *= mix(0.34, 1.0, smoothstep(-0.05, 0.22, c)); // chaos is grey fog, only the low point is night
  // Night / low point: an ambient floor tinted navy so silhouettes never crush to black (~0.13 luminance).
  float dk = max(uNight, 1.0 - smoothstep(0.0, 0.1, c));
  col = max(col + vec3(0.06, 0.075, 0.10) * dk, vec3(0.19, 0.225, 0.29) * 0.8 * dk);
  // Dark theme, "moonlit": not a uniform dimming (that flattened floor, walls and furniture
  // into one murky value) but a contrast curve. pow() > 1 pulls shadows down harder than
  // lights, so the value steps (back wall > side wall > furniture > floor) spread apart, and
  // a cool blue cast with a small saturation lift keeps the sage family reading as colour.
  // The lamp is added after this, so it still pops.
  vec3 moon = pow(max(col, vec3(0.0)), vec3(1.55)) * mix(vec3(0.8, 0.95, 1.2), vec3(0.94, 0.98, 1.04), uNight) * 0.92;
  float ml = dot(moon, vec3(0.2126, 0.7152, 0.0722));
  moon = mix(vec3(ml), moon, mix(1.3, 0.85, uNight)); // night: ink-navy, not electric blue; the lamp pool stays the accent
  return mix(col, moon, uDark);
}

// The desk lamp as a hard-edged toon pool (3 bands, no glow): a cone of light on whatever
// lies below the shade, brightest on the desk top at night.
vec3 bbLamp(vec3 wp) {
  float h = uLampPos.y - wp.y;
  float below = step(0.04, h);
  // Tilted cone: its centre leans from the shade to the aim point, then drops straight below it.
  float lean = clamp(h / max(uLampPos.y - uLampAim.y, 0.01), 0.0, 1.0);
  float t = length(wp.xz - mix(uLampPos.xz, uLampAim.xz, lean)) / (0.35 + max(h, 0.0) * 0.85);
  float e = fwidth(t) + 1e-4; // anti-aliased hard edge
  float band = smoothstep(1.0 + e, 1.0 - e, t) * 0.3 + smoothstep(0.7 + e, 0.7 - e, t) * 0.3 + smoothstep(0.38 + e, 0.38 - e, t) * 0.4;
  // The desk is in the way: what reaches the floor below it is dimmer than the desk top.
  float blocked = mix(1.0, 0.4, smoothstep(0.55, 0.75, h));
  return uLampColor * band * below * blocked * (uLampIntensity / 1.5);
}

// Vignette + film grain in screen space (the "grade pass", folded into every material).
vec3 bbFinish(vec3 col, vec2 frag) {
  vec2 uv = frag / uResolution;
  col *= 1.0 - uVignette * smoothstep(0.45, 1.05, length((uv - 0.5) * vec2(1.25, 1.0)) * 1.35);
  return col + (bbHash(frag + fract(uTime) * 91.0) - 0.5) * uGrain;
}

// Full world treatment for a lit/unlit colour at a world position.
vec3 bbWorld(vec3 col, vec3 worldPos, float viewDist, vec2 frag, float limeGate) {
  vec2 mood = bbMood(frag);
  float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
  col = mix(col, vec3(l * 0.92), limeGate * (1.0 - mood.y)); // no lime before BudByte
  col = bbGrade(col, mood.x);
  col += bbLamp(worldPos) * max(1.0 - smoothstep(0.3, 0.7, mood.x), uNight) * 0.85;
  // Depth fog (exponent 1.7: starts earlier than a squared falloff so far desk rows recede),
  // tinted a touch toward the wall colour so distance reads as haze in the room, not grey.
  float f = 1.0 - exp(-pow(bbFogDensity(mood.x) * viewDist, 1.7));
  vec3 fogCol = bbFogColor(mood.x);
  fogCol = mix(fogCol, fogCol * vec3(0.93, 0.97, 0.94), smoothstep(0.45, 1.0, mood.x) * (1.0 - uNight));
  return bbFinish(mix(col, fogCol, f), frag);
}
`;
