import { CanvasTexture, DynamicDrawUsage, InstancedMesh, MeshBasicMaterial, Object3D, PlaneGeometry, SRGBColorSpace } from "three";

import { patchWorld } from "../materials/world-material";
import type { Palette } from "../palette";

/*
 * Done ticks on the memory board (chapter 8): one InstancedMesh of lime discs with an ink
 * check, popped in with a bouncy overshoot (celebration is the one place MASTER allows a
 * spring). Lime is BudByte's, so the world shader gates it like every other lime mark.
 */

function draw(canvas: HTMLCanvasElement, pal: Palette) {
  const s = canvas.width; // everything below is relative to it, so any size is crisp
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, s, s);
  ctx.fillStyle = pal.mark;
  ctx.beginPath();
  ctx.arc(s / 2, s / 2, s * 0.46, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = pal.ink;
  ctx.lineWidth = s * 0.11;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.beginPath();
  ctx.moveTo(s * 0.29, s * 0.52);
  ctx.lineTo(s * 0.44, s * 0.67);
  ctx.lineTo(s * 0.72, s * 0.36);
  ctx.stroke();
}

/** Back-out easing with overshoot: 0 → ~1.1 → 1. */
export const bounce = (t: number) => {
  if (t <= 0) return 0;
  if (t >= 1) return 1;
  const c = 2.2;
  const u = t - 1;
  return 1 + (c + 1) * u * u * u + c * u * u;
};

export type Ticks = ReturnType<typeof createTicks>;

export function createTicks(count: number, pal: Palette, size = 128) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  draw(canvas, pal);
  const tex = new CanvasTexture(canvas);
  tex.colorSpace = SRGBColorSpace;
  const geo = new PlaneGeometry(0.075, 0.075);
  const mat = patchWorld(new MeshBasicMaterial({ map: tex, alphaTest: 0.5, fog: false }), { key: "tick", limeGate: true });
  const mesh = new InstancedMesh(geo, mat, count);
  mesh.instanceMatrix.setUsage(DynamicDrawUsage);
  mesh.frustumCulled = false;
  mesh.name = "ticks";
  const dummy = new Object3D();
  return {
    mesh,
    texture: tex,
    /** amount 0..1 per instance (call once per frame with all of them). */
    update(at: (i: number) => [x: number, y: number, z: number], amount: (i: number) => number) {
      for (let i = 0; i < count; i++) {
        const a = bounce(amount(i));
        const [x, y, z] = at(i);
        dummy.position.set(x, y, z);
        dummy.rotation.set(0, 0, (1 - Math.min(1, a)) * -0.6);
        dummy.scale.setScalar(a < 0.01 ? 0.0001 : a);
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);
      }
      mesh.instanceMatrix.needsUpdate = true;
    },
    redraw(p: Palette) {
      draw(canvas, p);
      tex.needsUpdate = true;
    },
    dispose() {
      geo.dispose();
      mat.dispose();
      tex.dispose();
    },
  };
}
