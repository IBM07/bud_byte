import { BufferGeometry, DoubleSide, Float32BufferAttribute, Group, Mesh, PlaneGeometry, type Vector3Tuple } from "three";

import { flat, toon } from "../materials/world-material";

/*
 * The wrong-attachment paper plane (spec ch3): folded from six triangles, with a small
 * alarm-red tag (the wrong file) riding on its back. It flies from Alex's desk to Priya's
 * and stays there; chapter 8's right invoice is a second flight (P4).
 */

function planeGeometry() {
  // Nose at +z. Two wings and a keel, slightly dihedral.
  const v = [
    // left wing
    0, 0, 0.16, -0.09, 0.012, -0.08, 0, 0, -0.08,
    // right wing
    0, 0, 0.16, 0, 0, -0.08, 0.09, 0.012, -0.08,
    // keel
    0, 0, 0.16, 0, 0, -0.08, 0, -0.035, -0.06,
  ];
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(v, 3));
  g.computeVertexNormals();
  return g;
}

export type PaperPlane = ReturnType<typeof createPaperPlane>;

export function createPaperPlane(from: Vector3Tuple, to: Vector3Tuple, tagStyle: { color: string; lime?: boolean } = { color: "#B3261E" }) {
  const geo = planeGeometry();
  const mat = toon("#F6F3EC", { key: "toon" });
  mat.side = DoubleSide;
  const tagGeo = new PlaneGeometry(0.05, 0.03);
  const tagMat = flat(tagStyle.color, { lime: tagStyle.lime, key: tagStyle.lime ? "flat-lime" : "flat" });
  tagMat.side = DoubleSide;
  const root = new Group();
  root.name = "paper-plane";
  const body = new Mesh(geo, mat);
  const tag = new Mesh(tagGeo, tagMat);
  tag.position.set(0, 0.03, -0.03);
  tag.rotation.x = -0.4;
  root.add(body, tag);
  root.visible = false;

  return {
    root,
    /** t 0..1 along the flight; 1 = landed on the desk. */
    update(t: number) {
      root.visible = t > 0;
      if (!root.visible) return;
      const e = t * t * (3 - 2 * t);
      const x = from[0] + (to[0] - from[0]) * e;
      const z = from[2] + (to[2] - from[2]) * e;
      const y = from[1] + (to[1] - from[1]) * e + Math.sin(e * Math.PI) * 0.55;
      root.position.set(x, y, z);
      // Point along the flight (a little nose-down as it lands).
      root.rotation.set(0, Math.atan2(to[0] - from[0], to[2] - from[2]), 0);
      root.rotateX(t < 1 ? -Math.cos(e * Math.PI) * 0.35 : 0);
      root.rotateZ(Math.sin(e * Math.PI * 3) * 0.25 * (1 - e));
    },
    dispose() {
      geo.dispose();
      mat.dispose();
      tagGeo.dispose();
      tagMat.dispose();
    },
  };
}
