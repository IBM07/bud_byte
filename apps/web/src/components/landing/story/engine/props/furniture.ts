import { BoxGeometry, CylinderGeometry, IcosahedronGeometry, type BufferGeometry, type ColorRepresentation } from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import { colored } from "./colored.ts";

/*
 * Furniture-scale props (batch 3), rebuilt in code from the Blender reference models: the task
 * chair every seat in the office shares, and the laptop on the meeting table. Units: metres.
 */

const K = {
  frame: "#4E5A54",
  dark: "#2F3A35",
  caster: "#26322C",
  lid: "#9FA9A3",
  deck: "#B7BFBA",
  keys: "#3E4A45",
  screen: "#DCEAE5",
  bezel: "#26322C",
  ui: "#8A9BB0",
};

type Part = readonly [BufferGeometry, ColorRepresentation];
const place = (ps: readonly Part[], x: number, y: number, z: number, ry = 0) => ps.map(([g, c]) => colored(g, c, x, y, z, ry));

/**
 * An office task chair: padded seat and backrest, a spine, a gas lift and a five-star base on
 * casters. Same frame as the old block chair (seat top at y 0.51, backrest toward local +z), so
 * every pose and placement that sat on that one still fits. No armrests: Alex's arms rest and
 * swing where they would be.
 */
export function taskChairGeometry(color: ColorRepresentation = "#3E4A45") {
  const ps: Part[] = [
    [new RoundedBoxGeometry(0.46, 0.07, 0.46, 2, 0.03).translate(0, 0.475, 0), color],
    [new BoxGeometry(0.36, 0.03, 0.34).translate(0, 0.43, 0.01), K.dark], // seat mechanism
    [new RoundedBoxGeometry(0.42, 0.46, 0.06, 2, 0.03).rotateX(-0.08).translate(0, 0.83, 0.24), color],
    [new BoxGeometry(0.05, 0.36, 0.025).rotateX(-0.08).translate(0, 0.6, 0.275), K.dark], // spine
    [new BoxGeometry(0.05, 0.025, 0.12).translate(0, 0.43, 0.22), K.dark],
    [new CylinderGeometry(0.022, 0.022, 0.3, 8).translate(0, 0.27, 0), K.frame], // gas lift
    [new CylinderGeometry(0.034, 0.034, 0.12, 8).translate(0, 0.15, 0), K.dark],
    [new CylinderGeometry(0.05, 0.055, 0.05, 10).translate(0, 0.085, 0), K.dark],
  ];
  for (let i = 0; i < 5; i++) {
    const a = (i / 5) * Math.PI * 2;
    // Legs splay out and slightly down from the hub; each ends in a caster.
    ps.push([new BoxGeometry(0.05, 0.03, 0.28).translate(0, 0, 0.14).rotateX(0.12).rotateY(a).translate(0, 0.085, 0), K.frame]);
    ps.push([new IcosahedronGeometry(0.028, 0).translate(0.27 * Math.sin(a), 0.028 * 0.8507,0.27 * Math.cos(a)), K.caster]);
  }
  const parts = place(ps, 0, 0, 0);
  const g = mergeGeometries(parts)!;
  parts.forEach((p) => p.dispose());
  return g;
}

/**
 * An open laptop (14"), hinge along local x at the back (-z), the screen tilted back about 105
 * degrees, lit with a plain app window. `y` is the table top; the user sits on the +z side.
 */
export function laptopGeometry(x: number, y: number, z: number, ry: number) {
  const tilt = -0.26; // back from vertical
  const lid = (g: BufferGeometry) => g.translate(0, 0.11, 0).rotateX(tilt).translate(0, 0.016, -0.11);
  return place(
    [
      [new RoundedBoxGeometry(0.32, 0.016, 0.22, 1, 0.006).translate(0, 0.008, 0), K.deck],
      [new BoxGeometry(0.27, 0.002, 0.1).translate(0, 0.017, -0.035), K.keys], // keyboard
      [new BoxGeometry(0.1, 0.002, 0.06).translate(0, 0.017, 0.07), K.lid], // trackpad
      [lid(new BoxGeometry(0.32, 0.22, 0.008).translate(0, 0, -0.004)), K.lid],
      [lid(new BoxGeometry(0.3, 0.2, 0.002).translate(0, 0, 0.001)), K.bezel],
      [lid(new BoxGeometry(0.28, 0.17, 0.002).translate(0, 0.005, 0.002)), K.screen],
      [lid(new BoxGeometry(0.2, 0.02, 0.002).translate(-0.03, 0.06, 0.003)), K.ui],
      [lid(new BoxGeometry(0.12, 0.05, 0.002).translate(-0.07, -0.005, 0.003)), K.ui],
    ],
    x,
    y,
    z,
    ry,
  );
}
