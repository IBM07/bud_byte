import { CanvasTexture, Color, Mesh, MeshBasicMaterial, PlaneGeometry, SRGBColorSpace } from "three";

import { patchWorld } from "../materials/world-material";

/*
 * Soft contact shadows: blurred ellipses under things that touch the floor or desk. One
 * shared 128px radial texture drawn on a canvas (no download), one plane per blob. They
 * ground the scene far more than their cost. With the real sun shadow on they stay as faint
 * contact darkening (`setStrength`); without it they are the only shadows.
 */

let tex: CanvasTexture | null = null;
function blobTexture() {
  if (tex) return tex;
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const ctx = c.getContext("2d")!;
  const g = ctx.createRadialGradient(64, 64, 4, 64, 64, 64);
  // Pine-tinted ink (MASTER: shadows are pine-tinted), alpha carries the falloff.
  g.addColorStop(0, "rgba(16,40,32,0.55)");
  g.addColorStop(0.55, "rgba(16,40,32,0.22)");
  g.addColorStop(1, "rgba(16,40,32,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  tex = new CanvasTexture(c);
  tex.colorSpace = SRGBColorSpace;
  return tex;
}

export function createShadows(spots: { x: number; y: number; z: number; w: number; d: number; strength?: number }[]) {
  const geo = new PlaneGeometry(1, 1).rotateX(-Math.PI / 2);
  const mats: MeshBasicMaterial[] = [];
  const base: number[] = [];
  const meshes = spots.map((s) => {
    const mat = patchWorld(
      new MeshBasicMaterial({ color: new Color("#ffffff"), map: blobTexture(), transparent: true, depthWrite: false, opacity: s.strength ?? 0.8, fog: false }),
      { key: "shadow" },
    );
    mats.push(mat);
    base.push(s.strength ?? 0.8);
    const m = new Mesh(geo, mat);
    m.position.set(s.x, s.y + 0.004, s.z);
    m.scale.set(s.w, 1, s.d);
    m.renderOrder = -1;
    return m;
  });
  return {
    meshes,
    /** Scales every blob's opacity (1 = authored strength). */
    setStrength(k: number) {
      mats.forEach((m, i) => (m.opacity = base[i] * k));
    },
    dispose() {
      geo.dispose();
      mats.forEach((m) => m.dispose());
    },
  };
}
