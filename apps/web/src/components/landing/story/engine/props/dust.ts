import { BufferGeometry, CanvasTexture, Float32BufferAttribute, Points, PointsMaterial, type Vector3Tuple } from "three";

/*
 * Dust motes in the desk-lamp cone (spec ch4, the quiet beat): the only thing moving.
 * Plain Points (one draw), small and pale; they drift on the idle clock, so the pause
 * control stops them too. Not graded by the world shader on purpose: they ARE the light.
 */

export type Dust = ReturnType<typeof createDust>;

export function createDust(lamp: Readonly<Vector3Tuple>, aim: Readonly<Vector3Tuple>, count: number) {
  const base = new Float32Array(count * 3);
  const pos = new Float32Array(count * 3);
  const r = (i: number, k: number) => {
    const s = Math.sin(i * 91.17 + k * 37.31) * 43758.5453;
    return s - Math.floor(s);
  };
  const drop = lamp[1] - aim[1];
  for (let i = 0; i < count; i++) {
    const h = 0.06 + r(i, 1) * (drop - 0.08); // below the shade
    const rad = Math.sqrt(r(i, 2)) * h * 0.62; // inside the cone
    const a = r(i, 3) * Math.PI * 2;
    const lean = h / drop; // the cone tilts from the shade toward the aim point
    base.set([lamp[0] + (aim[0] - lamp[0]) * lean + Math.cos(a) * rad, lamp[1] - h, lamp[2] + (aim[2] - lamp[2]) * lean + Math.sin(a) * rad], i * 3);
  }
  pos.set(base);
  const geo = new BufferGeometry();
  geo.setAttribute("position", new Float32BufferAttribute(pos, 3));

  const c = document.createElement("canvas");
  c.width = c.height = 32;
  const ctx = c.getContext("2d")!;
  const g = ctx.createRadialGradient(16, 16, 0, 16, 16, 16);
  g.addColorStop(0, "rgba(255,255,255,1)");
  g.addColorStop(0.5, "rgba(255,255,255,0.6)");
  g.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 32, 32);
  const map = new CanvasTexture(c);

  const mat = new PointsMaterial({ color: "#F6E2B4", size: 0.017, map, transparent: true, depthWrite: false, opacity: 0, fog: false });
  const points = new Points(geo, mat);
  points.name = "dust";
  points.frustumCulled = false;
  points.visible = false;
  const attr = geo.getAttribute("position") as Float32BufferAttribute;

  return {
    points,
    update(amount: number, time: number) {
      points.visible = amount > 0.01;
      if (!points.visible) return;
      mat.opacity = amount * 0.85;
      for (let i = 0; i < count; i++) {
        const k = i * 3;
        pos[k] = base[k] + Math.sin(time * 0.21 + i * 1.3) * 0.02;
        pos[k + 1] = base[k + 1] + Math.sin(time * 0.13 + i * 0.7) * 0.03;
        pos[k + 2] = base[k + 2] + Math.cos(time * 0.17 + i * 2.1) * 0.02;
      }
      attr.needsUpdate = true;
    },
    dispose() {
      geo.dispose();
      mat.dispose();
      map.dispose();
    },
  };
}
