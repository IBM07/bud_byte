import {
  AmbientLight,
  BackSide,
  Mesh as ThreeMesh,
  Color,
  DirectionalLight,
  HemisphereLight,
  MathUtils,
  MeshDepthMaterial,
  PCFShadowMap,
  PerspectiveCamera,
  RGBADepthPacking,
  Scene,
  Vector2,
  WebGLRenderer,
  type LineSegments,
  type Material,
  type Mesh,
  type Object3D,
  type Texture,
  type WebGLProgramParametersWithUniforms,
} from "three";

import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

import { labelAt } from "../chapters";
import { ALEX_PALETTE, createCharacter, type Character } from "./character/alex";
import { createCast, type Cast } from "./character/cast";
import { POSES, walkPose } from "./character/poses";
import { createBackdrop } from "./materials/screen";
import { toon } from "./materials/world-material";
import { readPalette, type Palette } from "./palette";
import { createGovernor, createJumpGate, createMedian, startLevel, type Level } from "./perf/governor";
import { createResolution, ratioRange } from "./perf/resolution";
import { createShadowSchedule } from "./perf/shadow-schedule";
import { epiPoseAt, poseAt } from "./pose-track";
import { glassesGeometry, lanyardGeometry, neckHeadphonesGeometry } from "./props/alex-accessories";
import { createClutter, type Clutter } from "./props/clutter";
import { createDust, type Dust } from "./props/dust";
import { createHeroScrap, type HeroScrap } from "./props/hero-scrap";
import { BOARD_CARD_SCALE, BOARD_SLOTS, createOffice, OFFICE, type Office } from "./props/office";
import { createPhoneScreen, type PhoneScreen } from "./props/phone-screen";
import { createTicks, type Ticks } from "./props/ticks";
import { createPaperPlane, type PaperPlane } from "./props/plane";
import { createShadows } from "./props/shadows";
import { createThoughts, type Thoughts } from "./props/thoughts";
import { samplePage, type StoryState } from "./sample-story";
import { epiShotAt, lensFor, shotAt, skylineVisibility, type Rect } from "./shots";
import { U } from "./uniforms";

/*
 * The world (spec §4-§5), plain three.js with no React inside. The page feeds it story
 * progress p; it eases p (critically damped) and renders sampleStory(p) every frame:
 * camera from the shot track (framed for the box's aspect), Alex from the pose track,
 * light and fog from the mood, the wall clock and sun from the story clock.
 *
 * Budgets (P0, spec §8): the world is built in slices and warmed up one material per task
 * before the first frame; the drawing buffer's pixel ratio follows the frame time
 * continuously (perf/resolution.ts, a resize, no rebuild) inside a pixel budget; only when
 * it is at its floor does the governor step a rebuild level down (shadows, outlines, lite);
 * rAF stopped off screen or in a hidden tab, everything disposed (context released) on unmount.
 */

const THOUGHTS = [
  "call Sam about the flat",
  "11:00 stand-up",
  "Priya: invoice",
  "Q3 deck is in... ?",
  "dentist moved to Tue 4pm",
  "Mum's birthday Sat!!",
  "renew passport (June)",
  "where did I save the tax pdf",
  "book car service",
  "text Leo back",
  "return library books",
  "water the plants",
  "buy oat milk",
  "what was her name again",
  "send the right attachment",
  "lunch with Dana?",
];
/** Atlas cells that come back onto the board, in slot order 1..11 (slot 0: the real note). */
const BOARD_THOUGHTS = [1, 2, 3, 14, 13, 4, 7, 5, 6, 8, 9];
const HERO_CELL = 0;
/** Scrolling past ch7.approve approves for the visitor. */
const APPROVE_P = labelAt("ch7.approve"); // "call Sam about the flat": highlighted once BudByte arrives

/** Alex heads out below this q (the night walk) and comes back in above it (sunrise). */
const EPI_RETURN_Q = 0.75;
const MOON = new Color("#A2ABC2");
const HEMI_SKY_NIGHT = new Color("#646C88");
const HEMI_GROUND_NIGHT = new Color("#272D40");
// Day lighting: a bright sky against a cool, darker ground bounce (shadows read cool, light warm).
const HEMI_SKY_DAY = new Color("#FBFCF7");
const HEMI_GROUND_DAY = new Color("#7C8A91");
const HEMI_SKY_GOLD = new Color("#CFE0F2"); // cool fill against the warm key at golden hour
const HEMI_GROUND_GOLD = new Color("#6F8588");
const SUN_DAY = new Color("#FFEBC8");
const SUN_GOLD = new Color("#FFD9A0");
const AMBIENT_DAY = new Color("#D5DEEE");
const AMBIENT_NIGHT = new Color("#535D7C");
/** Window-side cool fill: silhouettes read at the low point and at night. */
const RIM_FILL = new Color("#86A5DC");
/** The same fill at night: a grey-slate, so the room reads ink navy, not electric blue. */
const RIM_NIGHT = new Color("#8F97AE");

/** Chapter 2's legible thoughts: atlas cell, where it floats (world m), and its tilt. */
const LEAD_SLOTS = [
  { cell: 1, x: -0.95, y: 1.95, z: 0.35, tilt: 0.08 }, // 11:00 stand-up
  { cell: 2, x: 0.05, y: 2.15, z: 0.25, tilt: -0.06 }, // Priya: invoice
  { cell: 3, x: -0.7, y: 2.35, z: 0.1, tilt: 0.05 }, // Q3 deck is in... ?
  { cell: 14, x: 0.2, y: 1.85, z: 0.45, tilt: -0.1 }, // send the right attachment
  { cell: 13, x: -1.0, y: 1.75, z: 0.5, tilt: 0.1 }, // what was her name again
  { cell: 4, x: -0.25, y: 2.3, z: 0.3, tilt: -0.04 }, // dentist moved to Tue 4pm
  { cell: 7, x: 0.15, y: 2.05, z: 0.4, tilt: 0.07 }, // where did I save the tax pdf
] as const;

type Settings = {
  /** Drawing-buffer pixel budget. */
  pixels: number;
  dprCap: number;
  /** Lowest pixel ratio the resolution controller may drop to. */
  floor: number;
  outlines: boolean;
  edges: boolean;
  grain: number;
  thoughts: number;
  atlas: number;
  detail: number;
  /** Canvas-text scale: 2 draws screens and notes at twice the pixels (crisp at DPR 2). */
  text: number;
  /** Sun shadow map size; 0 = no real shadows (blob shadows only). */
  shadow: number;
};

function settingsFor(level: Level): Settings {
  const full: Settings = { pixels: 6e6, dprCap: 2, floor: 1, outlines: true, edges: true, grain: 0.02, thoughts: 48, atlas: 2048, detail: 2, text: 2, shadow: 2048 };
  switch (level) {
    case "ultra":
      return { ...full, pixels: 9e6, dprCap: 3, grain: 0.02, atlas: 4096, shadow: 4096 };
    case "full":
      return full;
    case "no-shadows":
      return { ...full, shadow: 0 };
    case "no-outlines":
      return { ...full, shadow: 0, outlines: false, edges: false };
    case "lite":
      return { pixels: 2.5e6, dprCap: 1.5, floor: 0.85, outlines: false, edges: false, grain: 0, thoughts: 20, atlas: 1024, detail: 1, text: 1, shadow: 0 };
  }
}

/** Settings that need the props rebuilt (everything else is a cheap knob). */
const rebuildKey = (x: Settings) => [x.outlines, x.edges, x.thoughts, x.atlas, x.detail, x.text].join();

export type WorldStats = {
  level: Level;
  fps: number;
  calls: number;
  triangles: number;
  dpr: number;
  width: number;
  height: number;
  /** Real sun shadows on. */
  shadows: boolean;
  /** Current resolution as a fraction of the most the level allows (1 = full). */
  res: number;
};

/** Depth pass for the sun shadow that ignores the back wall: the sun is behind it. */
function createWalllessDepth() {
  const m = new MeshDepthMaterial({ depthPacking: RGBADepthPacking });
  m.onBeforeCompile = (sh: WebGLProgramParametersWithUniforms) => {
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nvarying float vWallZ;\nvarying float vWallY;")
      .replace("#include <project_vertex>", "#include <project_vertex>\nvec4 bbW = modelMatrix * vec4(transformed, 1.0);\nvWallZ = bbW.z;\nvWallY = bbW.y;");
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying float vWallZ;\nvarying float vWallY;")
      .replace("#include <clipping_planes_fragment>", "#include <clipping_planes_fragment>\nif (vWallZ < -3.1 || vWallY > 2.7) discard;");
  };
  m.customProgramCacheKey = () => "bb-depth-wallless-2";
  return m;
}


export type World = ReturnType<typeof createWorld>;

export function createWorld(
  host: HTMLElement,
  opts: {
    tier: 1 | 2 | 3;
    reducedShake?: boolean;
    /** The free region (the picture box) in viewport CSS px: where the shot's subject is framed. */
    frame?: () => DOMRect | null;
    onReady: () => void;
    onLost?: () => void;
  },
) {
  let level: Level = startLevel(opts.tier);
  let s = settingsFor(level);
  // The first ~2 s of frames (shader compiles, texture uploads) say nothing about the GPU.
  const governor = createGovernor(level, { initialSettleMs: 2000 });

  const renderer = new WebGLRenderer({ antialias: opts.tier >= 2, powerPreference: "high-performance", alpha: false });
  // Real shadows are tier 2+; the map is redrawn only when something moved (updateShadows).
  renderer.shadowMap.enabled = opts.tier >= 2;
  renderer.shadowMap.type = PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.domElement.style.cssText = "display:block;width:100%;height:100%";
  host.appendChild(renderer.domElement);
  const onLost = (e: Event) => {
    e.preventDefault();
    opts.onLost?.();
  };
  renderer.domElement.addEventListener("webglcontextlost", onLost);

  const scene = new Scene();
  const camera = new PerspectiveCamera(34, 1, 0.05, 80);
  let pal: Palette = readPalette();
  U.uDark.value = pal.dark ? 1 : 0;

  scene.add(createBackdrop());
  const hemi = new HemisphereLight(HEMI_SKY_DAY.clone(), HEMI_GROUND_DAY.clone(), 1.05);
  const ambient = new AmbientLight(AMBIENT_DAY.clone(), 0.3);
  const sun = new DirectionalLight(SUN_DAY.clone(), 2.0);
  // From behind the window (x +, z -): a cool rim on Alex and the desk; off in daylight, no shadows.
  const rimFill = new DirectionalLight(RIM_FILL.clone(), 0);
  rimFill.position.set(3.2, 2.4, -5);
  scene.add(hemi, ambient, sun, sun.target, rimFill, rimFill.target);
  // A tight box around the office set (x -6.5..6.5, z -4..3 as seen from the sun); bias against acne.
  Object.assign(sun.shadow.camera, { left: -6.5, right: 6.5, top: 5, bottom: -5, near: 0.5, far: 24 });
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.bias = -0.0006;
  sun.shadow.normalBias = 0.045;
  // Gentle: faint (the contact blobs carry the grounding) and a wide PCF kernel so edges are soft, not noisy.
  sun.shadow.intensity = 0.45;
  sun.shadow.radius = 4;
  const depthMat = createWalllessDepth();
  const slice = () => new Promise<void>((r) => setTimeout(r, 0));
  const maxAniso = renderer.capabilities.getMaxAnisotropy();

  // Assigned by build(), which runs in slices below (and again on rebuild levels).
  let office!: Office;
  let alex!: Character;
  let thoughts!: Thoughts;
  let shadows: ReturnType<typeof createShadows> | undefined;
  let scrap!: HeroScrap;
  let clutter!: Clutter;
  let cast!: Cast;
  let plane!: PaperPlane;
  let dust!: Dust;
  let ticks!: Ticks;
  let phoneScreen!: PhoneScreen;
  let plane2!: PaperPlane;
  let badge!: ThreeMesh;

  // Everything a build adds to the scene, so a teardown is safe at any point (also half-way).
  const owned: { nodes: Object3D[]; dispose: () => void }[] = [];
  const own = (nodes: Object3D[], dispose: () => void) => {
    if (nodes.length) scene.add(...nodes); // add() with no arguments logs an error
    owned.push({ nodes, dispose });
  };
  let epoch = 0; // bumped by every (re)build and dispose: an older build in flight stops
  let built = false;
  let disposed = false;
  let stale = false; // the theme changed while building

  /** Builds the props one slice at a time: no single task builds more than a prop or two. */
  const build = async (id: number) => {
    const next = async () => {
      await slice();
      return !disposed && id === epoch;
    };
    // The renderer's GPU context was just created in this task: the first prop waits a slice.
    if (!(await next())) return false;
    office = createOffice({ edges: s.edges, detail: s.detail });
    own([office.root], () => office.dispose());
    if (!(await next())) return false;
    alex = createCharacter(ALEX_PALETTE, { outlines: s.outlines, detail: s.detail });
    alex.root.position.set(...OFFICE.alex);
    alex.root.rotation.y = Math.PI / 2; // faces +x, toward the monitor
    own([alex.root], () => alex.dispose());
    {
      // Alex's own things ride on the rig: glasses on the head, headphones round the neck, a lanyard.
      const kit = [
        [glassesGeometry(s.detail), alex.joints.head],
        [neckHeadphonesGeometry(s.detail), alex.joints.chest],
        [lanyardGeometry(), alex.joints.chest],
      ] as const;
      const kitMat = toon("#ffffff", { vertexColors: true, key: "toon-vc" });
      for (const [geo, joint] of kit) joint.add(new ThreeMesh(geo, kitMat));
      own([], () => {
        kit.forEach(([geo]) => geo.dispose());
        kitMat.dispose();
      });
    }
    shadows = createShadows([
      { x: OFFICE.alex[0] + 0.05, y: 0, z: 0, w: 1.0, d: 0.9 },
      { x: 0.42, y: 0, z: 0, w: 1.3, d: 1.9, strength: 0.55 },
      { x: 0.3, y: 0.765, z: -0.1, w: 0.7, d: 0.9, strength: 0.35 },
      { x: -2.5, y: 0, z: -1.4, w: 1.2, d: 1.8, strength: 0.5 },
      { x: 2.85, y: 0, z: -2.15, w: 1.5, d: 1.5, strength: 0.5 },
      { x: OFFICE.emptyChair[0], y: 0, z: OFFICE.emptyChair[2], w: 0.7, d: 0.7, strength: 0.5 },
    ]);
    const blobs = shadows;
    own(blobs.meshes, () => blobs.dispose());
    if (!(await next())) return false;
    thoughts = createThoughts(s.thoughts, s.atlas);
    own([thoughts.mesh], () => thoughts.dispose());
    if (!(await next())) return false;
    thoughts.redraw(THOUGHTS, pal, new Set([HERO_CELL]));
    if (!(await next())) return false;
    // Chapter props (P3): the "call Sam" note, the pile-up, the cast, the plane, the dust.
    scrap = createHeroScrap(pal, s.text);
    own([scrap.mesh], () => scrap.dispose());
    if (!(await next())) return false;
    clutter = createClutter(pal, s.text);
    own([clutter.notes, clutter.screen], () => clutter.dispose());
    if (!(await next())) return false;
    cast = createCast();
    own([cast.meeting, cast.manager], () => cast.dispose());
    plane = createPaperPlane([0.3, 0.86, 0.15], [-2.42, 0.775, -1.3]);
    own([plane.root], () => plane.dispose());
    dust = createDust(OFFICE.lamp, OFFICE.lampAim, s.detail >= 2 ? 260 : 110);
    own([dust.points], () => dust.dispose());
    if (!(await next())) return false;
    // P4: done ticks, the phone's face, the right invoice, BudByte's badge on Alex.
    ticks = createTicks(BOARD_SLOTS.length, pal, 128 * s.text);
    own([ticks.mesh], () => ticks.dispose());
    phoneScreen = createPhoneScreen(pal, s.text);
    phoneScreen.mesh.position.set(OFFICE.phone[0], OFFICE.phone[1] + 0.0052, OFFICE.phone[2]);
    phoneScreen.mesh.rotation.set(-Math.PI / 2, office.phone.rotation.y, 0, "YXZ");
    own([phoneScreen.mesh], () => phoneScreen.dispose());
    plane2 = createPaperPlane([0.3, 0.86, 0.15], [-2.38, 0.775, -1.0], { color: pal.mark, lime: true });
    own([plane2.root], () => plane2.dispose());
    badge = new ThreeMesh(new RoundedBoxGeometry(0.06, 0.08, 0.012, 1, 0.006), toon(pal.mark, { lime: true, key: "toon-lime" }));
    badge.position.set(0.1, 0.36, 0.13);
    alex.joints.chest.add(badge);
    const b = badge;
    own([], () => {
      b.geometry.dispose();
      (b.material as Material).dispose();
    });
    for (const t of textures()) t.anisotropy = maxAniso; // crisp text at oblique angles
    markShadows();
    applyShadows();
    return true;
  };
  const textures = (): Texture[] => [thoughts.texture, scrap.texture, clutter.texture, ticks.texture, phoneScreen.texture];
  const teardown = () => {
    for (const o of owned) {
      scene.remove(...o.nodes);
      o.dispose();
    }
    owned.length = 0;
  };

  // ---- real shadows: only the sun casts, only the office set receives
  const markShadows = () => {
    const mark = (root: Object3D, inOffice = false) =>
      root.traverse((o) => {
        const m = o as Mesh;
        if (!m.isMesh) return;
        const mat = m.material as Material;
        if (mat.side === BackSide || mat.transparent) return; // outline hulls and glass cast nothing
        for (let a = o.parent; a; a = a.parent) if (a.name === "skyline") return; // outside the window
        m.castShadow = true;
        m.receiveShadow = (mat as { isMeshToonMaterial?: boolean }).isMeshToonMaterial === true;
        if (inOffice) m.customDepthMaterial = depthMat;
      });
    mark(office.root, true);
    for (const r of [alex.root, cast.meeting, cast.manager, plane.root, plane2.root]) mark(r);
  };
  const shadowSchedule = createShadowSchedule();
  let shadowPrev = NaN;
  /** The shadow map follows the level: size, on/off, and how strong the blob shadows stay. */
  const applyShadows = () => {
    const on = renderer.shadowMap.enabled && s.shadow > 0;
    const sh = sun.shadow;
    if (!on || sh.mapSize.x !== s.shadow) {
      sh.map?.dispose();
      sh.map = null;
    }
    if (on) sh.mapSize.set(s.shadow, s.shadow);
    sun.castShadow = on;
    shadows?.setStrength(on ? 0.4 : 1); // faint contact darkening under real shadows
    shadowSchedule.reset(); // redraw the map on the next frame
  };
  /** Redraws the shadow map per shadow-schedule.ts: throttled while moving, skipped in a fast scroll, once more when it settles. */
  const updateShadows = (p: number) => {
    if (!sun.castShadow) return;
    const dp = Number.isNaN(shadowPrev) ? 0 : Math.abs(p - shadowPrev);
    shadowPrev = p;
    if (shadowSchedule.step(dp, paused)) renderer.shadowMap.needsUpdate = true;
  };

  // ---- size: the canvas fills the whole fixed layer; the pixel ratio is dynamic (resolution.ts)
  const size = new Vector2();
  let cssW = Math.max(1, host.clientWidth);
  let cssH = Math.max(1, host.clientHeight);
  // The free region only moves when the layout does (the layer is fixed), so measure on resize.
  let free: Rect = { x: 0, y: 0, w: 1, h: 1 };
  let lens = ""; // key of the projection last applied (fov, aspect, view offset)
  const measureFree = () => {
    const r = opts.frame?.();
    free = r ? { x: r.left, y: r.top, w: r.width, h: r.height } : { x: 0, y: 0, w: cssW, h: cssH };
  };
  /** The ratio range the level allows here: the device, the level's cap and the pixel budget. */
  const ratioBounds = () => {
    return ratioRange({ dpr: window.devicePixelRatio, dprCap: s.dprCap, pixels: s.pixels, w: cssW, h: cssH, floor: s.floor });
  };
  // Starts below the cap and grows into it: a weak GPU never sees the full-res first seconds.
  const resolution = createResolution({ ...ratioBounds(), start: 1.5 });
  const applyRatio = () => {
    renderer.setPixelRatio(resolution.ratio);
    renderer.setSize(cssW, cssH, false);
    renderer.getDrawingBufferSize(size);
    U.uResolution.value.copy(size);
  };
  const resize = () => {
    cssW = Math.max(1, host.clientWidth);
    cssH = Math.max(1, host.clientHeight);
    measureFree();
    const b = ratioBounds();
    resolution.setBounds(b.floor, b.cap);
    applyRatio();
    lens = ""; // force placeCamera to re-apply the projection
    // A resize's own hitch is not evidence about the GPU.
    resolution.skip(30);
    governor.skip(30);
  };
  resize();

  const setLevel = (next: Level) => {
    const prev = s;
    level = next;
    s = settingsFor(next);
    if (rebuildKey(prev) !== rebuildKey(s)) void rebuild();
    else if (built) applyShadows();
    resize();
  };
  /** Rebuild levels: the props are torn down and rebuilt in slices; frames pause meanwhile. */
  const rebuild = async () => {
    const id = ++epoch;
    built = false;
    teardown();
    if (!(await build(id))) return;
    built = true;
    initTextures();
    resolution.skip(60);
    governor.skip(60);
    governor.skipFor(2000);
    if (stale) restyle();
    start();
  };

  // ---- the frame -----------------------------------------------------------------------
  let target = 0;
  let eased = 0;
  // Page progress q (the stations after the story), eased the same way.
  let targetQ = 0;
  let easedQ = 0;
  let raf = 0;
  // A wheel jump keeps the eased scroll travelling (new textures, shadow redraws) for about a
  // second after the frame that jumped, so the gate stays shut for 1.5 s, not 0.5 s.
  const jumpGate = createJumpGate(0.02, 1500);
  const medianMs = createMedian(30);
  let last = performance.now();
  let warmed = false;
  let visible = true;
  let frames = 0;
  let fpsWindowStart = performance.now();
  const stats: WorldStats = { level, fps: 0, calls: 0, triangles: 0, dpr: 1, width: 0, height: 0, shadows: false, res: 1 };
  let visitorApproved = false; // the visitor tapped Approve in the chat card
  let worldTime = 0; // idle-motion clock (s); stands still while paused
  let paused = false;

  // Pointer parallax: a damped nudge of the shot's yaw/pitch, fine pointers only.
  const PARALLAX = { yaw: 1.2, pitch: 0.8, rate: 12 }; // degrees, degrees, 1/s (~80 ms)
  const parallaxOn =
    !window.matchMedia("(prefers-reduced-motion: reduce)").matches && window.matchMedia("(pointer: fine)").matches;
  const pointer = { x: 0, y: 0 }; // -1..1 from the viewport centre
  const nudge = { x: 0, y: 0 };
  const onPointer = (e: PointerEvent) => {
    pointer.x = Math.max(-1, Math.min(1, (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1));
    pointer.y = Math.max(-1, Math.min(1, (e.clientY / Math.max(1, window.innerHeight)) * 2 - 1));
  };
  if (parallaxOn) window.addEventListener("pointermove", onPointer, { passive: true });

  // Opening idle push-in: while the poster frame holds (p ~ 0) the camera drifts in 4% over
  // 8 s (eased); it eases back to the true shot as scroll starts (p 0 -> 0.01). Off under reduced motion.
  const pushOn = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const pushRadius = (st: StoryState, time: number) => {
    if (!pushOn || st.q > 0) return 1;
    const t = Math.min(1, time / 8);
    const eased = t * t * (3 - 2 * t);
    return 1 - 0.04 * eased * (1 - MathUtils.smoothstep(st.p, 0, 0.01));
  };

  const placeCamera = (st: StoryState, time: number) => {
    const shot = st.q > 0 ? epiShotAt(st.q) : shotAt(st.p);
    const cam = lensFor(
      { ...shot, radius: shot.radius * pushRadius(st, time), yaw: shot.yaw + nudge.x * PARALLAX.yaw, pitch: shot.pitch - nudge.y * PARALLAX.pitch },
      { w: cssW, h: cssH },
      free,
    );
    const shake = opts.reducedShake ? 0 : st.shake * 0.012;
    camera.position.set(
      cam.position[0] + Math.sin(time * 7.1) * shake,
      cam.position[1] + Math.sin(time * 9.3 + 1) * shake,
      cam.position[2],
    );
    // The city belongs behind the window only: fade it out above the wall / outside the room.
    office.skyline.setVisibility(skylineVisibility(cam.position));
    const o = cam.offset;
    const key = `${cam.fov}|${cam.aspect}|${o.fullW}|${o.fullH}|${o.x}|${o.y}|${o.w}|${o.h}`;
    if (key !== lens) {
      lens = key;
      camera.fov = cam.fov;
      camera.aspect = cam.aspect;
      camera.setViewOffset(o.fullW, o.fullH, o.x, o.y, o.w, o.h);
      camera.updateProjectionMatrix();
    }
    camera.lookAt(cam.target[0], cam.target[1], cam.target[2]);
  };

  const applyState = (st: StoryState, time: number) => {
    placeCamera(st, time); // first: billboards below face the camera
    U.uTime.value = time;
    U.uAlarm.value = st.alarm;
    U.uNight.value = st.night;
    U.uClarityFrom.value = st.clarityFrom;
    U.uClarityTo.value = st.clarityTo;
    U.uArrivedFrom.value = st.arrivedFrom;
    U.uArrivedTo.value = st.arrivedTo;
    U.uWipe.value = st.wipe;
    U.uWarm.value = st.warm;
    U.uLampIntensity.value = st.lamp * 1.5;
    U.uLampPos.value.set(...OFFICE.lamp);
    U.uLampAim.value.set(...OFFICE.lampAim);
    U.uVignette.value = 0.1;
    U.uGrain.value = s.grain;

    // Sun from the story clock: low and warm in the morning and late afternoon.
    const inDay = st.clock % 1440;
    const dayT = MathUtils.clamp((inDay - 360) / (1200 - 360), 0, 1); // 06:00 .. 20:00
    const elev = Math.sin(dayT * Math.PI);
    sun.position.set(3.5 - dayT * 7, 1.2 + elev * 5, -6);
    sun.target.position.set(0, 0, 0);
    sun.color.copy(SUN_DAY).lerp(SUN_GOLD, st.warm); // the warmth lives in the key light only
    sun.intensity = MathUtils.lerp(1.4, 2.1, elev) * MathUtils.lerp(0.25, 1, MathUtils.smoothstep(st.clarity, 0, 0.25));
    hemi.intensity = MathUtils.lerp(0.35, 1.05, MathUtils.smoothstep(st.clarity, 0, 0.3));
    // Night (faq): the sun is gone, a cool navy sky-light keeps the room legible, the lamp does the rest.
    sun.intensity *= 1 - 0.9 * st.night;
    sun.color.lerp(MOON, st.night);
    hemi.intensity *= MathUtils.lerp(1, 0.62, st.night);
    hemi.color.copy(HEMI_SKY_DAY).lerp(HEMI_SKY_GOLD, st.warm * 0.7).lerp(HEMI_SKY_NIGHT, st.night * 0.85);
    hemi.groundColor.copy(HEMI_GROUND_DAY).lerp(HEMI_GROUND_GOLD, st.warm * 0.6).lerp(HEMI_GROUND_NIGHT, st.night * 0.85);
    // The dark beats (the low point, the faq night): a navy ambient floor plus a cool rim from the window.
    const dark = Math.max(st.night, 1 - MathUtils.smoothstep(st.clarity, 0, 0.1));
    ambient.color.copy(AMBIENT_DAY).lerp(AMBIENT_NIGHT, dark);
    ambient.intensity = MathUtils.lerp(0.3, 0.95, dark);
    // Dark theme: a standing moonlit rim (stronger than the story's own dark beats) keeps the characters readable.
    rimFill.intensity = 1.25 * Math.max(dark, pal.dark ? 0.8 : 0) * (pal.dark ? 1.4 : 1);
    rimFill.color.copy(RIM_FILL).lerp(RIM_NIGHT, st.night);
    rimFill.intensity *= MathUtils.lerp(1, 0.6, st.night);

    office.setClock(st.clock);

    // Alex
    const { a, b, t } = st.q > 0 ? epiPoseAt(st.q) : poseAt(st.p);
    alex.applyPose(POSES[a], POSES[b], t);
    if (st.chapter !== "low") {
      alex.joints.chest.rotation.x += Math.sin(time * 1.6) * 0.012; // breathing (stills at the low point)
      alex.blink(Math.max(0, Math.sin(time * 1.3) - 0.985) * 66);
    } else {
      alex.joints.chest.rotation.x += Math.sin(time * 0.9) * 0.006;
    }

    // Thoughts (ch2): seven big notes, one after another. Each rises out of Alex's head to
    // its own spot, holds long enough to read, wobbles, and tears into the fog. The rest
    // stay hidden until chapter 6, when every one comes back and settles on the board.
    const n = s.thoughts;
    const ph = st.thoughts;
    const head = [OFFICE.alex[0] + 0.05, 1.42, 0.02] as const;
    for (let i = 0; i < n; i++) {
      const lead = LEAD_SLOTS.findIndex((x) => x.cell === i);
      let x: number = head[0];
      let y: number = head[1];
      let z: number = head[2];
      let ry = 0;
      let rz = 0;
      let scale = 0.0001;
      let dissolve = 0;
      if (ph < 0.5) {
        if (lead >= 0) {
          const slot = LEAD_SLOTS[lead];
          const t0 = 0.02 + lead * 0.05;
          const rise = MathUtils.smoothstep(ph, t0, t0 + 0.035);
          const pop = MathUtils.smoothstep(ph, t0 + 0.1, t0 + 0.14);
          const wob = MathUtils.smoothstep(ph, t0 + 0.08, t0 + 0.1) * (1 - pop);
          x = MathUtils.lerp(head[0], slot.x, rise) + Math.sin(time * 0.7 + i) * 0.015;
          y = MathUtils.lerp(head[1], slot.y, rise) + Math.sin(time * 0.9 + i * 2) * 0.012 + pop * 0.12;
          z = MathUtils.lerp(head[2], slot.z, rise);
          ry = faceCamera(x, z);
          rz = slot.tilt + Math.sin(time * 14 + i) * 0.06 * wob;
          scale = rise < 0.01 || pop > 0.99 ? 0.0001 : (0.25 + 0.75 * rise) * 0.82;
          dissolve = pop;
        }
      } else {
        // Chapter 6: eleven thoughts fly back out of the fog and snap onto the board, right
        // of the clock (slot 0 is the real "call Sam" note, which flies up on its own).
        const slotIdx = BOARD_THOUGHTS.indexOf(i);
        if (slotIdx >= 0) {
          const q = slotIdx / BOARD_THOUGHTS.length;
          const back = MathUtils.smoothstep(ph, 0.52 + q * 0.14, 0.6 + q * 0.14);
          const board = MathUtils.smoothstep(ph, 0.74 + q * 0.1, 0.88 + q * 0.1);
          const [bx, by, bz] = BOARD_SLOTS[slotIdx + 1];
          const ang = q * Math.PI * 2 + time * 0.1;
          const cx = head[0] + Math.cos(ang) * 0.7;
          const cy = head[1] + 0.55 + (slotIdx % 3) * 0.16;
          const cz = head[2] + 0.3 + Math.sin(ang) * 0.35;
          // Snap: a small overshoot past the slot, then settle.
          const snap = board + Math.sin(board * Math.PI) * 0.06;
          x = MathUtils.lerp(cx, bx, snap);
          y = MathUtils.lerp(cy, by, snap);
          z = MathUtils.lerp(cz, bz, board);
          ry = MathUtils.lerp(faceCamera(x, z), 0, board);
          rz = MathUtils.lerp(Math.sin(i * 1.7) * 0.14, Math.sin(i * 2.3) * 0.025, board);
          scale = back < 0.01 ? 0.0001 : MathUtils.lerp(0.7, BOARD_CARD_SCALE, board);
          dissolve = 1 - back;
        }
      }
      thoughts.set(i, x, y, z, 0, ry, rz, scale, dissolve);
    }
    thoughts.commit();

    applyScrap(st);
    // Epilogue how-3: the monitor shows the Approve? card until the lime plane takes off (= approved).
    const ask = st.q > 0 && st.station === "how-3";
    const approved = ask ? st.plane2 > 0.02 : visitorApproved || st.p >= APPROVE_P;
    clutter.update(st.clutter, st.inbox, st.form, approved, st.tiers, ask);
    // Done ticks: the board fills with ticks, the call Sam card last (ch8.done).
    ticks.update(
      (i) => [BOARD_SLOTS[i][0] + 0.15, BOARD_SLOTS[i][1] + 0.065, BOARD_SLOTS[i][2] + 0.015],
      (i) => (i === 0 ? st.heroTick : MathUtils.clamp((st.ticks - ((i - 1) / 10) * 0.7) / 0.3, 0, 1)),
    );
    // The phone: the chat as the camera dives in (ch5), the nudge buzzing (ch7).
    // The epilogue's phone: how-1 shows the chat ("say it once"), how-2 the nudge.
    phoneScreen.setMode(
      st.q > 0
        ? st.station === "how-1"
          ? "say"
          : st.station === "how-2"
            ? "nudge"
            : "off"
        : st.p >= 0.4 && st.p < 0.5
          ? "say"
          : st.p >= 0.655 && st.p < 0.7
            ? "nudge"
            : "off",
    );
    const jitter = st.buzz > 0 ? Math.sin(time * 90) * 0.003 * st.buzz : 0;
    office.phone.position.x = OFFICE.phone[0] + jitter;
    phoneScreen.mesh.position.x = OFFICE.phone[0] + jitter;
    plane2.update(st.plane2);
    badge.visible = st.badge > 0.5;
    office.takeaway.visible = st.takeaway > 0.5;
    applyAway(st);
    plane.update(st.plane);
    dust.update(st.lamp * (1 - st.wipe), time);
    cast.meeting.visible = st.p < 0.31;
    // The manager steps in through the door, faces Alex, frowns; gone before the low point.
    cast.manager.visible = st.manager > 0.001;
    if (cast.manager.visible) {
      const m = st.manager;
      cast.manager.position.set(OFFICE.door[0] + 0.1, Math.abs(Math.sin(m * Math.PI * 3)) * 0.015 * (1 - m), MathUtils.lerp(-3.75, -2.7, m));
      cast.manager.rotation.y = MathUtils.lerp(0.2, 0.86, m);
      // Alex turns toward them, shoulders already down (slump).
      alex.joints.head.rotation.y += m * 0.85;
      alex.joints.chest.rotation.y += m * 0.25;
    }
  };

  // Chapter 7: Alex gets up, walks out of the door (the PC carries on without them), and
  // comes back in for the payoff. Path avoids the colleague's desk; hidden past the wall.
  const PATH: readonly (readonly [number, number])[] = [
    [OFFICE.alex[0] - 0.15, 0.25],
    [-1.4, 0.45],
    [-3.2, -0.25],
    [-3.6, -2.5],
    [-3.6, -3.7],
  ];
  const SEGS = PATH.slice(1).map((pt, i) => Math.hypot(pt[0] - PATH[i][0], pt[1] - PATH[i][1]));
  const PATH_LEN = SEGS.reduce((a, b) => a + b, 0);
  const along = (d: number) => {
    let rest = Math.max(0, Math.min(PATH_LEN, d));
    for (let i = 0; i < SEGS.length; i++) {
      if (rest <= SEGS[i] || i === SEGS.length - 1) {
        const t = Math.min(1, rest / SEGS[i]);
        const [ax, az] = PATH[i];
        const [bx, bz] = PATH[i + 1];
        return { x: ax + (bx - ax) * t, z: az + (bz - az) * t, heading: Math.atan2(bx - ax, bz - az) };
      }
      rest -= SEGS[i];
    }
    return { x: PATH[0][0], z: PATH[0][1], heading: 0 };
  };
  const applyAway = (st: StoryState) => {
    const a = st.away;
    alex.root.visible = true;
    if (a <= 0) {
      alex.root.position.set(...OFFICE.alex);
      alex.root.rotation.y = Math.PI / 2;
      return;
    }
    // Leaving for the night (epilogue, before the faq's middle) is the same walk, outward.
    const returning = st.p > 0.76 && !(st.q > 0 && st.q < EPI_RETURN_Q);
    const up = MathUtils.smoothstep(a, 0, 0.15);
    const walk = MathUtils.smoothstep(a, 0.15, 1);
    const d = walk * PATH_LEN;
    const pt = along(d);
    if (walk <= 0) {
      // Standing up out of the chair, still facing the desk.
      alex.applyPose(POSES[returning ? "idle-sit" : st.q > 0 ? epiPoseAt(st.q).a : poseAt(st.p).b], POSES.stand, up);
      alex.root.position.set(OFFICE.alex[0] - 0.15 * up, 0, 0.25 * up);
      alex.root.rotation.y = Math.PI / 2;
      return;
    }
    const pose = walkPose(d / 0.62 + (returning ? 0.5 : 0), { brow: 0.2, mouth: returning ? 0.9 : 0.4 });
    alex.applyPose(POSES.stand, pose, MathUtils.smoothstep(walk, 0, 0.05));
    alex.root.position.set(pt.x, 0, pt.z);
    alex.root.rotation.y = returning ? pt.heading + Math.PI : pt.heading;
    alex.root.visible = pt.z > -3.3;
  };

  // The "call Sam" note, phase by phase (sample-story.ts `scrap`).
  const BUBBLE = [-0.12, 1.66, 0.32] as const;
  const DESK_SPOT = [0.4, 0.769, 0.3] as const;
  // Where the crumpled ball ends up: in the lamp's pool, so the low point can show it.
  const BALL_SPOT = [0.47, 0.8, -0.36] as const;
  const faceCamera = (x: number, z: number) => Math.atan2(camera.position.x - x, camera.position.z - z);
  const applyScrap = (st: StoryState) => {
    const k = st.scrap;
    const u = scrap.uniforms;
    const m = scrap.mesh;
    m.visible = k > 0.001;
    if (!m.visible) return;
    u.uFold.value = 0;
    u.uCrumple.value = 0;
    m.rotation.set(0, 0, 0);
    if (k <= 1) {
      // The bubble pops (a little overshoot), facing the camera.
      const pop = k < 1 ? 1 - Math.pow(1 - k, 3) * Math.cos(k * 4.5) : 1;
      u.uCell.value = 0;
      m.position.set(...BUBBLE);
      m.rotation.y = faceCamera(BUBBLE[0], BUBBLE[2]);
      m.scale.setScalar(Math.max(0.0001, pop * 1.1));
    } else if (k <= 2) {
      const f = k - 1;
      if (f < 0.4) {
        // Folds shut...
        u.uCell.value = 0;
        u.uFold.value = f / 0.4;
        m.position.set(...BUBBLE);
        m.rotation.y = faceCamera(BUBBLE[0], BUBBLE[2]);
        m.scale.setScalar(1.1);
      } else {
        // ...and opens as a scrap, drifting down to settle by the monitor.
        const t = (f - 0.4) / 0.6;
        const e = t * t * (3 - 2 * t);
        u.uCell.value = 1;
        u.uFold.value = Math.max(0, 1 - t * 3);
        m.position.set(
          MathUtils.lerp(BUBBLE[0], DESK_SPOT[0], e),
          MathUtils.lerp(BUBBLE[1], DESK_SPOT[1], e) + Math.sin(e * Math.PI) * 0.08,
          MathUtils.lerp(BUBBLE[2], DESK_SPOT[2], e),
        );
        m.rotation.set(-Math.PI / 2 * e, faceCamera(m.position.x, m.position.z) * (1 - e), 0.35 * e, "YXZ");
        m.scale.setScalar(MathUtils.lerp(1.1, 0.62, e));
      }
    } else if (k <= 3) {
      // Crumpled in a fist and pushed aside: it rolls into the lamp's pool.
      const f = k - 2;
      u.uCell.value = 1;
      const ball = MathUtils.smoothstep(f, 0.1, 0.5);
      const roll = MathUtils.smoothstep(f, 0.45, 0.95);
      m.position.set(
        MathUtils.lerp(DESK_SPOT[0], BALL_SPOT[0], roll),
        MathUtils.lerp(DESK_SPOT[1], BALL_SPOT[1], ball),
        MathUtils.lerp(DESK_SPOT[2], BALL_SPOT[2], roll),
      );
      m.rotation.set(-Math.PI / 2 * (1 - ball), roll * 4.2, 0.35 + roll * 2.1, "YXZ");
      m.scale.setScalar(0.62);
      u.uCrumple.value = ball;
    } else if (k > 4) {
      // Lifted off the desk and onto the board: the first card of chapter 6.
      const t = k - 4;
      const e = t * t * (3 - 2 * t);
      const [bx, by, bz] = BOARD_SLOTS[0];
      u.uCell.value = 1;
      m.position.set(
        MathUtils.lerp(BALL_SPOT[0], bx, e),
        MathUtils.lerp(0.769, by, e) + Math.sin(e * Math.PI) * 0.35,
        MathUtils.lerp(BALL_SPOT[2], bz, e),
      );
      m.rotation.set(-Math.PI / 2 * (1 - e), 0, 0.35 * (1 - e) + 0.02 * e, "YXZ");
      m.scale.setScalar(MathUtils.lerp(0.62, BOARD_CARD_SCALE, e));
    } else {
      // Smoothed out again by the wipe.
      u.uCell.value = 1;
      const t = Math.min(1, k - 3);
      m.position.set(BALL_SPOT[0], MathUtils.lerp(BALL_SPOT[1], 0.769, t), BALL_SPOT[2]);
      m.rotation.set(-Math.PI / 2 * t, 0, 0.35, "YXZ");
      m.scale.setScalar(0.62);
      u.uCrumple.value = 1 - t;
    }
  };

  const canvasRect = () => {
    const r = renderer.domElement.getBoundingClientRect();
    const dpr = renderer.getPixelRatio();
    U.uCanvasRect.value.set(r.left * dpr, r.top * dpr, r.width * dpr, r.height * dpr);
    U.uViewport.value.set(window.innerWidth * dpr, window.innerHeight * dpr);
  };

  const frame = (now: number) => {
    raf = 0;
    if (!visible || document.hidden || !built) return;
    const raw = now - last;
    const dt = Math.min(100, raw);
    last = now;
    // Critically damped follow: wheel ticks never stutter, scrubbing feels weighted.
    const prevEased = eased;
    const prevQ = easedQ;
    eased += (target - eased) * (1 - Math.exp(-dt / 110));
    if (Math.abs(target - eased) < 1e-5) eased = target;
    easedQ += (targetQ - easedQ) * (1 - Math.exp(-dt / 110));
    // Jumped back into the story (rail, anchor): drop the epilogue now; p eases from its end.
    if (Math.abs(targetQ - easedQ) < 1e-5 || (targetQ === 0 && target < 1)) easedQ = targetQ;
    const moved = Math.abs(eased - prevEased) + Math.abs(easedQ - prevQ);
    if (!paused) worldTime += dt / 1000;
    canvasRect();
    const k = 1 - Math.exp((-dt / 1000) * PARALLAX.rate);
    nudge.x += (pointer.x - nudge.x) * k;
    nudge.y += (pointer.y - nudge.y) * k;
    applyState(samplePage(eased, easedQ), worldTime);
    updateShadows(eased + easedQ); // dp per frame, see shadow-schedule.ts
    renderer.render(scene, camera);

    frames++;
    if (now - fpsWindowStart > 500) {
      stats.fps = Math.round((frames * 1000) / (now - fpsWindowStart));
      frames = 0;
      fpsWindowStart = now;
    }
    // Long frames (rebuilds, tab switches) say nothing about the GPU: neither controller sees them.
    // Nor do frames during a big scroll jump (new textures, a long camera move): jumpGate.
    const jumping = jumpGate(moved, now);
    if (!jumping) {
      // The resolution controller sees the median of the last 30 frames, not each frame.
      // Spikes never reach it; the governor sees them (it drops them and the frames after).
      if (raw <= 100) {
        const ratio = resolution.frame(medianMs(raw), now);
        if (ratio !== null) {
          applyRatio();
          governor.skip(3);
        }
      }
      const change = governor.frame(raw, resolution);
      if (change) setLevel(change);
    }
    stats.level = level;
    stats.calls = renderer.info.render.calls;
    stats.triangles = renderer.info.render.triangles;
    stats.dpr = renderer.getPixelRatio();
    stats.width = size.x;
    stats.height = size.y;
    stats.shadows = sun.castShadow;
    stats.res = Math.round((resolution.ratio / ratioBounds().cap) * 100) / 100;
    raf = requestAnimationFrame(frame);
  };
  const start = () => {
    if (!disposed && warmed && !raf && visible && !document.hidden) {
      last = performance.now();
      raf = requestAnimationFrame(frame);
    }
  };

  const restyle = () => {
    stale = false;
    thoughts.redraw(THOUGHTS, pal, new Set([HERO_CELL]));
    scrap.redraw(pal);
    clutter.setPalette(pal);
    ticks.redraw(pal);
    phoneScreen.setPalette(pal);
    start();
  };

  // ---- warm-up: one material per task, camera at its first shot, loop gated until done
  const initTextures = () => {
    for (const t of textures()) renderer.initTexture(t);
  };
  (async () => {
    if (!(await build(++epoch))) return;
    built = true;
    eased = target;
    easedQ = targetQ;
    const st0 = samplePage(target, targetQ);
    canvasRect();
    applyState(st0, 0);
    await renderer.compileAsync(scene, camera);
    if (disposed) return;
    await slice();
    for (const t of textures()) {
      renderer.initTexture(t); // one upload per task
      await slice();
      if (disposed) return;
    }
    const meshes: Mesh[] = [];
    scene.traverse((o) => {
      if ((o as Mesh).isMesh || (o as LineSegments).isLineSegments) meshes.push(o as Mesh);
    });
    const byMat = new Map<Material, Mesh[]>();
    for (const msh of meshes) {
      const mat = msh.material as Material;
      byMat.set(mat, [...(byMat.get(mat) ?? []), msh]);
    }
    const saved = meshes.map((msh) => msh.visible);
    for (const users of byMat.values()) {
      await slice();
      if (disposed) return;
      meshes.forEach((msh) => (msh.visible = false));
      users.forEach((msh) => {
        msh.visible = true;
        for (let p = msh.parent; p; p = p.parent) p.visible = true;
      });
      renderer.shadowMap.needsUpdate = true; // compiles this mesh's depth program too
      renderer.render(scene, camera);
    }
    meshes.forEach((msh, k) => (msh.visible = saved[k]));
    await slice();
    if (disposed) return;
    shadowSchedule.reset();
    renderer.render(scene, camera);
    warmed = true;
    if (stale) restyle();
    opts.onReady();
    start();
  })();

  const ro = new ResizeObserver(resize);
  ro.observe(host);
  const io = new IntersectionObserver(([e]) => {
    visible = e.isIntersecting;
    start();
  });
  io.observe(host);
  document.addEventListener("visibilitychange", start);

  return {
    setProgress(p: number) {
      target = p;
      start();
    },
    /** Page progress q over the stations after the story (0 while the story plays). */
    setPage(q: number) {
      targetQ = q;
      start();
    },
    setTheme() {
      if (disposed) return; // fonts.ready can resolve after the page is left
      pal = readPalette();
      U.uDark.value = pal.dark ? 1 : 0;
      if (built) restyle();
      else stale = true; // the build in flight redraws everything when it lands
    },
    /** The visitor approved in the chat card: the PC sends the form now. */
    setApproved(v: boolean) {
      visitorApproved = v;
      start();
    },
    /** Freeze idle motion (breathing, blinks, drift); scroll still drives the story. */
    setPaused(p: boolean) {
      paused = p;
      start();
    },
    setLevel,
    stats: () => ({ ...stats }),
    dispose() {
      disposed = true;
      epoch++;
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      window.removeEventListener("pointermove", onPointer);
      document.removeEventListener("visibilitychange", start);
      renderer.domElement.removeEventListener("webglcontextlost", onLost);
      teardown();
      depthMat.dispose();
      sun.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    },
  };
}
