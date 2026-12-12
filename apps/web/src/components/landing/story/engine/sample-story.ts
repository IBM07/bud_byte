import { EPILOGUE, chapterAt, stationAt, type ChapterId, type StationId } from "../chapters.ts";
import { smoothstep, track } from "./tracks.ts";

/*
 * sampleStory(p): the whole scene as a pure function of scroll progress (spec §5).
 * Deterministic and side-effect free: scrubbing backwards is free, any moment can be
 * jumped to, still frames render from it, and a bug reproduces from one number.
 *
 * Two axes: `clock` (time of day; drives the sun and the wall clock) and `clarity`
 * (mood; 0 chaos .. 1 clarity, NOT monotonic). P2 adds camera and pose tracks.
 */

export type StoryState = {
  p: number;
  chapter: ChapterId;
  /** 1-based chapter number. */
  n: number;
  /** 0..1 within the chapter. */
  local: number;
  /** Minutes since Monday 00:00 (Tuesday is +1440). */
  clock: number;
  /** Mood as one number (for CSS, HUD, non-wipe uses). */
  clarity: number;
  /** Mood right / left of the highlighter's edge (see uniforms.ts). */
  clarityFrom: number;
  clarityTo: number;
  arrivedFrom: number;
  arrivedTo: number;
  /** Highlighter sweep 0..1 (chapter 5). */
  wipe: number;
  /** Golden light 0..1 (chapter 8). */
  warm: number;
  /** Desk lamp 0..1 (the low point). */
  lamp: number;
  /** The takeaway dinner on Alex's desk 0..1 (the low point, gone by Tuesday). */
  takeaway: number;
  /** Handheld camera amount 0..1 (chapter 3; zeroed under reduced motion by the renderer). */
  shake: number;
  /** Thought cloud: 0 none, .25 risen, .5 popped, .75 returned, 1 on the board. */
  thoughts: number;
  /** Sticky notes / inbox overflow 0..1. */
  clutter: number;
  /** Camera through the phone screen 0..1..0 (chapter 5). */
  portal: number;
  /** Final pull-back into the logo 0..1 (chapter 9). */
  reveal: number;
  /** The "call Sam" note: 0 unsaid, 1 speech bubble, 2 scrap on the desk, 3 crumpled on
   *  the floor, 4 smoothed out again (chapter 5). Fractions are the moves between. */
  scrap: number;
  /** Unread count on Alex's monitor (chapter 3). */
  inbox: number;
  /** The wrong-attachment paper plane's flight to Priya's desk 0..1. */
  plane: number;
  /** The manager at the door 0..1 (in, frowning, gone before the low point). */
  manager: number;
  /** Alarm-red rim accents of the chaos chapters 0..1 (never alongside lime). */
  alarm: number;
  /** Alex away from the desk (ch7): 0 seated .. 0.15 standing .. 1 out of the door. */
  away: number;
  /** The phone buzzing with the nudge 0..1. */
  buzz: number;
  /** The PC filling in the viewing form by itself 0..1 (it then waits for approval). */
  form: number;
  /** Done ticks on the memory board (ch8); the call Sam card has its own, last. */
  ticks: number;
  heroTick: number;
  /** The right invoice's flight to Priya 0..1. */
  plane2: number;
  /** BudByte's lime badge on Alex 0..1. */
  badge: number;
  /** Page progress 0..1 over the stations after the story (0 inside the story). */
  q: number;
  /** The station q is in, or null inside the story. */
  station: StationId | null;
  /** The risk-tier ladder on Alex's monitor, rows revealing 0..1 (trust). */
  tiers: number;
  /** Night 0..1 (the faq): navy light, city windows lit, the lamp carries the desk. */
  night: number;
};

const WIPE_START = 0.45;
const WIPE_END = 0.48;

const clarityBefore = track([
  [0, 0.45],
  [0.08, 0.45],
  [0.19, 0.25],
  [0.32, 0.08],
  [0.36, 0],
]);
const clarityAfter = track([
  [WIPE_START, 0.55],
  [0.5, 0.55],
  [0.62, 0.8],
  [0.76, 0.95],
  [0.8, 1],
]);
const clock = track([
  [0, 492], // Mon 08:12
  [0.08, 515],
  [0.19, 640], // 10:40
  [0.215, 672], // 11:12: the 11:00 started without Alex
  [0.32, 940], // 15:40
  [0.36, 1085], // 18:05
  [0.44, 1090], // 18:10
  [0.505, 1100],
  [0.52, 1950], // the night skip: Tue 08:30
  [0.6, 1975],
  [0.63, 2285], // the morning flies by: Tue 14:05 as chapter 7 opens
  [0.745, 2301], // 14:21, the approval request arrives
  [0.78, 2410],
  [0.82, 2430], // 16:30
  [1, 2550], // 18:30
]);
const warm = track([
  [0, 0.1],
  [0.3, 0],
  [0.76, 0],
  [0.82, 1],
  [0.92, 1],
  [1, 0.7],
]);
const lamp = track([
  [0.3, 0],
  [0.34, 1],
  [0.46, 1],
  [0.5, 0],
]);
// Dinner at the desk: lands as the lamp comes on (18:05), cleared in the night skip.
const takeaway = track([
  [0.33, 0],
  [0.34, 1],
  [0.51, 1],
  [0.52, 0],
]);
const shake = track([
  [0.19, 0],
  [0.21, 1],
  [0.3, 1],
  [0.32, 0],
]);
const thoughts = track([
  [0.06, 0],
  [0.12, 0.25],
  [0.19, 0.5],
  [0.5, 0.5],
  [0.56, 0.75],
  [0.6, 1],
]);
const clutter = track([
  [0.19, 0],
  [0.3, 1],
  [0.5, 1],
  [0.62, 0],
]);
const portal = track([
  [0.4, 0],
  [0.43, 1],
  [0.455, 1],
  [0.47, 0],
]);
const scrap = track([
  [0.006, 0],
  [0.016, 1], // "call Sam": the bubble pops
  [0.03, 1],
  [0.05, 2], // folds into a scrap and settles by the monitor
  [0.27, 2],
  [0.31, 3], // slides off the desk, crumpled on the floor
  [0.44, 3],
  [0.47, 4], // the wipe smooths it out
  [0.555, 4],
  [0.6, 5], // up onto the memory board, the first card
]);
const away = track([
  [0.69, 0],
  [0.722, 1], // stands, walks out of the door
  [0.765, 1],
  [0.795, 0], // walks back in and sits down
]);
const buzz = track([
  [0.662, 0],
  [0.668, 1],
  [0.686, 1],
  [0.69, 0],
]);
const form = track([
  [0.727, 0],
  [0.736, 1],
]);
const ticks = track([
  [0.8, 0],
  [0.834, 1],
]);
const heroTick = track([
  [0.836, 0],
  [0.844, 1],
]);
const plane2 = track([
  [0.805, 0],
  [0.822, 1],
]);
const badge = track([
  [0.775, 0],
  [0.785, 1],
]);
const inbox = track([
  [0.2, 12],
  [0.3, 87],
  [0.5, 87],
  [0.62, 0],
]);
const plane = track([
  [0.262, 0],
  [0.282, 1],
]);
const manager = track([
  [0.276, 0],
  [0.292, 1],
  [0.322, 1],
  [0.336, 0],
]);
const alarm = track([
  [0.2, 0],
  [0.24, 1],
  [0.32, 1],
  [0.345, 0],
]);
const reveal = track([
  [0.88, 0],
  [1, 1],
]);

const clamp01 = (x: number) => Math.min(1, Math.max(0, x));

export function sampleStory(input: number): StoryState {
  const p = clamp01(input);
  const ch = chapterAt(p);
  const wipe = smoothstep(WIPE_START, WIPE_END, p);
  const before = clarityBefore(p);
  const after = p >= WIPE_START ? clarityAfter(p) : before;
  const arrived = p >= WIPE_START ? 1 : 0;
  return {
    p,
    chapter: ch.id,
    n: ch.n,
    local: (p - ch.start) / (ch.end - ch.start),
    clock: clock(p),
    clarity: before + (after - before) * wipe,
    clarityFrom: before,
    clarityTo: after,
    arrivedFrom: 0,
    arrivedTo: arrived,
    wipe,
    warm: warm(p),
    lamp: lamp(p),
    takeaway: takeaway(p),
    shake: shake(p),
    thoughts: thoughts(p),
    clutter: clutter(p),
    portal: portal(p),
    reveal: reveal(p),
    scrap: scrap(p),
    inbox: Math.round(inbox(p)),
    plane: plane(p),
    manager: manager(p),
    alarm: alarm(p),
    away: away(p),
    buzz: buzz(p),
    form: form(p),
    ticks: ticks(p),
    heroTick: heroTick(p),
    plane2: plane2(p),
    badge: badge(p),
    q: 0,
    station: null,
    tiers: 0,
    night: 0,
  };
}

/*
 * The epilogue: the same day runs on, evening to the next morning, over the stations
 * (chapters.ts EPILOGUE). Tracks are keyed on q; each starts at the story's final value
 * (sampleStory(1)) so the hand-over is seamless. Station i spans [i/6, (i+1)/6] and its
 * shot (shots.ts EPI_SHOTS) is in place from i+0.3 to i+0.8 (in stations), so beats are
 * keyed to happen while their shot holds.
 */
const E = EPILOGUE.length;
const at6 = (i: number, f = 0) => (i + f) / E;
const eClock = track([
  [0, 2550], // Tue 18:30, where the story ends
  [0.1, 2580], // 19:00 (trust arrives)
  [at6(1, 0.3), 2600],
  [at6(2, 0.3), 2620],
  [at6(3, 0.3), 2640], // 20:00
  [at6(4, 0.3), 2820], // 23:00 (the night)
  [at6(4, 0.8), 2860],
  [0.88, 3300], // the night flies by
  [1, 3370], // Wed 08:10
]);
const eWarm = track([
  [0, 0.7],
  [0.08, 0.6],
  [at6(1), 0.55],
  [at6(2), 0.4],
  [0.5, 0.2],
  [0.65, 0],
  [0.84, 0],
  [0.97, 0.7],
]);
const eLamp = track([
  [0.6, 0],
  [0.71, 1],
  [0.84, 1],
  [0.93, 0],
]);
const eNight = track([
  [0.62, 0],
  [0.71, 1],
  [0.84, 1],
  [0.93, 0],
]);
const eTiers = track([
  [0, 0],
  [0.12, 1], // all four tiers stand by the time the monitor shot has arrived
  [0.4, 1],
  [0.47, 0], // gone before how-3, where the same monitor shows the Approve? card
]);
// The beats replay what the story already showed, so each happens once more on its station:
// the board ticks (reset while the camera is on the phone), the lime plane (reset off-camera).
const eTicks = track([
  [0.19, 1],
  [0.25, 0],
  [0.37, 0],
  [0.41, 1],
]);
const eHeroTick = track([
  [0.19, 1],
  [0.25, 0],
  [0.385, 0],
  [0.415, 1],
]);
const ePlane2 = track([
  [0.22, 1],
  [0.28, 0],
  [0.585, 0], // how-3 opens on the monitor's Approve? card (0.55..0.585)...
  [0.665, 1], // ...then the approved plane flies while the side-on shot holds (0.645..0.667)
]);
const eBuzz = track([
  [0.39, 0],
  [0.41, 0.55],
  [0.5, 0.55],
  [0.53, 0],
]);
/** Alex heads home after how-3 and walks back in as the closer's door shot arrives. */
const eAway = track([
  [0.64, 0],
  [0.71, 1],
  [0.8333, 1],
  [0.95, 0],
]);

/** Page-aware sample: the story at p, then (q > 0) the epilogue on top of its last frame. */
export function samplePage(p: number, q: number): StoryState {
  const qq = clamp01(q);
  if (!(qq > 0)) return sampleStory(p);
  return {
    ...sampleStory(1),
    q: qq,
    station: stationAt(qq),
    clock: eClock(qq),
    warm: eWarm(qq),
    lamp: eLamp(qq),
    night: eNight(qq),
    tiers: eTiers(qq),
    ticks: eTicks(qq),
    heroTick: eHeroTick(qq),
    plane2: ePlane2(qq),
    buzz: eBuzz(qq),
    away: eAway(qq),
  };
}

export function clockLabel(minutes: number): string {
  const m = Math.floor(minutes);
  const day = m >= 2880 ? "Wednesday" : m >= 1440 ? "Tuesday" : "Monday";
  const inDay = m % 1440;
  const hh = String(Math.floor(inDay / 60)).padStart(2, "0");
  const mm = String(inDay % 60).padStart(2, "0");
  return `${day} ${hh}:${mm}`;
}

/** Scene colours shared by the shader and the non-3D stage (derived from the tokens). */
export const SCENE = {
  lamp: "#F2C77A",
  inkOnDark: "rgb(233 239 235 / 0.82)",
  inkOnLight: "rgb(23 32 28 / 0.86)",
} as const;

/* JS mirror of the shader's fog ramp (uniforms.ts bbFogColor), for the non-3D stage. */
type RGB = [number, number, number];
const hex = (c: RGB) => `#${c.map((v) => Math.round(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, "0")).join("")}`;
const mix = (a: RGB, b: RGB, t: number): RGB => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const RAMP = {
  light: {
    night: [0.09, 0.12, 0.19] as RGB, // lifted navy (uniforms.ts bbFogColor)
    grey: [0.557, 0.588, 0.565] as RGB,
    sage: [0.788, 0.816, 0.796] as RGB,
    paper: [242 / 255, 244 / 255, 240 / 255] as RGB,
    golden: [0.957, 0.922, 0.867] as RGB,
  },
  dark: {
    night: [0.04, 0.055, 0.09] as RGB,
    grey: [0.09, 0.12, 0.18] as RGB,
    sage: [0.07, 0.1, 0.14] as RGB,
    paper: [14 / 255, 20 / 255, 18 / 255] as RGB,
    golden: [0.1, 0.1, 0.1] as RGB,
  },
};

function moodRgb(c: number, warmth: number, dark: boolean): RGB {
  const r = dark ? RAMP.dark : RAMP.light;
  let col = mix(r.night, r.grey, smoothstep(0, 0.2, c));
  col = mix(col, r.sage, smoothstep(0.2, 0.45, c));
  col = mix(col, r.paper, smoothstep(0.45, 0.85, c));
  return mix(col, r.golden, warmth * smoothstep(0.85, 1, c));
}

export function moodColor(c: number, warmth: number, dark: boolean): string {
  return hex(moodRgb(c, warmth, dark));
}

/** Navy the stage (and the shader's fog) sinks to at night. */
const NIGHT_NAVY: Record<"light" | "dark", RGB> = { light: [0.114, 0.149, 0.251], dark: [0.071, 0.102, 0.18] };

/** The stage's flat colour for a state: the mood colour, sunk toward navy at night. */
export function stageColor(s: StoryState, dark: boolean): string {
  const base = moodRgb(s.clarity, s.warm * (1 - s.reveal), dark);
  return hex(mix(base, NIGHT_NAVY[dark ? "dark" : "light"], s.night));
}
