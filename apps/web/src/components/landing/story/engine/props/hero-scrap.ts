import { CanvasTexture, DoubleSide, Mesh, MeshBasicMaterial, PlaneGeometry, SRGBColorSpace } from "three";

import { patchWorld } from "../materials/world-material";
import type { Palette } from "../palette";

/*
 * The "call Sam" note, the one thought the story follows (spec ch1, ch3, ch4, ch5).
 * One mesh, one small canvas with two cells: a speech bubble (what Alex says out loud)
 * and the paper scrap it folds into. A vertex morph crumples the paper into a ball
 * (ch3 → ch4) and smooths it out again (ch5). The highlighter behind "call Sam" is gated
 * by the world shader, so it stays grey until BudByte arrives.
 */

export const BUBBLE_TEXT = "Must call Sam about the flat today.";
export const SCRAP_TEXT = "call Sam about the flat";

function wrap(ctx: CanvasRenderingContext2D, text: string, max: number) {
  const lines: string[] = [];
  let line = "";
  for (const w of text.split(" ")) {
    const next = line ? `${line} ${w}` : w;
    if (ctx.measureText(next).width > max && line) {
      lines.push(line);
      line = w;
    } else line = next;
  }
  if (line) lines.push(line);
  return lines;
}

/** `k` is the backing-store scale: the drawing stays in the 1024 x 1024 design space. */
function draw(canvas: HTMLCanvasElement, pal: Palette, k: number) {
  const W = canvas.width / k;
  const H = canvas.height / k / 2;
  const ctx = canvas.getContext("2d")!;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.setTransform(k, 0, 0, k, 0, 0);

  // Top cell: the speech bubble, tail pointing down-left toward Alex's mouth.
  const bx = W * 0.04;
  const by = H * 0.06;
  const bw = W * 0.92;
  const bh = H * 0.7;
  ctx.fillStyle = pal.paper;
  ctx.strokeStyle = pal.ink;
  ctx.lineWidth = W * 0.008;
  ctx.beginPath();
  ctx.roundRect(bx, by, bw, bh, H * 0.2);
  ctx.moveTo(bx + bw * 0.16, by + bh - 2);
  ctx.lineTo(bx + bw * 0.08, H * 0.97);
  ctx.lineTo(bx + bw * 0.3, by + bh - 2);
  ctx.fill();
  ctx.stroke();
  // Cover the seam between the tail and the body.
  ctx.fillRect(bx + bw * 0.16 + ctx.lineWidth, by + bh - ctx.lineWidth * 1.5, bw * 0.13, ctx.lineWidth * 2);
  const fontPx = Math.round(H * 0.145);
  ctx.font = `600 ${fontPx}px ${pal.font}`;
  ctx.fillStyle = pal.ink;
  const lines = wrap(ctx, BUBBLE_TEXT, bw * 0.86).slice(0, 2);
  const lh = fontPx * 1.25;
  lines.forEach((l, i) => ctx.fillText(l, bx + bw * 0.08, by + bh / 2 - ((lines.length - 1) * lh) / 2 + fontPx * 0.36 + i * lh));

  // Bottom cell: the scrap note, slightly torn, "call Sam" marked.
  const y0 = H;
  ctx.fillStyle = pal.paper;
  ctx.beginPath();
  ctx.moveTo(W * 0.03, y0 + H * 0.08);
  for (let i = 0; i <= 12; i++) ctx.lineTo(W * (0.03 + (0.94 * i) / 12), y0 + H * (0.06 + (i % 2) * 0.03));
  ctx.lineTo(W * 0.97, y0 + H * 0.94);
  ctx.lineTo(W * 0.03, y0 + H * 0.94);
  ctx.closePath();
  ctx.fill();
  const f2 = Math.round(H * 0.2);
  ctx.font = `500 ${f2}px ${pal.font}`;
  const tx = W * 0.09;
  const ty = y0 + H * 0.56;
  const markW = ctx.measureText("call Sam").width;
  ctx.fillStyle = pal.mark;
  ctx.beginPath();
  ctx.roundRect(tx - f2 * 0.15, ty - f2 * 0.8, markW + f2 * 0.3, f2 * 1.02, f2 * 0.15);
  ctx.fill();
  ctx.fillStyle = pal.ink;
  ctx.fillText(SCRAP_TEXT, tx, ty);
}

export type HeroScrap = ReturnType<typeof createHeroScrap>;

/** `scale` 2 draws the text at twice the pixels (crisp at DPR 2). */
export function createHeroScrap(pal: Palette, scale = 1) {
  const geo = new PlaneGeometry(0.6, 0.3, 18, 9);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 1024 * scale;
  draw(canvas, pal, scale);
  const tex = new CanvasTexture(canvas);
  tex.colorSpace = SRGBColorSpace;

  const uCell = { value: 0 };
  const uCrumple = { value: 0 };
  const uFold = { value: 0 };
  const mat = patchWorld(new MeshBasicMaterial({ map: tex, alphaTest: 0.5, side: DoubleSide, fog: false }), {
    key: "hero-scrap",
    limeGate: true,
    uniforms: { uCell, uCrumple, uFold },
    vertexHead: /* glsl */ `
      uniform float uCell, uCrumple, uFold;
      float bbH(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }`,
    vertexTransform: /* glsl */ `
      vMapUv = vec2(vMapUv.x, vMapUv.y * 0.5 + (1.0 - uCell) * 0.5);
      // Fold: the sheet closes like a card along its middle row.
      transformed.y *= 1.0 - uFold;
      transformed.z += sin(uv.y * 3.14159) * uFold * 0.06;
      // Crumple: wrap the sheet onto a lumpy ball (and back).
      vec2 q = uv * 2.0 - 1.0;
      float th = q.x * 3.14159;
      float ph = q.y * 1.4;
      vec3 ball = vec3(sin(th) * cos(ph), sin(ph), cos(th) * cos(ph)) * 0.075;
      ball += (vec3(bbH(uv * 17.0), bbH(uv * 23.0 + 1.0), bbH(uv * 31.0 + 2.0)) - 0.5) * 0.04;
      transformed = mix(transformed, ball, uCrumple);`,
  });
  const mesh = new Mesh(geo, mat);
  mesh.name = "hero-scrap";
  mesh.frustumCulled = false;

  return {
    mesh,
    texture: tex,
    uniforms: { uCell, uCrumple, uFold },
    redraw(p: Palette) {
      draw(canvas, p, scale);
      tex.needsUpdate = true;
    },
    dispose() {
      geo.dispose();
      mat.dispose();
      tex.dispose();
    },
  };
}
