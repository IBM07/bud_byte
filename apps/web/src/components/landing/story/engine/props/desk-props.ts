import {
  BoxGeometry,
  BufferGeometry,
  CircleGeometry,
  CylinderGeometry,
  Float32BufferAttribute,
  IcosahedronGeometry,
  LatheGeometry,
  Quaternion,
  TorusGeometry,
  Vector2,
  Vector3,
  type ColorRepresentation,
} from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import { colored } from "./colored.ts";

/*
 * Alex's desk props, rebuilt in code from the Blender reference models (same sizes and
 * colours; no model files). Each builder returns vertex-coloured, non-indexed geometry in
 * world space, ready to push into the office's merged parts list. The phone and the
 * takeaway box are merged into their own geometry because they are separate meshes.
 * Local frame for every prop: origin at its contact point on the desk, y up; `ry` turns it.
 * `detail` < 2 (lite tier) lowers segment counts. Units: metres.
 */

/** Colours from the Blender props that the office palette has no name for. Never lime: that is BudByte's. */
const K = {
  dark: "#2F3A35", // lamp body, matches the office's lamp
  brass: "#9C8A6A",
  glow: "#F2C77A", // inside the shade: the same warm as the lamp's light pool
  cup: "#F6F3EC",
  coffee: "#5A3A2A",
  pot: "#B9826A",
  soil: "#3B2F28",
  leaf: "#4F8063",
  leaf2: "#5F9174",
  cover: "#1D5E52",
  pages: "#F2F4F0",
  ink: "#26322C",
  tip: "#CBD3CA",
  noteY: "#F4D97A",
  noteP: "#E8A99C",
  case: "#26322C",
  bezel: "#0E1412",
  box: "#F2F4F0",
  noodle: "#E8C97A",
  sauce: "#C99A7E",
  fork: "#CBD3CA",
};

type Part = readonly [BufferGeometry, ColorRepresentation];
const UP = new Vector3(0, 1, 0);

/** Colour each part and move the whole prop into place (its parts share one origin and turn). */
const place = (ps: readonly Part[], x: number, y: number, z: number, ry = 0) => ps.map(([g, c]) => colored(g, c, x, y, z, ry));

/** A cylinder spanning a -> b (world space). */
function limb(a: Vector3, b: Vector3, r: number, seg: number) {
  const d = b.clone().sub(a);
  const g = new CylinderGeometry(r, r, d.length(), seg);
  g.applyQuaternion(new Quaternion().setFromUnitVectors(UP, d.normalize()));
  const m = a.clone().add(b).multiplyScalar(0.5);
  return g.translate(m.x, m.y, m.z);
}

/** Flip a non-indexed geometry's winding so its faces look the other way (e.g. the inside of a shade). */
function flip(g: BufferGeometry) {
  const p = g.getAttribute("position");
  for (let i = 0; i < p.count; i += 3) {
    const x = p.getX(i + 1);
    const y = p.getY(i + 1);
    const z = p.getZ(i + 1);
    p.setXYZ(i + 1, p.getX(i + 2), p.getY(i + 2), p.getZ(i + 2));
    p.setXYZ(i + 2, x, y, z);
  }
  g.computeVertexNormals();
  return g;
}

/**
 * The articulated desk lamp. `base` is where its foot stands on the desk, `mouth` the centre
 * of the shade's opening: put it on OFFICE.lamp and the light pool (uLampPos) and the dust
 * motes start there. The shade aims at `target`, a point on the desk.
 */
export function lampGeometry(base: readonly [number, number, number], mouth: readonly [number, number, number], detail: number, target: readonly [number, number, number]) {
  const full = detail >= 2;
  const seg = full ? 16 : 10;
  const B = new Vector3(...base);
  const M = new Vector3(...mouth);
  const aim = new Vector3(...target).sub(M).normalize();
  const H = 0.147; // shade length
  const apex = M.clone().addScaledVector(aim, -H);
  const j0 = B.clone().add(new Vector3(0, 0.035, 0));
  const j2 = apex.clone().addScaledVector(aim, -0.01);
  // Elbow: up and behind the base, so the arm reads as a bent knee, not a pole.
  const j1 = new Vector3(B.x + 0.06, B.y + 0.365, B.z - 0.03);
  const ps: Part[] = [];
  ps.push([new CylinderGeometry(0.075, 0.085, 0.025, seg).translate(B.x, B.y + 0.0125, B.z), K.dark]);
  ps.push([limb(j0, j1, 0.009, full ? 8 : 6), K.dark]);
  ps.push([limb(j1, j2, 0.009, full ? 8 : 6), K.dark]);
  for (const j of [j0, j1, j2]) ps.push([new IcosahedronGeometry(0.017, 0).translate(j.x, j.y, j.z), K.brass]);
  // Shade: an open cone, its wide end on the mouth. The inner surface is a warm second skin.
  const toAim = new Quaternion().setFromUnitVectors(new Vector3(0, -1, 0), aim);
  const mid = apex.clone().addScaledVector(aim, H / 2);
  const cone = (r: number) => new CylinderGeometry(0.022 * r, 0.105 * r, H, seg, 1, true).applyQuaternion(toAim).translate(mid.x, mid.y, mid.z);
  ps.push([cone(1), K.dark]);
  ps.push([flip(cone(0.96).toNonIndexed()), K.glow]);
  const bulb = apex.clone().addScaledVector(aim, 0.045);
  ps.push([new IcosahedronGeometry(0.028, full ? 1 : 0).translate(bulb.x, bulb.y, bulb.z), K.glow]);
  return place(ps, 0, 0, 0);
}

/** A hollow cream mug with coffee in it; the handle points along local +x. */
export function mugGeometry(x: number, y: number, z: number, ry: number, detail: number) {
  const full = detail >= 2;
  const profile = [
    [0, 0],
    [0.036, 0],
    [0.041, 0.006],
    [0.042, 0.09],
    [0.0395, 0.095],
    [0.036, 0.09],
    [0.036, 0.01],
    [0, 0.01],
  ].map(([r, h]) => new Vector2(r, h));
  const handle = new TorusGeometry(0.026, 0.0052, full ? 6 : 4, full ? 10 : 6, Math.PI).rotateZ(-Math.PI / 2).scale(0.8, 1.15, 1).translate(0.037, 0.052, 0);
  return place(
    [
      [new LatheGeometry(profile, full ? 16 : 10), K.cup],
      [new CircleGeometry(0.0355, full ? 16 : 10).rotateX(-Math.PI / 2).translate(0, 0.077, 0), K.coffee],
      [handle, K.cup],
    ],
    x,
    y,
    z,
    ry,
  );
}

/** One pointed leaf, two-sided, standing on the soil and leaning outward (tilt) along yaw. */
function leaf(length: number, width: number, tilt: number, yaw: number, lift: number) {
  const outline = [
    [0, 0],
    [0.55, 0.2],
    [1, 0.5],
    [0.6, 0.8],
    [0, 1],
    [-0.6, 0.8],
    [-1, 0.5],
    [-0.55, 0.2],
  ];
  // The blade bows outward toward its tip, so it reads as a leaf rather than a card.
  const pt = (u: number, v: number) => [u * width, v * length, 0.17 * length * v * v] as const;
  const c = pt(0, 0.5);
  const tris: number[] = [];
  for (let i = 0; i < outline.length; i++) {
    const a = pt(outline[i][0], outline[i][1]);
    const b = pt(outline[(i + 1) % outline.length][0], outline[(i + 1) % outline.length][1]);
    tris.push(...c, ...a, ...b, ...c, ...b, ...a); // front, then the back face
  }
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(tris, 3));
  g.computeVertexNormals();
  return g.rotateX(tilt).rotateY(yaw).translate(0, lift, 0);
}

/** Terracotta pot with soil and a rosette of pointed leaves. `s` scales the whole plant. */
export function plantGeometry(x: number, y: number, z: number, detail: number, s = 1) {
  const full = detail >= 2;
  const pot = [
    [0, 0],
    [0.03, 0],
    [0.044, 0.075],
    [0.047, 0.08],
    [0.047, 0.088],
    [0.042, 0.088],
    [0.042, 0.078],
  ].map(([r, h]) => new Vector2(r, h));
  const ps: Part[] = [[new LatheGeometry(pot, full ? 12 : 8), K.pot]];
  ps.push([new CircleGeometry(0.0425, full ? 12 : 8).rotateX(-Math.PI / 2).translate(0, 0.079, 0), K.soil]);
  const deg = Math.PI / 180;
  const ring = full ? 8 : 4;
  for (let i = 0; i < ring; i++) {
    const yaw = (i * 360) / ring + (i % 2 ? 9 : -7);
    ps.push([leaf(0.085 + (i % 3) * 0.014, 0.017, (38 - (i % 3) * 10) * deg, yaw * deg, 0.08), i % 2 ? K.leaf : K.leaf2]);
  }
  ps.push([leaf(0.12, 0.018, 12 * deg, 35 * deg, 0.08), K.leaf2]);
  if (full) {
    ps.push([leaf(0.105, 0.016, 16 * deg, 215 * deg, 0.08), K.leaf]);
    ps.push([leaf(0.095, 0.016, 10 * deg, 120 * deg, 0.08), K.leaf2]);
  }
  for (const [g] of ps) g.scale(s, s, s);
  return place(ps, x, y, z);
}

/** A closed pine notebook (long side along local z) with a brass elastic band, and a pen beside it. */
export function notebookGeometry(x: number, y: number, z: number, ry: number) {
  const b = (w: number, h: number, d: number, px: number, py: number, pz: number) => new BoxGeometry(w, h, d).translate(px, py + h / 2, pz);
  const pen = (r: number, a: number, len: number) => new CylinderGeometry(r, r, len, 6).rotateX(Math.PI / 2).translate(0.11, 0.0045, a + len / 2);
  return place(
    [
      [b(0.15, 0.0035, 0.21, 0, 0, 0), K.cover],
      [b(0.145, 0.0115, 0.205, 0.0025, 0.0035, 0), K.pages],
      [b(0.15, 0.0035, 0.21, 0, 0.015, 0), K.cover],
      [b(0.006, 0.0185, 0.21, -0.075, 0, 0), K.cover],
      [b(0.01, 0.019, 0.212, 0.05, 0, 0), K.brass],
      [pen(0.0042, -0.075, 0.14), K.ink],
      [pen(0.0044, 0.065, 0.017), K.brass],
      [pen(0.0018, -0.088, 0.013), K.tip],
    ],
    x,
    y,
    z,
    ry,
  );
}

/** A 3x3" sticky-note pad and two loose notes (one pink). */
export function postitGeometry(x: number, y: number, z: number, ry: number) {
  const note = (h: number, px: number, pz: number, turn: number) => new BoxGeometry(0.076, h, 0.076).rotateY(turn).translate(px, h / 2, pz);
  return place(
    [
      [note(0.012, 0, 0, 0), K.noteY],
      [note(0.0008, 0.085, 0.02, 0.21), K.noteP],
      [note(0.0008, 0.07, -0.07, -0.31), K.noteY],
    ],
    x,
    y,
    z,
    ry,
  );
}

/**
 * The phone, centred on its own origin like the slab it replaces (body 0.075 x 0.009 x 0.15),
 * so the Telegram canvas (phone-screen.ts, 0.067 x 0.138 at +0.0052) still sits on its face.
 */
export function phoneGeometry(detail: number) {
  const full = detail >= 2;
  const parts = place(
    [
      [new RoundedBoxGeometry(0.075, 0.009, 0.15, full ? 2 : 1, 0.004), K.case],
      [new BoxGeometry(0.071, 0.0004, 0.144).translate(0, 0.0047, 0), K.bezel],
      [new BoxGeometry(0.003, 0.004, 0.022).translate(0.0385, 0, -0.03), K.bezel],
      [new BoxGeometry(0.003, 0.004, 0.012).translate(-0.0385, 0, -0.035), K.bezel],
    ],
    0,
    0,
    0,
  );
  const g = mergeGeometries(parts)!;
  parts.forEach((p) => p.dispose());
  return g;
}

/** Chapter 4's dinner at the desk: an opened takeaway box, noodles, lid propped back, a fork. Its own mesh. */
export function takeawayGeometry() {
  const lid = new BoxGeometry(0.16, 0.004, 0.13).translate(0.08, 0, 0).rotateZ((70 * Math.PI) / 180).translate(0.08, 0.065, 0);
  const noodle = (dz: number) => new CylinderGeometry(0.007, 0.007, 0.1, 5).rotateX(Math.PI / 2).rotateY(0.25 * dz * 30).translate(-0.01 + dz, 0.07, 0);
  const parts = place(
    [
      [new BoxGeometry(0.16, 0.065, 0.13).translate(0, 0.0325, 0), K.box],
      [new BoxGeometry(0.14, 0.006, 0.11).translate(0, 0.064, 0), K.sauce],
      [noodle(-0.04), K.noodle],
      [noodle(0.0), K.noodle],
      [noodle(0.035), K.noodle],
      [lid, K.box],
      [new BoxGeometry(0.004, 0.012, 0.05).translate(0, 0.072, 0), K.brass],
      [new BoxGeometry(0.11, 0.003, 0.008).translate(-0.02, 0.0015, 0.1), K.fork],
      [new BoxGeometry(0.03, 0.003, 0.0018).translate(-0.09, 0.0015, 0.096), K.fork],
      [new BoxGeometry(0.03, 0.003, 0.0018).translate(-0.09, 0.0015, 0.104), K.fork],
    ],
    0,
    0,
    0,
  );
  const g = mergeGeometries(parts)!;
  parts.forEach((p) => p.dispose());
  return g;
}
