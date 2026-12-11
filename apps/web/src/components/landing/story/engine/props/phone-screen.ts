import { CanvasTexture, Mesh, MeshBasicMaterial, PlaneGeometry, SRGBColorSpace } from "three";

import type { Palette } from "../palette";

/*
 * The face of Alex's phone: what the camera dives into in chapter 5 (the portal) and what
 * buzzes in chapter 7. A canvas redrawn only when the mode changes. It shows BudByte, so
 * its lime is not gated: on this screen BudByte is already there (spec colour rule).
 */

export type PhoneMode = "off" | "say" | "nudge";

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

function bubble(
  ctx: CanvasRenderingContext2D,
  pal: Palette,
  o: { text: string; mine: boolean; y: number; mark?: string; W: number; font: number },
) {
  const { W, font } = o;
  ctx.font = `500 ${font}px ${pal.font}`;
  const max = W * 0.66;
  const lines = wrap(ctx, o.text, max);
  const lh = font * 1.3;
  const w = Math.min(max, Math.max(...lines.map((l) => ctx.measureText(l).width))) + font * 1.2;
  const h = lines.length * lh + font * 0.8;
  const x = o.mine ? W - w - W * 0.05 : W * 0.05;
  ctx.fillStyle = o.mine ? pal.primary : "#FFFFFF";
  ctx.beginPath();
  ctx.roundRect(x, o.y, w, h, font * 0.7);
  ctx.fill();
  lines.forEach((l, i) => {
    const tx = x + font * 0.6;
    const ty = o.y + font * 0.4 + lh * i + font;
    if (o.mark && l.includes(o.mark)) {
      const before = ctx.measureText(l.slice(0, l.indexOf(o.mark))).width;
      ctx.fillStyle = pal.mark;
      ctx.fillRect(tx + before - 2, ty - font * 0.85, ctx.measureText(o.mark).width + 4, font * 1.05);
    }
    ctx.fillStyle = o.mine ? "#F4F6F2" : "#17201C";
    ctx.fillText(l, tx, ty);
  });
  return o.y + h + font * 0.6;
}

/** Drawn in a 360 x 740 design space; `k` scales the backing store. */
function draw(canvas: HTMLCanvasElement, mode: PhoneMode, pal: Palette, k: number) {
  const W = canvas.width / k;
  const H = canvas.height / k;
  const ctx = canvas.getContext("2d")!;
  ctx.setTransform(k, 0, 0, k, 0, 0);
  if (mode === "off") {
    ctx.fillStyle = "#151C19";
    ctx.fillRect(0, 0, W, H);
    return;
  }
  ctx.fillStyle = "#E9EEEA";
  ctx.fillRect(0, 0, W, H);
  // Header: BudByte, in Telegram.
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, W, H * 0.11);
  ctx.fillStyle = pal.primary;
  ctx.beginPath();
  ctx.arc(W * 0.12, H * 0.055, W * 0.055, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = pal.mark;
  ctx.fillRect(W * 0.085, H * 0.05, W * 0.07, W * 0.02);
  ctx.fillStyle = "#17201C";
  ctx.font = `700 ${Math.round(W * 0.075)}px ${pal.font}`;
  ctx.fillText("BudByte", W * 0.21, H * 0.068);
  const font = Math.round(W * 0.064);
  let y = H * 0.16;
  if (mode === "say") {
    y = bubble(ctx, pal, { text: "need to call sam about the flat tomorrow", mine: true, y, W, font });
    y = bubble(ctx, pal, { text: "Got it: call Sam about the flat, tomorrow. After lunch work for you?", mark: "call Sam about the flat", mine: false, y, W, font });
    bubble(ctx, pal, { text: "ya", mine: true, y, W, font });
  } else {
    y = bubble(ctx, pal, { text: "You said you'd call Sam about the flat today. Want me to set a 10-minute timer?", mark: "call Sam about the flat", mine: false, y, W, font });
    ctx.fillStyle = "#FFFFFF";
    ctx.beginPath();
    ctx.roundRect(W * 0.05, y, W * 0.42, font * 2, font * 0.6);
    ctx.roundRect(W * 0.53, y, W * 0.42, font * 2, font * 0.6);
    ctx.fill();
    ctx.fillStyle = pal.primary;
    ctx.font = `600 ${font}px ${pal.font}`;
    ctx.fillText("Start timer", W * 0.09, y + font * 1.35);
    ctx.fillStyle = "#4E5A54";
    ctx.fillText("Later today", W * 0.57, y + font * 1.35);
  }
}

export type PhoneScreen = ReturnType<typeof createPhoneScreen>;

/** A screen sized for the office phone (0.075 x 0.15 m), lying face up on it. */
export function createPhoneScreen(pal: Palette, scale = 1) {
  const canvas = document.createElement("canvas");
  canvas.width = 360 * scale;
  canvas.height = 740 * scale;
  const tex = new CanvasTexture(canvas);
  tex.colorSpace = SRGBColorSpace;
  const geo = new PlaneGeometry(0.067, 0.138);
  // Not graded by the room's mood: a screen shows its own light (it reads even at the low
  // point, which is the point of the portal). Flat colour, no bloom: no glow.
  const mat = new MeshBasicMaterial({ map: tex, fog: false, toneMapped: false });
  const mesh = new Mesh(geo, mat);
  mesh.name = "phone-screen";
  let mode: PhoneMode | null = null;
  let palette = pal;
  return {
    mesh,
    texture: tex,
    setMode(next: PhoneMode) {
      if (next === mode) return;
      mode = next;
      draw(canvas, next, palette, scale);
      tex.needsUpdate = true;
    },
    setPalette(p: Palette) {
      palette = p;
      if (mode) draw(canvas, mode, palette, scale);
      tex.needsUpdate = true;
    },
    dispose() {
      geo.dispose();
      mat.dispose();
      tex.dispose();
    },
  };
}
