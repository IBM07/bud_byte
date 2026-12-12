import { BoxGeometry, CylinderGeometry, Quaternion, TorusGeometry, Vector3, type BufferGeometry, type ColorRepresentation } from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import { colored } from "./colored.ts";

/*
 * Alex's accessories (batch 3), rebuilt in code from the Blender reference models. The worn
 * ones are built in a joint's local frame (character/alex.ts: the figure faces local +z; head
 * joint: head sphere R 0.175 centred at y 0.19, eyes at x +-0.062, y 0.2; chest joint: torso
 * 0.42 x 0.52 x 0.25 centred at y 0.25, hoodie collar ring at y 0.515) and returned merged, one
 * geometry per joint. The tote stands on the floor in world space. Never lime: BudByte's badge
 * (create-world.ts, chest x 0.1, y 0.36) is the only lime on Alex.
 */

const K = {
  frame: "#2F3A35",
  phones: "#2F3A35",
  pad: "#3E4A45",
  accent: "#9C8A6A",
  strap: "#B9826A",
  card: "#F6F3EC",
  cardBand: "#8A9BB0",
  clip: "#9C8A6A",
  canvas: "#E3D7BF",
  print: "#1D5E52",
  handle: "#C99A7E",
};

type Part = readonly [BufferGeometry, ColorRepresentation];
const UP = new Vector3(0, 1, 0);

const merged = (ps: readonly Part[]) => {
  const parts = ps.map(([g, c]) => colored(g, c, 0, 0, 0));
  const g = mergeGeometries(parts)!;
  parts.forEach((p) => p.dispose());
  return g;
};

/** A thin rod from a to b. */
function rod(a: readonly [number, number, number], b: readonly [number, number, number], r: number, seg: number) {
  const A = new Vector3(...a);
  const d = new Vector3(...b).sub(A);
  const g = new CylinderGeometry(r, r, d.length(), seg);
  g.applyQuaternion(new Quaternion().setFromUnitVectors(UP, d.clone().normalize()));
  const m = A.addScaledVector(d, 0.5);
  return g.translate(m.x, m.y, m.z);
}

/** Round glasses in the head joint's frame: rims around the eyes, a bridge, temples back to the ears. */
export function glassesGeometry(detail: number) {
  const seg = detail >= 2 ? 16 : 10;
  const Y = 0.205;
  const Z = 0.18;
  const ps: Part[] = [];
  for (const sx of [-1, 1]) {
    ps.push([new TorusGeometry(0.046, 0.0055, 4, seg).translate(sx * 0.062, Y, Z), K.frame]);
    ps.push([rod([sx * 0.106, Y + 0.012, Z - 0.004], [sx * 0.168, Y + 0.002, 0.0], 0.004, 4), K.frame]);
  }
  ps.push([rod([-0.018, Y + 0.012, Z + 0.002], [0.018, Y + 0.012, Z + 0.002], 0.004, 4), K.frame]);
  return merged(ps);
}

/**
 * Over-ear headphones resting around the neck, in the chest joint's frame: the band curves round
 * the back of the hoodie collar and the cups sit on it either side, turned forward.
 */
export function neckHeadphonesGeometry(detail: number) {
  const seg = detail >= 2 ? 14 : 8;
  const Y = 0.565;
  const ps: Part[] = [
    // Half ring behind the neck (built in XY, laid flat and opened toward -z).
    [new TorusGeometry(0.172, 0.011, 5, seg, Math.PI).rotateX(-Math.PI / 2).translate(0, Y, 0), K.phones],
  ];
  for (const sx of [-1, 1]) {
    ps.push([rod([sx * 0.172, Y, 0], [sx * 0.172, Y - 0.005, 0.04], 0.009, 5), K.phones]); // yoke
    const cup = (r: number, h: number) => new CylinderGeometry(r, r, h, seg).rotateZ(Math.PI / 2).rotateY(sx * 0.5).translate(sx * 0.175, Y - 0.01, 0.065);
    ps.push([cup(0.05, 0.034), K.phones]);
    ps.push([cup(0.038, 0.038), K.pad]);
    ps.push([cup(0.02, 0.036), K.accent]);
  }
  return merged(ps);
}

/** A lanyard and ID card on the chest joint's frame: two straps from the collar to a card mid-chest. */
export function lanyardGeometry() {
  const ps: Part[] = [];
  for (const sx of [-1, 1]) {
    ps.push([rod([sx * 0.075, 0.5, 0.092], [sx * 0.04, 0.33, 0.13], 0.006, 4), K.strap]);
    ps.push([rod([sx * 0.04, 0.33, 0.13], [0, 0.245, 0.134], 0.006, 4), K.strap]);
  }
  ps.push([new BoxGeometry(0.012, 0.022, 0.006).translate(0, 0.235, 0.135), K.clip]);
  ps.push([new RoundedBoxGeometry(0.056, 0.08, 0.004, 1, 0.003).translate(0, 0.185, 0.136), K.card]);
  ps.push([new BoxGeometry(0.056, 0.016, 0.005).translate(0, 0.21, 0.136), K.cardBand]);
  ps.push([new BoxGeometry(0.02, 0.024, 0.005).translate(-0.012, 0.18, 0.137), K.cardBand]); // photo
  return merged(ps);
}

/**
 * A canvas tote bag standing on the floor at (x, y, z), leaning back a little against whatever
 * is behind it (-z); handles up, the printed side toward +z. Merged into the office (static).
 */
export function toteGeometry(x: number, y: number, z: number, ry: number) {
  const lean = -0.12;
  const t = (g: BufferGeometry) => g.rotateX(lean);
  const ps: Part[] = [
    // Rows at 1/3 height give bakeAO's floor-contact gradient a vertex row to stop at.
    [t(new BoxGeometry(0.36, 0.38, 0.1, 1, 3, 1).translate(0, 0.19, 0)), K.canvas],
    [t(new BoxGeometry(0.2, 0.12, 0.004).translate(0, 0.22, 0.051)), K.print],
  ];
  for (const sx of [-1, 1]) ps.push([t(new TorusGeometry(0.07, 0.008, 4, 10, Math.PI).translate(sx * 0.09, 0.38, 0)), K.handle]);
  return ps.map(([g, c]) => colored(g, c, x, y, z, ry));
}
