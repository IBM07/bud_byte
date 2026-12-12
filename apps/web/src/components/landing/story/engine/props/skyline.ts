import {
  BoxGeometry,
  BufferGeometry,
  Color,
  Float32BufferAttribute,
  Group,
  Mesh,
  MeshBasicMaterial,
  PlaneGeometry,
} from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import { patchWorld } from "../materials/world-material";

/*
 * The city behind the office window: a sky backdrop plus three depth layers of plain
 * building blocks (merged, vertex colours) and a mesh of lit window quads. The shape never
 * changes; update(minutes) only retints materials and the sky gradient, so it costs a few
 * colour writes per frame. Materials go through patchWorld, so grade and fog (and the wipe)
 * treat the city like the rest of the room. Units: metres; the office back wall is z = -3.25.
 */

type Pal = { h: number; top: Color; hor: Color; far: Color; mid: Color; near: Color; lit: number };
const P = (h: number, top: string, hor: string, far: string, mid: string, near: string, lit: number): Pal => ({
  h,
  top: new Color(top),
  hor: new Color(hor),
  far: new Color(far),
  mid: new Color(mid),
  near: new Color(near),
  lit,
});

/** Hour-of-day keys; farther layers sit closer to the horizon colour (aerial perspective). */
const NIGHT = ["#0B1428", "#1E2F52", "#18243E", "#121C32", "#0E1626"] as const;
const KEYS: readonly Pal[] = [
  P(0, ...NIGHT, 1),
  P(5.5, ...NIGHT, 0.95),
  P(6.4, "#7E9CC4", "#F4CDB4", "#BDB5B2", "#929BA6", "#718090", 0.5), // dawn
  P(7.5, "#BFD3E6", "#E6EEF0", "#C9D6DE", "#AFBFC9", "#98A9B5", 0), // cool pale morning
  P(12, "#8DC1EC", "#DCEEF6", "#B8D2E0", "#9AB9CB", "#7F9FB3", 0), // bright midday
  P(16, "#9CC3E4", "#E8EEEA", "#C4D3D8", "#A4BAC6", "#88A2B2", 0),
  P(17.75, "#8FA6C8", "#FFD2A6", "#E8B79A", "#C99480", "#A8745F", 0.15), // golden hour
  // Dusk goes peach -> pale blue, never purple; night is deep navy with cream-lit windows.
  P(19, "#8FB3DA", "#F6C29E", "#C2B2A8", "#8F9AA8", "#5F6E82", 0.6),
  P(20.5, "#101C34", "#27395C", "#1B2842", "#152036", "#0F1829", 1),
  P(24, ...NIGHT, 1),
];

function mulberry32(seed: number) {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type LayerCfg = {
  z: number;
  depth: number;
  x0: number;
  x1: number;
  wMin: number;
  wMax: number;
  hMin: number;
  hMax: number;
  /** Window quad scale: far layers get bigger quads so they still read at distance. */
  scale: number;
  windows: boolean;
};

const BASE = -14; // buildings reach far below the sill: high shots look down through the window
const LIT = [new Color("#FFE9B8"), new Color("#FFE9B8"), new Color("#FFF1CF")]; // warm cream only

/** A building block: grey vertex colours (the layer tint multiplies in the material) with a darker side face. */
function block(w: number, top: number, d: number, x: number, z: number, v: number) {
  const g = new BoxGeometry(w, top - BASE, d).toNonIndexed();
  g.translate(x, BASE + (top - BASE) / 2, z);
  const n = g.getAttribute("normal");
  const col = new Float32Array(n.count * 3);
  for (let i = 0; i < n.count; i++) {
    const tone = n.getY(i) > 0.5 ? 1 : Math.abs(n.getX(i)) > 0.5 ? 0.8 : 0.94;
    col.fill(v * tone, i * 3, i * 3 + 3);
  }
  g.setAttribute("color", new Float32BufferAttribute(col, 3));
  g.deleteAttribute("uv");
  return g;
}

function buildLayer(seed: number, cfg: LayerCfg, detail: number, win: number[]) {
  const rand = mulberry32(seed);
  const parts: BufferGeometry[] = [];
  const lit = detail >= 2 ? 0.55 : 0.4;
  for (let x = cfg.x0; x < cfg.x1; ) {
    const w = cfg.wMin + rand() * (cfg.wMax - cfg.wMin);
    const top = cfg.hMin + rand() * (cfg.hMax - cfg.hMin);
    const cx = x + w / 2;
    parts.push(block(w, top, cfg.depth, cx, cfg.z, 0.86 + rand() * 0.14));
    // A setback on some roofs breaks the straight skyline.
    if (rand() < 0.4) parts.push(block(w * 0.55, top + 0.8 + rand() * 1.2, cfg.depth * 0.6, cx, cfg.z, 0.8 + rand() * 0.12));
    if (cfg.windows) {
      const s = cfg.scale;
      const front = cfg.z + cfg.depth / 2 + 0.03;
      const cols = Math.max(1, Math.floor(w / (0.85 * s)));
      for (let c = 0; c < cols; c++) {
        const qx = x + ((c + 0.5) * w) / cols;
        for (let y = -2; y < top - 0.8 * s; y += 1.05 * s) {
          if (rand() > lit) continue;
          const hw = 0.19 * s;
          const hh = 0.27 * s;
          const k = LIT[Math.floor(rand() * LIT.length)];
          for (const [dx, dy] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]] as const) win.push(qx + dx * hw, y + dy * hh, front, k.r, k.g, k.b);
        }
      }
    }
    x += w + rand() * 0.25;
  }
  const g = mergeGeometries(parts)!;
  parts.forEach((p) => p.dispose());
  return g;
}

export function createSkyline(detail: number) {
  const group = new Group();
  group.name = "skyline";

  // Every layer is transparent from the start so setVisibility can fade it without a shader
  // recompile (three bakes `transparent` into the program). Opaque layers keep depthWrite.
  const flat = (windowsOnly = false) =>
    patchWorld(new MeshBasicMaterial({ vertexColors: true, fog: false, transparent: true, depthWrite: !windowsOnly }), { key: "skyline" });

  // Sky: a tall gradient plane behind everything. Rows (top to bottom) sit at world y 40, 20, 0, -20.
  const skyGeo = new PlaneGeometry(90, 60, 1, 3);
  skyGeo.translate(0, 10, -26);
  skyGeo.setAttribute("color", new Float32BufferAttribute(new Float32Array(8 * 3), 3));
  const skyMat = flat();
  group.add(new Mesh(skyGeo, skyMat));

  const winData: number[] = [];
  const layers: { mat: MeshBasicMaterial; geo: BufferGeometry; key: "near" | "mid" | "far" }[] = [];
  const cfgs: [LayerCfg, "near" | "mid" | "far"][] = [
    [{ z: -8, depth: 3, x0: -34, x1: 24, wMin: 1.8, wMax: 3.6, hMin: 3.5, hMax: 8.5, scale: 1, windows: true }, "near"],
    [{ z: -14, depth: 4, x0: -44, x1: 34, wMin: 2.6, wMax: 5, hMin: 6, hMax: 14, scale: 1.7, windows: true }, "mid"],
    [{ z: -21, depth: 5, x0: -44, x1: 44, wMin: 3.5, wMax: 7, hMin: 9, hMax: 20, scale: 2.4, windows: detail >= 2 }, "far"],
  ];
  cfgs.forEach(([cfg, key], i) => {
    const geo = buildLayer(11 + i * 7, cfg, detail, winData);
    const mat = flat();
    layers.push({ mat, geo, key });
    group.add(new Mesh(geo, mat));
  });

  // Lit windows: one mesh of quads, faded in by the clock. Plain alpha, no additive glow.
  const winGeo = new BufferGeometry();
  const wp = new Float32Array((winData.length / 6) * 3);
  const wc = new Float32Array((winData.length / 6) * 3);
  for (let i = 0; i < winData.length / 6; i++) {
    wp.set(winData.slice(i * 6, i * 6 + 3), i * 3);
    wc.set(winData.slice(i * 6 + 3, i * 6 + 6), i * 3);
  }
  winGeo.setAttribute("position", new Float32BufferAttribute(wp, 3));
  winGeo.setAttribute("color", new Float32BufferAttribute(wc, 3));
  const winMat = flat(true);
  const fadeMats = [skyMat, winMat, ...layers.map((l) => l.mat)];
  const windows = new Mesh(winGeo, winMat);
  windows.renderOrder = 1;
  group.add(windows);

  const a = new Color();
  const b = new Color();
  const mix = (out: Color, k: "top" | "hor" | "far" | "mid" | "near", lo: Pal, hi: Pal, t: number) => out.lerpColors(lo[k], hi[k], t);
  let last = -1;
  let vis = 1;
  let lit = 0;
  const setWindows = () => {
    winMat.opacity = lit * 0.95 * vis;
    windows.visible = lit * vis > 0.02;
  };

  return {
    group,
    /**
     * 0..1: how much of the city shows. The city belongs behind the window only; the world
     * fades it out when the camera is above the back wall or outside the room (shots.ts).
     */
    setVisibility(v: number) {
      const next = Math.min(1, Math.max(0, v));
      if (Math.abs(next - vis) < 0.002) return;
      vis = next;
      group.visible = vis > 0.003;
      for (const m of fadeMats) if (m !== winMat) m.opacity = vis;
      setWindows();
    },
    /** Minutes since midnight -> sky gradient, layer tints, window glow. */
    update(minutes: number) {
      const m = ((minutes % 1440) + 1440) % 1440;
      if (Math.abs(m - last) < 0.2) return;
      last = m;
      const h = m / 60;
      let i = 1;
      while (i < KEYS.length - 1 && KEYS[i].h < h) i++;
      const lo = KEYS[i - 1];
      const hi = KEYS[i];
      const t = (h - lo.h) / (hi.h - lo.h);

      const sky = skyGeo.getAttribute("color");
      mix(a, "top", lo, hi, t);
      mix(b, "hor", lo, hi, t);
      const farTint = new Color().lerpColors(lo.far, hi.far, t);
      const rows = [a, new Color().lerpColors(a, b, 0.55), b, farTint];
      rows.forEach((c, r) => {
        sky.setXYZ(r * 2, c.r, c.g, c.b);
        sky.setXYZ(r * 2 + 1, c.r, c.g, c.b);
      });
      sky.needsUpdate = true;

      for (const l of layers) l.mat.color.lerpColors(lo[l.key], hi[l.key], t);
      lit = lo.lit + (hi.lit - lo.lit) * t;
      setWindows();
    },
    dispose() {
      skyGeo.dispose();
      skyMat.dispose();
      for (const l of layers) {
        l.geo.dispose();
        l.mat.dispose();
      }
      winGeo.dispose();
      winMat.dispose();
    },
  };
}

export type Skyline = ReturnType<typeof createSkyline>;
