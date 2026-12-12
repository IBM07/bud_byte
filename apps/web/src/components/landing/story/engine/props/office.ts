import {
  BoxGeometry,
  BufferGeometry,
  Color,
  CylinderGeometry,
  EdgesGeometry,
  Group,
  IcosahedronGeometry,
  LineBasicMaterial,
  LineSegments,
  Mesh,
  MeshBasicMaterial,
  PlaneGeometry,
  type ColorRepresentation,
} from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import { patchWorld, toon } from "../materials/world-material";
import { colored } from "./colored";
import { toteGeometry } from "./alex-accessories";
import { lampGeometry, mugGeometry, notebookGeometry, phoneGeometry, plantGeometry, postitGeometry, takeawayGeometry } from "./desk-props";
import { BOARD_CARD_SCALE, BOARD_SLOTS, OFFICE } from "./layout";
import { laptopGeometry, taskChairGeometry } from "./furniture";
import {
  binGeometry,
  blindsGeometry,
  cableGeometry,
  calendarGeometry,
  jacketGeometry,
  powerStripGeometry,
  shelfSetGeometry,
  stickyWallGeometry,
  wallSocketGeometry,
} from "./room-props";
import { createSkyline } from "./skyline";

export { colored };

/*
 * The office, laid out for the camera (shots.ts): Alex sits at the origin facing +x, the
 * monitor in front, the lamp at the far corner of the desk, the phone by their right hand.
 * The camera looks from the front-right, so Alex's face reads three-quarter and the back
 * wall (clock, memory board, window, door) sits behind them. Every static piece is baked
 * into ONE merged geometry with vertex colours (one draw call); moving parts (clock hands,
 * the phone, chairs) are separate meshes. Units: metres.
 */

export { BOARD_CARD_SCALE, BOARD_SLOTS, OFFICE };

/** Palette (light theme). Derived from the tokens: sage paper, pine, warm desk. */
const C = {
  // Value ladder (all sage family): back wall lightest, side wall a step darker, floor darkest
  // and a touch warmer, so the three planes separate even in flat light.
  floor: "#B2B9A7",
  rug: "#A3B2A7",
  rugEdge: "#8FA396",
  wall: "#E6EAE3",
  wallSide: "#CBD3CA",
  skirting: "#B9C4BC",
  base: "#93A398", // skirting boards: darker sage
  casing: "#F0F1EA", // door architrave, window casing
  brass: "#9C8A6A",
  cable: "#26322C",
  coat: "#8A6F5A",
  paper: "#F3F1E8",
  noteA: "#E9D79A",
  noteB: "#E7B9A3",
  noteC: "#CFE0B8",
  desk: "#EADFCF",
  deskEdge: "#D8CAB6",
  deskLeg: "#4E5A54",
  monitor: "#26322C",
  screen: "#DCEAE5",
  window: "#F7F8F3",
  frame: "#8F9C95",
  board: "#D9C8AE",
  boardFrame: "#A68E6E",
  plant: "#4F8063",
  pot: "#B9826A",
  lamp: "#2F3A35",
  pod: "#CDD6CF",
  door: "#A9B6AE",
  shelf: "#D8CAB6",
  book1: "#1D5E52",
  book2: "#C99A7E",
  book3: "#8A9BB0",
  cup: "#F6F3EC",
  colleague: "#E0D6C6",
};

/** Height of the baked floor-contact gradient (see bakeAO). */
const CONTACT = 0.12;

/**
 * For solids standing on the floor: seat the middle vertex ring at CONTACT. The contact
 * darkening is per vertex, so without a ring at 12 cm it would smear up the whole side.
 */
function lowRing(g: BufferGeometry, h: number) {
  const p = g.getAttribute("position");
  for (let i = 0; i < p.count; i++) if (Math.abs(p.getY(i)) < 1e-6) p.setY(i, CONTACT - h / 2);
  return g;
}

/** A box resting on y (its bottom at y). */
const box = (w: number, h: number, d: number, color: ColorRepresentation, x: number, y: number, z: number, ry = 0) =>
  colored(y < 0.001 && h > 0.14 ? lowRing(new BoxGeometry(w, h, d, 1, 2, 1), h) : new BoxGeometry(w, h, d), color, x, y + h / 2, z, ry);
/** A softly rounded box resting on y: reads as made, not modelled. Never use it on the floor (no contact ring). */
const soft = (w: number, h: number, d: number, r: number, color: ColorRepresentation, x: number, y: number, z: number, ry = 0) =>
  colored(new RoundedBoxGeometry(w, h, d, 2, r), color, x, y + h / 2, z, ry);const cyl = (rt: number, rb: number, h: number, color: ColorRepresentation, x: number, y: number, z: number, seg = 16) =>
  colored(
    y < 0.001 && h > 0.14 ? lowRing(new CylinderGeometry(rt, rb, h, seg, 2), h) : new CylinderGeometry(rt, rb, h, seg),
    color,
    x,
    y + h / 2,
    z,
  );
/** A low-poly bush: two overlapping icospheres. */
const bush = (color: ColorRepresentation, x: number, y: number, z: number, r: number, detail: number) => [
  colored(new IcosahedronGeometry(r, detail >= 3 ? 2 : 1), color, x, y, z),
  colored(new IcosahedronGeometry(r * 0.72, 1), color, x + r * 0.5, y - r * 0.25, z + r * 0.2),
];

const smooth = (a: number, b: number, v: number) => {
  const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

/**
 * Cheap baked ambient occlusion: vertex colours are darkened once, after merging. Needs
 * normals and the vertex rows that box()/cyl() seat at CONTACT. Every rule is subtle (<= 18%)
 * and keeps factor 1 at the next vertex row, so nothing smears up a wall or leg.
 */
function bakeAO(geo: BufferGeometry) {
  const pos = geo.getAttribute("position");
  const nor = geo.getAttribute("normal");
  const col = geo.getAttribute("color");
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const nx = nor.getX(i);
    const ny = nor.getY(i);
    let k = 1;
    if (ny > 0.5 && y < 0.02) {
      // Floor (and rug): darker toward the back wall and the side wall, where light is blocked.
      k *= 1 - 0.16 * (1 - smooth(-3.25, 0.8, z));
      k *= 1 - 0.1 * (1 - smooth(-5.5, -3.8, x));
    } else if (Math.abs(ny) < 0.5 && y < CONTACT) {
      // Feet of anything standing on the floor: up to 18% darker at the floor line.
      k *= 1 - 0.18 * (1 - y / CONTACT);
    }
    // Undersides of desks, shelves and the pod sit in their own shadow.
    if (ny < -0.5 && y > 0.3 && y < 1.0) k *= 0.7;
    // Side wall face: soft darkening toward the back corner (same value on every row: no smear).
    if (nx > 0.5 && Math.abs(x + 5.45) < 0.02) k *= 1 - 0.09 * (1 - smooth(-3.25, -1.5, z));
    col.setXYZ(i, col.getX(i) * k, col.getY(i) * k, col.getZ(i) * k);
  }
}

/**
 * A desk whose user sits on the -x side facing +x (ry rotates the whole desk).
 * Local frame: dx along the desk's depth (toward the monitor), dz along its width.
 */
function desk(parts: BufferGeometry[], x: number, z: number, ry: number, opts: { monitor?: boolean; color?: string; cheap?: boolean } = {}) {
  const put = (g: (px: number, pz: number) => BufferGeometry, dx: number, dz: number) => {
    const px = x + dx * Math.cos(ry) + dz * Math.sin(ry);
    const pz = z - dx * Math.sin(ry) + dz * Math.cos(ry);
    parts.push(g(px, pz));
  };
  const top = opts.color ?? C.desk;
  // Background desks use plain boxes: a rounded box is ~300 triangles, a box 12.
  const sb: typeof soft = opts.cheap ? (w, h, d, _r, c, px, y, pz, r) => box(w, h, d, c, px, y, pz, r) : soft;
  put((px, pz) => sb(0.78, 0.045, 1.5, 0.018, top, px, 0.72, pz, ry), 0, 0);
  put((px, pz) => box(0.74, 0.08, 0.02, C.deskEdge, px, 0.64, pz, ry), 0, -0.7);
  for (const [dx, dz] of [
    [-0.34, -0.7],
    [0.34, -0.7],
    [-0.34, 0.7],
    [0.34, 0.7],
  ])
    put((px, pz) => box(0.04, 0.72, 0.04, C.deskLeg, px, 0, pz, ry), dx, dz);
  if (opts.monitor !== false) {
    put((px, pz) => sb(0.035, 0.37, 0.6, 0.012, C.monitor, px, 0.93, pz, ry), 0.27, 0);
    put((px, pz) => box(0.008, 0.31, 0.54, C.screen, px, 0.96, pz, ry), 0.25, 0);
    put((px, pz) => box(0.05, 0.17, 0.05, C.monitor, px, 0.765, pz, ry), 0.29, 0);
    put((px, pz) => sb(0.16, 0.012, 0.22, 0.004, C.monitor, px, 0.765, pz, ry), 0.29, 0);
    // keyboard
    put((px, pz) => sb(0.14, 0.014, 0.42, 0.005, C.monitor, px, 0.765, pz, ry), -0.1, 0.02);
  }
}

/** Every chair in the office (and the cast's): the task chair from furniture.ts. */
export function chairGeometry(color: ColorRepresentation = "#3E4A45") {
  return taskChairGeometry(color);
}

export type Office = ReturnType<typeof createOffice>;

export function createOffice(opts: { edges: boolean; detail: number }) {
  const parts: BufferGeometry[] = [];
  // Room shell: an open-front diorama (floor runs forward so wide shots stay grounded).
  // The floor is a subdivided plane so the AO pass can grade it toward the walls.
  const fd = opts.detail >= 2;
  // Floor: 1.0 x 1.2 m tiles, each a loose quad with its own slight tint (warm/cool, +-3%) so the
  // floor reads as large tiles instead of one flat sheet. Vertices sit on a 0.6 m grid so the AO
  // pass can still grade the floor toward the walls (lite tier: 1.2 m rows).
  {
    const rowH = fd ? 0.6 : 1.2;
    const rows = Math.round(14.4 / rowH);
    const base = new Color(C.floor);
    const hsl = { h: 0, s: 0, l: 0 };
    base.getHSL(hsl);
    for (let ci = 0; ci < 14; ci++) {
      for (let ri = 0; ri < rows; ri++) {
        const tr = Math.floor((ri * rowH) / 1.2); // tint per 1.2 m tile row
        const n = Math.sin(ci * 12.9898 + tr * 78.233) * 43758.5453;
        const f = n - Math.floor(n); // 0..1 hash
        const tint = new Color().setHSL(hsl.h + (f - 0.5) * 0.012, hsl.s, hsl.l + (f - 0.5) * 0.06);
        parts.push(colored(new PlaneGeometry(1, rowH).rotateX(-Math.PI / 2), tint, -6.5 + ci, 0, -3.25 + (ri + 0.5) * rowH));
      }
    }
  }
  parts.push(box(3.2, 0.012, 2.4, C.rug, 0.1, 0, 0.05));
  // Rug edge band (a darker border just inside the rim) gives the rug a made, hemmed look.
  parts.push(box(3.2, 0.014, 0.1, C.rugEdge, 0.1, 0, -1.1));
  parts.push(box(3.2, 0.014, 0.1, C.rugEdge, 0.1, 0, 1.2));
  parts.push(box(0.1, 0.014, 2.2, C.rugEdge, -1.45, 0, 0.05));
  parts.push(box(0.1, 0.014, 2.2, C.rugEdge, 1.65, 0, 0.05));
  // Skirting boards (9 cm) along the back wall (broken at the door) and the side wall.
  parts.push(box(2.75, 0.09, 0.04, C.base, -5.625, 0, -3.18));
  parts.push(box(10.15, 0.09, 0.04, C.base, 1.925, 0, -3.18));
  parts.push(box(0.04, 0.09, 6.1, C.base, -5.43, 0, -0.15));
  parts.push(box(0.1, 4, 6.2, C.wallSide, -5.5, 0, -0.15));
  // Back wall in four pieces around a real opening (the board's frame ends at x = 0.9). The
  // skyline sits behind it; the frame is bars only, no pane.
  const wl = 1.02;
  const wr = 2.9;
  const wb = 1.0;
  const wt = 2.8;
  const wx = (wl + wr) / 2;
  parts.push(box(wl + 7, 4, 0.1, C.wall, (wl - 7) / 2, 0, -3.25));
  parts.push(box(7 - wr, 4, 0.1, C.wall, (wr + 7) / 2, 0, -3.25));
  parts.push(box(wr - wl, wb, 0.1, C.wall, wx, 0, -3.25));
  parts.push(box(wr - wl, 4 - wt, 0.1, C.wall, wx, wt, -3.25));
  for (const x of [wl + 0.03, wr - 0.03]) parts.push(box(0.06, wt - wb, 0.12, C.frame, x, wb, -3.25));
  parts.push(box(wr - wl, 0.06, 0.12, C.frame, wx, wt - 0.06, -3.25));
  parts.push(box(wr - wl + 0.12, 0.05, 0.2, C.window, wx, wb - 0.02, -3.2)); // sill
  // Window reveal: a casing around the opening (projects 4 cm into the room), a deeper sill with an apron.
  for (const x of [wl - 0.04, wr + 0.04]) parts.push(box(0.08, wt - wb + 0.1, 0.05, C.casing, x, wb, -3.205));
  parts.push(box(wr - wl + 0.16, 0.08, 0.05, C.casing, wx, wt, -3.205));
  parts.push(box(wr - wl + 0.22, 0.04, 0.24, C.casing, wx, wb - 0.045, -3.12));
  parts.push(box(wr - wl + 0.1, 0.05, 0.04, C.casing, wx, wb - 0.095, -3.2));
  parts.push(box(0.04, wt - wb - 0.1, 0.08, C.frame, wx, wb + 0.03, -3.25)); // mullions
  parts.push(box(wr - wl - 0.1, 0.04, 0.08, C.frame, wx, 1.95, -3.25));
  // Venetian blinds, a quarter of the way down, slats tilted open so the skyline still reads.
  parts.push(...blindsGeometry(wx, wt, -3.15, wr - wl - 0.02, 0.45, opts.detail));
  // Memory board (empty until chapter 6) and the door
  parts.push(box(2.5, 1.05, 0.03, C.board, OFFICE.board[0], 1.45, -3.18));
  parts.push(box(2.6, 0.05, 0.06, C.boardFrame, OFFICE.board[0], 1.42, -3.16));
  parts.push(box(2.6, 0.05, 0.06, C.boardFrame, OFFICE.board[0], 2.5, -3.16));
  parts.push(box(1.0, 2.15, 0.06, C.door, OFFICE.door[0], 0, -3.17));
  // Door architrave (frame), backplate and lever handle.
  const dx0 = OFFICE.door[0];
  for (const sx of [-1, 1]) parts.push(box(0.08, 2.23, 0.07, C.casing, dx0 + sx * 0.54, 0, -3.15));
  parts.push(box(1.16, 0.08, 0.07, C.casing, dx0, 2.15, -3.15));
  parts.push(box(0.05, 0.16, 0.02, C.brass, dx0 + 0.38, 0.97, -3.135));
  parts.push(box(0.12, 0.025, 0.04, C.brass, dx0 + 0.34, 1.02, -3.115));
  // Clock face (hands move)
  parts.push(colored(new CylinderGeometry(0.24, 0.24, 0.035, 32).rotateX(Math.PI / 2), C.cup, ...OFFICE.clock));
  parts.push(colored(new CylinderGeometry(0.26, 0.26, 0.03, 32).rotateX(Math.PI / 2), C.lamp, OFFICE.clock[0], OFFICE.clock[1], OFFICE.clock[2] - 0.006));

  // Alex's desk: depth along x, the monitor toward +x.
  desk(parts, 0.42, 0, 0);
  // Things on it (desk-props.ts): the articulated lamp in the far corner, its shade's mouth on
  // OFFICE.lamp (the light pool and dust follow that point), a mug, a plant, a notebook and pen,
  // a sticky pad, and a small stack of books. All clear of clutter.ts's sticky-note piles.
  const DESK = 0.765;
  parts.push(...lampGeometry([0.72, DESK, -0.6], OFFICE.lamp, opts.detail, OFFICE.lampAim));
  parts.push(...mugGeometry(0.33, DESK, -0.32, Math.PI * 0.8, opts.detail));
  parts.push(...plantGeometry(0.62, DESK, 0.58, opts.detail, 1.15));
  parts.push(...notebookGeometry(0.15, DESK, 0.55, 0.12));
  parts.push(...postitGeometry(0.36, DESK, 0.3, -0.2));
  parts.push(soft(0.2, 0.035, 0.15, 0.006, C.book1, 0.18, 0.765, -0.6));
  parts.push(soft(0.18, 0.03, 0.14, 0.006, C.book2, 0.19, 0.8, -0.6));

  // A colleague's desk behind-left, and the meeting pod behind-right.
  desk(parts, -2.5, -1.4, 0, { color: C.colleague });
  parts.push(cyl(0.6, 0.6, 0.04, C.pod, 2.85, 0.72, -2.15, 28));
  parts.push(cyl(0.06, 0.06, 0.72, C.deskLeg, 2.85, 0, -2.15, 10));
  // Priya's open laptop on the pod (its keyboard toward her seat at 3.45, -2.4).
  parts.push(...laptopGeometry(3.11, 0.76, -2.26, Math.atan2(0.6, -0.25)));
  // Alex's tote on the floor, leaning on the desk's near end, the print toward the camera.
  parts.push(...toteGeometry(0.15, 0, 0.84, 0.2));
  // A low shelf with books under the window, and a tall plant by it
  parts.push(box(1.8, 0.7, 0.36, C.shelf, 1.9, 0, -2.98));
  for (let i = 0; i < 7; i++) {
    const c = [C.book1, C.book2, C.book3][i % 3];
    parts.push(box(0.07, 0.26 + (i % 3) * 0.03, 0.22, c, 1.22 + i * 0.09, 0.7, -2.98));
  }
  // The rest of the shelf top: a bookend, a framed photo, the post nobody has opened, a small plant.
  parts.push(...shelfSetGeometry(1.81, 0.7, -2.94));
  parts.push(...plantGeometry(2.62, 0.7, -2.93, opts.detail, 0.85));
  if (opts.detail >= 2) {
    parts.push(cyl(0.2, 0.15, 0.4, C.pot, 3.25, 0, -2.8));
    parts.push(colored(new RoundedBoxGeometry(0.5, 0.7, 0.5, 3, 0.22), C.plant, 3.25, 0.75, -2.8));
  }

  // --- Set dressing for full-bleed framing: the edges of the room must not read as empty. ---
  const rich = opts.detail >= 2;
  const rand = (() => {
    let s = 7;
    return () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
  })();

  // Tall bookshelf on the side wall (z 1.3..2.7, clear of the background desks).
  const bsX = -5.3;
  const bsZ = 2.0;
  const bsW = 1.4;
  for (const dz of [-bsW / 2, bsW / 2]) parts.push(box(0.3, 2.1, 0.03, C.shelf, bsX, 0, bsZ + dz));
  parts.push(box(0.02, 2.1, bsW, C.deskEdge, -5.44, 0, bsZ));
  const levels = [0.05, 0.45, 0.85, 1.25, 1.65, 2.07];
  for (const y of levels) parts.push(box(0.3, 0.03, bsW, C.shelf, bsX, y, bsZ));
  const spines = [C.book1, C.book2, C.book3, C.cup, C.frame];
  for (const y of levels.slice(0, -1)) {
    for (let z = bsZ - bsW / 2 + 0.05; z < bsZ + bsW / 2 - 0.1; ) {
      const bw = rich ? 0.04 + rand() * 0.05 : 0.09 + rand() * 0.06;
      if (rand() > 0.12) parts.push(box(0.2, 0.22 + rand() * 0.12, bw, spines[Math.floor(rand() * spines.length)], bsX, y + 0.03, z + bw / 2));
      z += bw + 0.005;
    }
  }

  // Right edge: a glass partition (frame here, the translucent pane is its own mesh), a
  // cabinet against the back wall with posters above, and a water cooler.
  const px0 = 4.3;
  const px1 = 6.3;
  const pz = -1.9;
  for (const x of [px0, (px0 + px1) / 2, px1]) parts.push(box(0.05, 2.0, 0.05, C.frame, x, 0, pz));
  parts.push(box(px1 - px0, 0.04, 0.05, C.frame, (px0 + px1) / 2, 2.0, pz));
  parts.push(box(px1 - px0, 0.08, 0.05, C.frame, (px0 + px1) / 2, 0.02, pz));
  parts.push(box(px1 - px0 - 0.05, 0.22, 0.03, C.pod, (px0 + px1) / 2, 0.85, pz)); // frosted band
  parts.push(box(1.0, 0.85, 0.5, C.skirting, 5.5, 0, -2.95));
  parts.push(box(1.1, 0.04, 0.54, C.shelf, 5.5, 0.85, -2.95));
  const poster = (x: number, y: number, w: number, h: number, art: ColorRepresentation, accent: ColorRepresentation) => {
    parts.push(box(w + 0.06, h + 0.06, 0.03, C.boardFrame, x, y - 0.03, -3.18));
    parts.push(box(w, h, 0.036, C.cup, x, y, -3.18));
    parts.push(box(w * 0.7, h * 0.4, 0.042, art, x, y + h * 0.4, -3.18));
    parts.push(box(w * 0.4, h * 0.12, 0.042, accent, x, y + h * 0.15, -3.18));
  };
  poster(3.9, 1.5, 0.7, 1.0, C.book1, "#C8E36B");
  if (rich) {
    poster(5.15, 1.7, 0.95, 0.65, C.book3, C.book2);
    poster(5.85, 1.55, 0.3, 0.45, C.book2, C.book1);
    parts.push(box(0.5, 0.22, 0.38, C.cup, 5.5, 0.89, -2.95)); // printer
    parts.push(box(0.4, 0.02, 0.28, C.monitor, 5.5, 1.11, -2.95));
    parts.push(box(0.34, 0.9, 0.34, C.cup, 4.1, 0, -2.9)); // water cooler
    parts.push(cyl(0.14, 0.14, 0.4, "#BFE0E6", 4.1, 0.9, -2.9));
    parts.push(box(0.06, 0.05, 0.05, C.deskLeg, 4.1, 0.72, -2.71));
    // Coat rack left of the door, clear of Alex's walk to it.
    parts.push(cyl(0.02, 0.02, 1.75, C.deskLeg, -4.85, 0, -2.95, 6));
    parts.push(cyl(0.2, 0.22, 0.03, C.deskLeg, -4.85, 0, -2.95, 12));
    for (const [dx, dz] of [[0.07, 0], [-0.07, 0], [0, 0.07], [0, -0.07]] as const) parts.push(box(0.04, 0.03, 0.04, C.deskLeg, -4.85 + dx, 1.72, -2.95 + dz));
    parts.push(...jacketGeometry(-4.85, 1.735, -2.86)); // on the rack's front hook
    parts.push(...bush(C.plant, 6.35, 0.7, -2.35, 0.3, opts.detail), cyl(0.2, 0.15, 0.45, C.pot, 6.35, 0, -2.35));
    parts.push(...bush(C.plant, 6.4, 0.62, 0.3, 0.27, opts.detail), cyl(0.18, 0.14, 0.4, C.pot, 6.4, 0, 0.3));
    parts.push(...bush(C.plant, 4.15, 0.58, -0.9, 0.25, opts.detail), cyl(0.17, 0.13, 0.38, C.pot, 4.15, 0, -0.9));
    // Pendant lamps: cords run out of frame; shades stay above head height (the high shots look down on them).
    for (const [x, z, c] of [[-2.5, -1.4, C.pot], [2.85, -2.15, C.lamp], [5.3, -1.0, C.pot], [-4.85, -0.9, C.lamp]] as const) {
      parts.push(box(0.014, 1.9, 0.014, C.lamp, x, 3.3, z));
      parts.push(colored(new CylinderGeometry(0.05, 0.2, 0.2, 12, 1, true), c, x, 3.2, z));
      parts.push(cyl(0.19, 0.19, 0.01, "#FFF1D0", x, 3.1, z, 12));
    }
  }
  // Background desks on the far left, backs to the camera, against the side wall.
  desk(parts, -4.85, -1.75, Math.PI, { color: C.colleague, cheap: true });
  if (rich) desk(parts, -4.85, -0.05, Math.PI, { color: C.colleague, cheap: true });

  // --- Small lived-in props (all keep clear of the walkway from Alex's desk to the door). ---
  const mug = (x: number, y: number, z: number, c: ColorRepresentation) => {
    parts.push(cyl(0.04, 0.036, 0.09, c, x, y, z, 12));
    parts.push(box(0.012, 0.05, 0.03, c, x + 0.05, y + 0.02, z));
  };
  const papers = (x: number, y: number, z: number, ry = 0) => {
    parts.push(box(0.2, 0.03, 0.28, C.paper, x, y, z, ry));
    parts.push(box(0.19, 0.012, 0.26, C.deskEdge, x, y + 0.03, z, ry + 0.12));
  };
  const DT = 0.765; // desk top height
  papers(0.13, DT, -0.3, 0.1);
  mug(-2.4, DT, -0.85, C.book3); // colleague's desk
  papers(-2.62, DT, -1.88, -0.2);
  mug(-4.62, DT, 0.38, C.cup); // background desks
  papers(-4.72, DT, -2.15, 0.15);
  // A coat slung over the colleague's chair back (world +x is the chair's front; the back is at x = -3.2).
  parts.push(soft(0.12, 0.5, 0.52, 0.04, C.coat, -3.22, 0.5, -1.4));
  parts.push(soft(0.14, 0.12, 0.34, 0.04, "#76604E", -3.22, 0.97, -1.4));
  parts.push(box(0.07, 0.34, 0.1, C.coat, -3.2, 0.2, -1.13));
  // An overflowing bin beside Alex's desk (right side, away from the door route).
  parts.push(...binGeometry(0.55, -1.0, opts.detail));
  // Wall calendar right of the door, days crossed off, one circled.
  parts.push(...calendarGeometry(-2.75, 1.33, -3.2));
  // A cork board of sticky notes on the side wall, above the background desks' monitors.
  parts.push(...stickyWallGeometry(-5.45, 1.45, -0.95, Math.PI / 2, 1.3, 0.6, opts.detail));
  // Alex's cables: monitor and lamp drop off the back of the desk into a power strip behind the
  // bin; its lead runs to a socket on the back wall. On the rug (z > -1.15) they ride on top of it.
  parts.push(...powerStripGeometry(0.42, -1.38, Math.PI));
  parts.push(
    cableGeometry(
      [[0.72, 0.71, -0.12], [0.78, 0.45, -0.2], [0.8, 0.03, -0.3], [0.86, 0.02, -0.6], [0.83, 0.02, -1.1], [0.7, 0.007, -1.32], [0.56, 0.03, -1.38], [0.52, 0.06, -1.38]],
      0.006,
      opts.detail,
    ),
    cableGeometry(
      [[0.78, 0.772, -0.62], [0.83, 0.765, -0.64], [0.835, 0.6, -0.66], [0.835, 0.04, -0.7], [0.8, 0.02, -0.95], [0.74, 0.007, -1.25], [0.5, 0.03, -1.39], [0.465, 0.06, -1.38]],
      0.006,
      opts.detail,
    ),
    cableGeometry([[0.27, 0.0175, -1.38], [0.15, 0.007, -1.45], [0.0, 0.007, -2.0], [-0.15, 0.007, -2.85], [-0.2, 0.007, -3.08], [-0.2, 0.1, -3.14], [-0.2, 0.24, -3.165]], 0.006, opts.detail),
  );
  parts.push(...wallSocketGeometry(-0.2, 0.2, -3.2));
  // The colleague's cable under their desk.
  parts.push(box(0.014, 0.7, 0.014, C.cable, -2.3, 0, -1.9));
  parts.push(box(0.014, 0.008, 1.25, C.cable, -2.3, 0, -2.5));
  // Sticky notes on the background monitors' bezels (user side faces +x).
  for (const [z, ys] of rich ? ([[-1.75, 0], [-0.05, 1]] as const) : ([[-1.75, 0]] as const)) {
    parts.push(box(0.004, 0.05, 0.05, C.noteA, -5.092, 1.22 - ys * 0.01, z - 0.22));
    parts.push(box(0.004, 0.05, 0.05, C.noteB, -5.092, 1.12, z - 0.22 + 0.01 * (ys + 1)));
    parts.push(box(0.004, 0.05, 0.05, C.noteC, -5.092, 1.21, z + 0.23));
  }
  // Desk plants on the background desks.
  const deskPlant = (x: number, z: number) => {
    parts.push(cyl(0.05, 0.04, 0.09, C.pot, x, DT, z, 10));
    parts.push(colored(new IcosahedronGeometry(0.085, 1), C.plant, x, DT + 0.15, z));
  };
  deskPlant(-4.7, -1.2);
  if (rich) deskPlant(-4.7, -0.55);

  const geo = mergeGeometries(parts)!;
  parts.forEach((p) => p.dispose());
  bakeAO(geo);
  const mat = toon("#ffffff", { vertexColors: true });
  const root = new Group();
  root.name = "office";
  const mesh = new Mesh(geo, mat);
  root.add(mesh);

  // Glass of the partition: the one translucent piece, so it is its own mesh.
  const glassGeo = new BoxGeometry(px1 - px0 - 0.05, 1.8, 0.012).translate((px0 + px1) / 2, 1.0, pz);
  const glassMat = patchWorld(new MeshBasicMaterial({ color: "#CFE3E0", transparent: true, opacity: 0.18, depthWrite: false, fog: false }), { key: "glass" });
  const glass = new Mesh(glassGeo, glassMat);
  glass.renderOrder = 1;
  root.add(glass);

  const skyline = createSkyline(opts.detail);
  skyline.update(8 * 60);
  root.add(skyline.group);

  let lineGeo: EdgesGeometry | null = null;
  let lineMat: LineBasicMaterial | null = null;
  if (opts.edges) {
    lineGeo = new EdgesGeometry(geo, 40);
    lineMat = patchWorld(new LineBasicMaterial({ color: new Color("#17201C"), fog: false, transparent: true, opacity: 0.22 }), {
      key: "edges",
    });
    root.add(new LineSegments(lineGeo, lineMat));
  }

  // Chairs (Alex's, the colleague's, and the meeting pod's empty one).
  const chairGeo = chairGeometry();
  const chairMat = toon("#ffffff", { vertexColors: true, key: "toon-vc" });
  const chair = (x: number, z: number, ry: number) => {
    const m = new Mesh(chairGeo, chairMat);
    m.position.set(x, 0, z);
    m.rotation.y = ry;
    root.add(m);
    return m;
  };
  const alexChair = chair(OFFICE.alex[0] - 0.02, 0, -Math.PI / 2);
  chair(-2.98, -1.4, -Math.PI / 2);
  const emptyChair = chair(OFFICE.emptyChair[0], OFFICE.emptyChair[2], -0.9);
  chair(-4.37, -1.75, Math.PI / 2); // background desks face the side wall
  if (rich) chair(-4.37, -0.05, Math.PI / 2);

  // Clock hands (rotated from the story clock).
  const handGeo = new BoxGeometry(0.018, 1, 0.012);
  handGeo.translate(0, 0.5, 0);
  const handMat = toon("#26322C", { key: "toon" });
  const hourHand = new Mesh(handGeo, handMat);
  hourHand.scale.y = 0.13;
  const minuteHand = new Mesh(handGeo, handMat);
  minuteHand.scale.set(0.8, 0.19, 1);
  for (const h of [hourHand, minuteHand]) {
    h.position.set(OFFICE.clock[0], OFFICE.clock[1], OFFICE.clock[2] + 0.025);
    root.add(h);
  }

  // The phone (its own mesh: chapter 5 flies into it).
  const phoneGeo = phoneGeometry(opts.detail);
  const phoneMat = toon("#ffffff", { vertexColors: true, key: "toon-vc" });
  const phone = new Mesh(phoneGeo, phoneMat);
  phone.position.set(...OFFICE.phone);
  phone.rotation.y = 0.35;
  root.add(phone);

  // Chapter 4's takeaway dinner (its own mesh: create-world shows it only while it is late).
  const takeawayGeo = takeawayGeometry();
  const takeaway = new Mesh(takeawayGeo, phoneMat);
  takeaway.position.set(0.46, DESK, 0.43);
  takeaway.rotation.y = 0.25;
  takeaway.visible = false;
  root.add(takeaway);

  return {
    root,
    alexChair,
    emptyChair,
    phone,
    takeaway,
    skyline,
    /** Minutes since midnight -> hand angles and the city outside the window. */
    setClock(minutes: number) {
      const m = minutes % 1440;
      hourHand.rotation.z = -((m % 720) / 720) * Math.PI * 2;
      minuteHand.rotation.z = -((m % 60) / 60) * Math.PI * 2;
      skyline.update(minutes);
    },
    dispose() {
      geo.dispose();
      mat.dispose();
      glassGeo.dispose();
      glassMat.dispose();
      skyline.dispose();
      chairGeo.dispose();
      chairMat.dispose();
      handGeo.dispose();
      handMat.dispose();
      phoneGeo.dispose();
      takeawayGeo.dispose();
      phoneMat.dispose();
      lineGeo?.dispose();
      lineMat?.dispose();
    },
  };
}
