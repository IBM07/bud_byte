import {
  CanvasTexture,
  DynamicDrawUsage,
  Float32BufferAttribute,
  InstancedBufferAttribute,
  InstancedMesh,
  LinearMipmapLinearFilter,
  MeshBasicMaterial,
  Object3D,
  PlaneGeometry,
  SRGBColorSpace,
} from "three";

import { patchWorld } from "../materials/world-material";
import type { Palette } from "../palette";

/*
 * Thought scraps: one InstancedMesh, one text atlas (4 x 8 cells of 2:1 paper notes,
 * drawn once on a canvas; ported from the hero's drawScrap). Per instance: which cell,
 * and a dissolve amount that tears the note into 8 paper scraps that tumble away ("pop",
 * spec ch2) and fold back together (ch6). The note is 4 x 2 loose quads (a non-indexed plane),
 * so each scrap moves on its own in the vertex shader; ragged torn edges with a faint pencil
 * line are cut in the fragment shader. Scraps are ~15 cm: they read as paper, not pixel noise.
 * Cut-out with alphaTest, so no sorting and no transparency overdraw.
 */

const COLS = 4;
const ROWS = 8;
export const CELLS = COLS * ROWS;

function wrap(ctx: CanvasRenderingContext2D, text: string, max: number) {
  const words = text.split(" ");
  const lines: string[] = [];
  let line = "";
  for (const w of words) {
    const next = line ? `${line} ${w}` : w;
    if (ctx.measureText(next).width > max && line) {
      lines.push(line);
      line = w;
    } else line = next;
  }
  if (line) lines.push(line);
  return lines;
}

/** Draws every note into the atlas. `marked` cells get the highlighter behind their text. */
export function drawAtlas(canvas: HTMLCanvasElement, texts: string[], pal: Palette, marked: Set<number>) {
  const size = canvas.width;
  const cw = size / COLS;
  const ch = size / ROWS;
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, size, size);
  const fontPx = Math.round(ch * 0.2);
  for (let i = 0; i < CELLS; i++) {
    const text = texts[i % texts.length];
    const x0 = (i % COLS) * cw;
    const y0 = Math.floor(i / COLS) * ch;
    const pad = cw * 0.03;
    ctx.fillStyle = pal.paper;
    ctx.beginPath();
    ctx.roundRect(x0 + pad, y0 + pad, cw - pad * 2, ch - pad * 2, cw * 0.035);
    ctx.fill();
    ctx.font = `500 ${fontPx}px ${pal.font}`;
    const lines = wrap(ctx, text, cw - pad * 2 - cw * 0.14).slice(0, 3);
    const lineH = fontPx * 1.28;
    const top = y0 + (ch - lines.length * lineH) / 2 + fontPx * 0.8;
    lines.forEach((l, li) => {
      const tx = x0 + pad + cw * 0.07;
      const ty = top + li * lineH;
      if (marked.has(i)) {
        ctx.fillStyle = pal.mark;
        ctx.beginPath();
        ctx.roundRect(tx - fontPx * 0.15, ty - fontPx * 0.8, ctx.measureText(l).width + fontPx * 0.3, fontPx * 1.02, fontPx * 0.15);
        ctx.fill();
      }
      ctx.fillStyle = pal.ink;
      ctx.fillText(l, tx, ty);
    });
  }
}

export type Thoughts = ReturnType<typeof createThoughts>;

export function createThoughts(count: number, atlasSize: number) {
  const PW = 0.62;
  const PH = 0.31;
  const geo = new PlaneGeometry(PW, PH, 4, 2).toNonIndexed();
  {
    // Per vertex: the centre of the scrap (cell) it belongs to, and the cell id.
    const pos = geo.getAttribute("position");
    const centre = new Float32Array(pos.count * 3);
    for (let t = 0; t < pos.count; t += 3) {
      const cx = (pos.getX(t) + pos.getX(t + 1) + pos.getX(t + 2)) / 3;
      const cy = (pos.getY(t) + pos.getY(t + 1) + pos.getY(t + 2)) / 3;
      const ix = Math.floor((cx + PW / 2) / (PW / 4));
      const iy = Math.floor((cy + PH / 2) / (PH / 2));
      for (let k = 0; k < 3; k++) centre.set([-PW / 2 + (ix + 0.5) * (PW / 4), -PH / 2 + (iy + 0.5) * (PH / 2), ix + iy * 4], (t + k) * 3);
    }
    geo.setAttribute("aPiece", new Float32BufferAttribute(centre, 3));
  }
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = atlasSize;
  const tex = new CanvasTexture(canvas);
  tex.colorSpace = SRGBColorSpace;
  // Mipmapped so the notes stay clean when they shrink on screen; anisotropy is set by the world.
  tex.minFilter = LinearMipmapLinearFilter;

  const cell = new Float32Array(count * 4);
  const fade = new Float32Array(count);
  for (let i = 0; i < count; i++) {
    const c = i % CELLS;
    cell.set([(c % COLS) / COLS, 1 - (Math.floor(c / COLS) + 1) / ROWS, 1 / COLS, 1 / ROWS], i * 4);
  }
  const aCell = new InstancedBufferAttribute(cell, 4);
  const aFade = new InstancedBufferAttribute(fade, 1);
  aFade.setUsage(DynamicDrawUsage);
  geo.setAttribute("aCell", aCell);
  geo.setAttribute("aFade", aFade);

  const mat = patchWorld(new MeshBasicMaterial({ map: tex, alphaTest: 0.5, fog: false }), {
    key: "thought",
    limeGate: true,
    vertexHead: /* glsl */ `
      attribute vec4 aCell; attribute float aFade; attribute vec3 aPiece;
      varying float vFade; varying vec2 vLocal; varying vec2 vCell;
      float tHash(float n) { return fract(sin(n * 127.1 + 31.7) * 43758.5453); }`,
    vertexTransform: /* glsl */ `
      vMapUv = aCell.xy + vMapUv * aCell.zw; vFade = aFade; vLocal = uv;
      vCell = (transformed.xy - aPiece.xy) / vec2(${PW / 4}, ${PH / 2}) + 0.5;
      if (aFade > 0.0) {
        float h1 = tHash(aPiece.z), h2 = tHash(aPiece.z + 7.0), h3 = tHash(aPiece.z + 13.0);
        // Each scrap starts a little later than its neighbour, then flutters up and away.
        float pd = clamp((aFade - h1 * 0.3) / 0.7, 0.0, 1.0);
        pd = pd * pd * (3.0 - 2.0 * pd);
        vec3 local = vec3(transformed.xy - aPiece.xy, 0.0);
        float rz = (h3 - 0.5) * 7.0 * pd;
        float rx = (h1 - 0.5) * 6.0 * pd;
        local.xy = mat2(cos(rz), sin(rz), -sin(rz), cos(rz)) * local.xy;
        local.yz = mat2(cos(rx), sin(rx), -sin(rx), cos(rx)) * local.yz;
        local *= 1.0 - smoothstep(0.8, 1.0, pd);
        vec3 drift = vec3((h2 - 0.5) * 1.4, 0.15 + h3 * 0.9, (h1 - 0.3) * 0.5) * pd;
        transformed = vec3(aPiece.xy, 0.0) + local + drift;
      }`,
    fragHead: "varying float vFade; varying vec2 vLocal; varying vec2 vCell;",
    fragBeforeWorld: `
      if (vFade > 0.0) {
        // Torn edge: a ragged cut around every scrap, with a faint pencil line along it.
        vec2 bd = min(vCell, 1.0 - vCell);
        float edge = min(bd.x, bd.y);
        float rag = (bbNoise(vLocal * vec2(34.0, 17.0)) * 0.7 + 0.3) * 0.1 * smoothstep(0.0, 0.12, vFade);
        if (edge < rag) discard;
        gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(0.42), 0.3 * step(edge, rag + 0.022));
      }`,
  });

  const mesh = new InstancedMesh(geo, mat, count);
  mesh.instanceMatrix.setUsage(DynamicDrawUsage);
  mesh.frustumCulled = false;
  mesh.name = "thoughts";
  const dummy = new Object3D();

  return {
    mesh,
    canvas,
    texture: tex,
    redraw(texts: string[], pal: Palette, marked: Set<number>) {
      drawAtlas(canvas, texts, pal, marked);
      tex.needsUpdate = true;
    },
    /** Sets one instance (call `commit` once per frame after updates). */
    set(i: number, x: number, y: number, z: number, rx: number, ry: number, rz: number, scale: number, dissolve: number) {
      dummy.position.set(x, y, z);
      dummy.rotation.set(rx, ry, rz);
      dummy.scale.setScalar(scale);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
      fade[i] = dissolve;
    },
    commit() {
      mesh.instanceMatrix.needsUpdate = true;
      aFade.needsUpdate = true;
    },
    dispose() {
      geo.dispose();
      mat.dispose();
      tex.dispose();
    },
  };
}
