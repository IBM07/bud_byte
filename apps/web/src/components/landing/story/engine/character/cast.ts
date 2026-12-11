import { CapsuleGeometry, Group, Mesh, SphereGeometry, type BufferGeometry } from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import { toon } from "../materials/world-material";
import { chairGeometry, colored } from "../props/office";

/*
 * The supporting cast (spec §4): simplified figures, each ONE merged vertex-coloured mesh
 * (one draw call), posed at build time. They carry the story's other people: the 11:00
 * meeting that starts without Alex, and the manager at the door. Faces are just enough to
 * read: dot eyes, and brows angled into a frown when the moment needs one.
 */

type Look = { skin: string; top: string; bottom: string; hair: string; ink: string };

export const MANAGER: Look = { skin: "#B98A6E", top: "#56636F", bottom: "#3B444D", hair: "#3A3530", ink: "#17201C" };
export const PRIYA: Look = { skin: "#9C6B52", top: "#C08A3E", bottom: "#4E5A54", hair: "#1E1A17", ink: "#17201C" };
export const COLLEAGUE: Look = { skin: "#D0A88C", top: "#8A9BB0", bottom: "#5A6560", hair: "#6B4A33", ink: "#17201C" };

/** A figure facing +z, feet at y = 0. */
function figure(look: Look, opts: { seated: boolean; frown?: boolean; armsCrossed?: boolean }) {
  const parts: BufferGeometry[] = [];
  const hipY = opts.seated ? 0.52 : 0.95;
  const chestY = hipY + 0.3;
  const headY = hipY + 0.68;
  parts.push(colored(new RoundedBoxGeometry(0.36, 0.5, 0.22, 2, 0.08), look.top, 0, chestY, 0));
  parts.push(colored(new SphereGeometry(0.15, 14, 10), look.skin, 0, headY, 0.01));
  parts.push(colored(new SphereGeometry(0.155, 14, 8, 0, Math.PI * 2, 0, Math.PI * 0.5), look.hair, 0, headY + 0.015, -0.005));
  // Eyes and brows on the face (+z).
  for (const sx of [-1, 1]) {
    parts.push(colored(new SphereGeometry(0.016, 6, 4), look.ink, sx * 0.05, headY + 0.015, 0.145));
    const brow = new RoundedBoxGeometry(0.06, 0.014, 0.012, 1, 0.005);
    brow.rotateZ(opts.frown ? sx * 0.45 : 0);
    parts.push(colored(brow, look.ink, sx * 0.052, headY + 0.065 - (opts.frown ? 0.008 : 0), 0.14));
  }
  if (opts.frown) {
    const mouth = new RoundedBoxGeometry(0.07, 0.012, 0.01, 1, 0.005);
    parts.push(colored(mouth, look.ink, 0, headY - 0.06, 0.142));
  }
  // Arms: crossed (a slab across the chest), or hanging / resting on the table.
  if (opts.armsCrossed) {
    parts.push(colored(new CapsuleGeometry(0.055, 0.3, 4, 8).rotateZ(Math.PI / 2), look.top, 0, chestY + 0.02, 0.13));
    for (const sx of [-1, 1]) parts.push(colored(new CapsuleGeometry(0.055, 0.2, 4, 8), look.top, sx * 0.21, chestY + 0.06, 0.04));
  } else if (opts.seated) {
    for (const sx of [-1, 1]) {
      const arm = new CapsuleGeometry(0.05, 0.3, 4, 8);
      arm.rotateX(-1.1);
      parts.push(colored(arm, look.top, sx * 0.2, chestY - 0.02, 0.13));
    }
  } else {
    for (const sx of [-1, 1]) parts.push(colored(new CapsuleGeometry(0.05, 0.42, 4, 8), look.top, sx * 0.22, chestY - 0.05, 0));
  }
  // Legs.
  for (const sx of [-1, 1]) {
    if (opts.seated) {
      parts.push(colored(new CapsuleGeometry(0.065, 0.32, 4, 8).rotateX(Math.PI / 2), look.bottom, sx * 0.1, hipY, 0.18));
      parts.push(colored(new CapsuleGeometry(0.058, 0.36, 4, 8), look.bottom, sx * 0.1, 0.27, 0.36));
    } else {
      parts.push(colored(new CapsuleGeometry(0.068, 0.78, 4, 8), look.bottom, sx * 0.1, 0.47, 0));
    }
  }
  const geo = mergeGeometries(parts)!;
  parts.forEach((p) => p.dispose());
  return geo;
}

export type Cast = ReturnType<typeof createCast>;

/** Meeting pod centre (office.ts) and the empty chair Alex should be in. */
const POD = { x: 2.85, z: -2.15 };

export function createCast() {
  const mat = toon("#ffffff", { vertexColors: true, key: "toon-vc" });
  const geos: BufferGeometry[] = [];
  const add = (g: BufferGeometry) => (geos.push(g), g);

  // The 11:00 meeting: two people at the pod, the chair facing the camera left empty.
  const meeting = new Group();
  meeting.name = "meeting";
  const chairGeo = add(chairGeometry());
  const seat = (look: Look, x: number, z: number) => {
    const ry = Math.atan2(POD.x - x, POD.z - z);
    const person = new Mesh(add(figure(look, { seated: true })), mat);
    person.position.set(x, 0, z);
    person.rotation.y = ry;
    const chair = new Mesh(chairGeo, mat);
    chair.position.set(x, 0, z);
    chair.rotation.y = ry + Math.PI; // the backrest sits behind them
    meeting.add(person, chair);
  };
  seat(PRIYA, 3.45, -2.4);
  seat(COLLEAGUE, 2.3, -2.62);

  // The manager: steps in through the door, arms crossed, frowning.
  const manager = new Mesh(add(figure(MANAGER, { seated: false, frown: true, armsCrossed: true })), mat);
  manager.name = "manager";

  return {
    meeting,
    manager,
    dispose() {
      geos.forEach((g) => g.dispose());
      mat.dispose();
    },
  };
}
