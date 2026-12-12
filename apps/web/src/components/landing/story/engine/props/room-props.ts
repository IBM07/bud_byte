import {
  BoxGeometry,
  BufferGeometry,
  CatmullRomCurve3,
  CylinderGeometry,
  IcosahedronGeometry,
  LatheGeometry,
  OctahedronGeometry,
  TorusGeometry,
  TubeGeometry,
  Vector2,
  Vector3,
  type ColorRepresentation,
} from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

import { colored } from "./colored.ts";

/*
 * Room and clutter props (batch 2), rebuilt in code from the Blender reference models.
 * Same rules as desk-props.ts: vertex-coloured, non-indexed geometry in world space, merged
 * into the office mesh by the caller. Wall pieces are built facing +z (the back wall's room
 * side) and turned with `ry` (pi/2 faces the side wall's room side, +x). `y` is the bottom.
 * Never lime: that is BudByte's.
 */

const K = {
  paper: "#F3F1E8",
  pine: "#1D5E52",
  sky: "#8A9BB0",
  hill: "#4F8063",
  cell: "#D8CAB6",
  ink: "#26322C",
  circle: "#C06A55",
  brass: "#9C8A6A",
  bin: "#4E5A54",
  binRim: "#3E4A45",
  noteA: "#E9D79A",
  noteB: "#E7B9A3",
  noteC: "#CFE0B8",
  noteD: "#F4D97A",
  board: "#D9C8AE",
  boardFrame: "#A68E6E",
  pin: "#C06A55",
  slat: "#F0F1EA",
  rail: "#D9DDD5",
  env1: "#F3F1E8",
  env2: "#EDE3CF",
  env3: "#D9E2EA",
  band: "#B9826A",
  strip: "#F6F3EC",
  socket: "#3E4A45",
  cable: "#26322C",
  jacket: "#6F7F94",
  jacketDark: "#5E6D80",
  frame: "#A68E6E",
  photo: "#C99A7E",
  bookend: "#2F3A35",
};

type Part = readonly [BufferGeometry, ColorRepresentation];
const place = (ps: readonly Part[], x: number, y: number, z: number, ry = 0) => ps.map(([g, c]) => colored(g, c, x, y, z, ry));
/** A box by its bottom-centre (local frame). */
const b = (w: number, h: number, d: number, x: number, y: number, z: number) => new BoxGeometry(w, h, d).translate(x, y + h / 2, z);

/** A month wall calendar (0.34 x 0.47 m): spiral binding, a picture, a day grid with the first days crossed off and one day circled. */
export function calendarGeometry(x: number, y: number, z: number) {
  const ps: Part[] = [
    [b(0.34, 0.44, 0.006, 0, 0, 0.003), K.paper],
    [b(0.34, 0.07, 0.008, 0, 0.37, 0.004), K.pine],
    [b(0.3, 0.15, 0.008, 0, 0.2, 0.004), K.sky],
    [b(0.3, 0.05, 0.01, 0, 0.2, 0.005), K.hill],
    [new IcosahedronGeometry(0.007, 0).translate(0, 0.475, 0.006), K.brass],
  ];
  for (let i = 0; i < 7; i++) ps.push([new CylinderGeometry(0.005, 0.005, 0.022, 6).translate(-0.135 + i * 0.045, 0.44, 0.008), K.ink]);
  for (let r = 0; r < 4; r++) {
    for (let c = 0; c < 7; c++) {
      const cx = -0.135 + c * 0.045;
      const cy = 0.145 - r * 0.036;
      ps.push([b(0.032, 0.022, 0.008, cx, cy, 0.004), K.cell]);
      // Crossed-off days: the first nine (it's late in the month and Alex has lost track).
      if (r * 7 + c < 9) ps.push([new BoxGeometry(0.036, 0.003, 0.002).rotateZ(0.6).translate(cx, cy + 0.011, 0.0095), K.ink]);
    }
  }
  ps.push([new TorusGeometry(0.021, 0.0025, 3, 12).translate(-0.135 + 3 * 0.045, 0.145 - 2 * 0.036 + 0.011, 0.01), K.circle]);
  return place(ps, x, y, z);
}

/** An overflowing office bin: a tapered, open bin with crumpled paper piled out of it and two balls on the floor. */
export function binGeometry(x: number, z: number, detail: number) {
  const seg = detail >= 2 ? 14 : 10;
  const profile = [
    [0, 0],
    [0.1, 0],
    [0.106, 0.12], // a vertex ring at the floor-contact height (office.ts bakeAO)
    [0.125, 0.3],
    [0.118, 0.3],
    [0.1, 0.12],
    [0.094, 0.015],
    [0, 0.015],
  ].map(([r, h]) => new Vector2(r, h));
  const ps: Part[] = [
    [new LatheGeometry(profile, seg), K.bin],
    [new TorusGeometry(0.122, 0.006, 3, seg).rotateX(Math.PI / 2).translate(0, 0.3, 0), K.binRim],
  ];
  const balls: [number, number, number, number, ColorRepresentation][] = [
    [0, 0.28, 0, 0.06, K.paper],
    [0.05, 0.31, 0.04, 0.05, K.env2],
    [-0.05, 0.31, -0.03, 0.052, K.paper],
    [0.01, 0.36, -0.01, 0.048, K.noteA],
    [-0.02, 0.33, 0.06, 0.045, K.paper],
    [0.2, 0.045, 0.1, 0.045, K.paper], // missed shots, on the floor
    [0.13, 0.04, -0.2, 0.04, K.env2],
  ];
  balls.forEach(([bx, by, bz, r, c], i) => ps.push([new IcosahedronGeometry(r, 0).rotateY(i).rotateX(i * 0.7).translate(bx, by, bz), c]));
  return place(ps, x, 0, z);
}

/** A loose pile of post (envelopes, a postcard) held by a rubber band, for a shelf or desk. */
export function mailPileGeometry(x: number, y: number, z: number, ry: number) {
  const env = [K.env1, K.env2, K.env3, K.env1, K.env2];
  const ps: Part[] = env.map((c, i) => [new BoxGeometry(0.22, 0.006, 0.11).rotateY((i % 2 ? 1 : -1) * 0.06 * i).translate(0.004 * i, 0.003 + i * 0.0065, 0.003 * (i % 3)), c] as const);
  ps.push([new BoxGeometry(0.15, 0.003, 0.1).rotateY(-0.35).translate(0.05, 0.035, 0.02), K.noteC]);
  ps.push([new BoxGeometry(0.012, 0.036, 0.116).translate(-0.06, 0.018, 0.002), K.band]);
  return place(ps, x, y, z, ry);
}

/**
 * A cork board crowded with sticky notes and pins (w x h m), built facing +z; pass ry = pi/2 for
 * the side wall. The lite tier drops the pins and a few notes.
 */
export function stickyWallGeometry(x: number, y: number, z: number, ry: number, w: number, h: number, detail: number) {
  const full = detail >= 2;
  const ps: Part[] = [[b(w, h, 0.02, 0, 0, 0.01), K.board]];
  for (const sy of [0, h - 0.03]) ps.push([b(w + 0.06, 0.03, 0.03, 0, sy, 0.015), K.boardFrame]);
  for (const sx of [-1, 1]) ps.push([b(0.03, h, 0.03, sx * (w / 2 + 0.015), 0, 0.015), K.boardFrame]);
  const cols = Math.floor(w / 0.14);
  const rows = Math.floor(h / 0.14);
  const notes = [K.noteA, K.noteB, K.noteC, K.noteD];
  let s = 11;
  const rnd = () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      if (rnd() < (full ? 0.15 : 0.35)) continue;
      const nx = -w / 2 + 0.07 + c * ((w - 0.14) / Math.max(1, cols - 1)) + (rnd() - 0.5) * 0.03;
      const ny = 0.06 + r * ((h - 0.16) / Math.max(1, rows - 1)) + (rnd() - 0.5) * 0.02;
      const curl = rnd() < 0.2 ? -0.3 : 0; // a few lift off at the bottom
      const note = new BoxGeometry(0.076, 0.076, 0.002).translate(0, -0.038, 0).rotateX(curl).rotateZ((rnd() - 0.5) * 0.25);
      ps.push([note.translate(nx, ny + 0.076, 0.022), notes[Math.floor(rnd() * notes.length)]]);
      if (full) ps.push([new OctahedronGeometry(0.007).translate(nx, ny + 0.066, 0.026), rnd() < 0.5 ? K.pin : K.brass]);
    }
  }
  return place(ps, x, y, z, ry);
}

/**
 * Venetian blinds pulled half-way down inside a window opening, built facing +z. `top` is the
 * head rail's top, `drop` how far the slats come down; slats tilt so the city still shows.
 */
export function blindsGeometry(x: number, top: number, z: number, width: number, drop: number, detail: number) {
  const n = detail >= 2 ? 9 : 6;
  const ps: Part[] = [[b(width + 0.04, 0.05, 0.05, 0, -0.05, 0), K.rail]];
  for (let i = 0; i < n; i++) {
    const sy = -0.07 - (i * (drop - 0.09)) / (n - 1);
    ps.push([new BoxGeometry(width, 0.005, 0.05).rotateX(0.45).translate(0, sy, 0), K.slat]);
  }
  ps.push([b(width + 0.01, 0.02, 0.05, 0, -drop - 0.02, 0), K.rail]);
  for (const sx of [-width * 0.3, width * 0.3]) ps.push([b(0.004, drop - 0.03, 0.004, sx, -drop, 0.026), K.rail]);
  // Pull cord and its tassel on the right.
  ps.push([b(0.004, drop + 0.5, 0.004, width / 2 - 0.04, -drop - 0.5, 0.03), K.rail]);
  ps.push([new CylinderGeometry(0.006, 0.012, 0.04, 6).translate(width / 2 - 0.04, -drop - 0.52, 0.03), K.rail]);
  return place(ps, x, top, z);
}

/**
 * Dressing for a low shelf top, laid out along +x from `x`: a bookend for the existing row of
 * books, a framed photo leaning back, and the mail pile. `y` is the shelf top.
 */
export function shelfSetGeometry(x: number, y: number, z: number) {
  const photo = (g: BufferGeometry) => g.rotateX(-0.22).translate(0.25, 0, -0.02);
  const ps: Part[] = [
    [b(0.1, 0.006, 0.12, 0.04, 0, 0), K.bookend],
    [b(0.01, 0.17, 0.12, 0, 0, 0), K.bookend],
    [photo(b(0.17, 0.13, 0.015, 0, 0, 0)), K.frame],
    [photo(b(0.13, 0.09, 0.017, 0, 0.02, 0)), K.photo],
    [photo(b(0.13, 0.035, 0.018, 0, 0.02, 0)), K.hill],
  ];
  return [...place(ps, x, y, z), ...mailPileGeometry(x + 0.55, y, z + 0.02, 0.2)];
}

/** A jacket hanging by its loop from a hook at (x, y, z), its front facing +z. */
export function jacketGeometry(x: number, y: number, z: number) {
  // A background piece by the door: single-step rounding on both tiers keeps it cheap.
  const r = 1;
  const ps: Part[] = [
    [new BoxGeometry(0.012, 0.05, 0.012).translate(0, -0.025, 0), K.jacketDark], // hanging loop
    [new RoundedBoxGeometry(0.4, 0.62, 0.12, r, 0.05).translate(0, -0.42, 0), K.jacket],
    [new RoundedBoxGeometry(0.44, 0.1, 0.13, r, 0.045).translate(0, -0.12, 0), K.jacket], // shoulders
    [new RoundedBoxGeometry(0.2, 0.07, 0.14, r, 0.03).translate(0, -0.075, 0.005), K.jacketDark], // collar
    [new BoxGeometry(0.012, 0.56, 0.004).translate(0, -0.42, 0.061), K.jacketDark], // zip
  ];
  for (const sx of [-1, 1]) {
    // Sleeves hang a little forward of the body, cuffs darker.
    ps.push([new RoundedBoxGeometry(0.09, 0.5, 0.09, r, 0.04).rotateZ(sx * 0.06).translate(sx * 0.2, -0.4, 0.035), K.jacket]);
    ps.push([new BoxGeometry(0.08, 0.04, 0.085).translate(sx * 0.215, -0.66, 0.035), K.jacketDark]);
    ps.push([new BoxGeometry(0.1, 0.012, 0.01).translate(sx * 0.1, -0.5, 0.062), K.jacketDark]); // pocket flaps
  }
  return place(ps, x, y, z);
}

/** A floor power strip (along x, centred at x, z) with two plugs in it. */
export function powerStripGeometry(x: number, z: number, ry: number) {
  const ps: Part[] = [
    [new RoundedBoxGeometry(0.3, 0.035, 0.06, 1, 0.008).translate(0, 0.0175, 0), K.strip],
    [b(0.025, 0.006, 0.02, 0.12, 0.035, 0), K.circle],
  ];
  for (let i = 0; i < 4; i++) ps.push([b(0.032, 0.002, 0.032, -0.1 + i * 0.055, 0.035, 0), K.socket]);
  for (const px of [-0.1, -0.045]) ps.push([b(0.036, 0.03, 0.036, px, 0.035, 0), K.socket]);
  return place(ps, x, 0, z, ry);
}

/** A cable as a soft tube through world-space points (from a plug, down to the floor, along it). */
export function cableGeometry(points: readonly (readonly [number, number, number])[], radius: number, detail: number) {
  const curve = new CatmullRomCurve3(points.map((p) => new Vector3(...p)));
  const seg = Math.round(curve.getLength() * (detail >= 2 ? 14 : 7)) + 4;
  return colored(new TubeGeometry(curve, seg, radius, 4), K.cable, 0, 0, 0);
}

/** A wall socket plate with a plug in it, built facing +z. */
export function wallSocketGeometry(x: number, y: number, z: number) {
  return place(
    [
      [b(0.08, 0.08, 0.01, 0, 0, 0.005), K.strip],
      [b(0.03, 0.03, 0.03, 0, 0.025, 0.02), K.socket],
    ],
    x,
    y,
    z,
  );
}
