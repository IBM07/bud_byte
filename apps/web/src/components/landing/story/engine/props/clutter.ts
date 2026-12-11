import {
  CanvasTexture,
  Color,
  DoubleSide,
  DynamicDrawUsage,
  InstancedMesh,
  Mesh,
  MeshBasicMaterial,
  Object3D,
  PlaneGeometry,
  SRGBColorSpace,
} from "three";

import { patchWorld } from "../materials/world-material";
import type { Palette } from "../palette";

/*
 * Chapter 3's pile-up: sticky notes (one InstancedMesh, ≤120, no physics: a deterministic
 * layout that fills in with `clutter`) and the inbox on Alex's monitor (a canvas texture
 * redrawn only when the unread count changes). Paper and alarm-red only: no lime before
 * BudByte arrives.
 */

const MAX = 120;
const NOTE = ["#EFE4B5", "#F2D6C6", "#DCE4EA", "#E9C2BA", "#E6E0CC"];

/** Monitor face (Alex's desk): the screen faces -x. */
const SCREEN = { x: 0.663, y: 1.115, z: 0, w: 0.53, h: 0.3 };
const DESK_Y = 0.766;

// Deterministic pseudo-random (layout must be identical every frame and every visit).
const rnd = (i: number, k: number) => {
  const s = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453;
  return s - Math.floor(s);
};

type Slot = { x: number; y: number; z: number; rx: number; ry: number; rz: number };

function layout(): Slot[] {
  const slots: Slot[] = [];
  // Round the monitor bezel first (the first misses are the visible ones).
  const ring: [number, number][] = [];
  for (let k = 0; k < 6; k++) ring.push([SCREEN.y + 0.15, -0.24 + k * 0.096]);
  for (let k = 0; k < 3; k++) ring.push([SCREEN.y + 0.08 - k * 0.09, -0.29], [SCREEN.y + 0.08 - k * 0.09, 0.29]);
  for (let k = 0; k < 4; k++) ring.push([SCREEN.y - 0.15, -0.19 + k * 0.125]);
  ring.forEach(([y, z], k) =>
    slots.push({ x: SCREEN.x - 0.006 - k * 0.0004, y, z, rx: 0, ry: -Math.PI / 2, rz: (rnd(k, 1) - 0.5) * 0.5 }),
  );
  // Then piles on the desk, growing in height.
  const piles: [number, number][] = [
    [0.12, -0.24],
    [0.1, 0.3],
    [0.52, -0.1],
    [0.22, -0.5],
    [0.56, 0.12],
  ];
  const heights = piles.map(() => 0);
  for (let i = slots.length; i < MAX; i++) {
    const p = i % piles.length;
    const [px, pz] = piles[p];
    heights[p]++;
    slots.push({
      x: px + (rnd(i, 2) - 0.5) * 0.06,
      y: DESK_Y + heights[p] * 0.0028,
      z: pz + (rnd(i, 3) - 0.5) * 0.06,
      rx: -Math.PI / 2,
      ry: 0,
      rz: rnd(i, 4) * Math.PI * 2,
    });
  }
  return slots;
}

/** Screen drawings stay in the 512 x 290 design space; `k` scales the backing store. */
function screenCtx(canvas: HTMLCanvasElement, k: number) {
  const ctx = canvas.getContext("2d")!;
  ctx.setTransform(k, 0, 0, k, 0, 0);
  return ctx;
}

function drawInbox(canvas: HTMLCanvasElement, count: number, pal: Palette, k: number) {
  const W = canvas.width / k;
  const H = canvas.height / k;
  const ctx = screenCtx(canvas, k);
  const calm = count <= 12;
  ctx.fillStyle = "#F4F6F2";
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#26322C";
  ctx.fillRect(0, 0, W, H * 0.16);
  ctx.fillStyle = "#F4F6F2";
  ctx.font = `600 ${Math.round(H * 0.09)}px ${pal.font}`;
  ctx.fillText("Inbox", W * 0.05, H * 0.11);
  // The count, big enough to read from over Alex's shoulder.
  ctx.fillStyle = count === 0 ? pal.primary : calm ? "#26322C" : "#B3261E";
  ctx.font = `700 ${Math.round(H * 0.3)}px ${pal.font}`;
  const label = count === 0 ? "All clear" : String(count);
  ctx.fillText(label, W * 0.05, H * 0.5);
  const bigW = ctx.measureText(label).width;
  if (count > 0) {
    ctx.font = `500 ${Math.round(H * 0.09)}px ${pal.font}`;
    ctx.fillStyle = "#4E5A54";
    ctx.fillText("unread", W * 0.08 + bigW, H * 0.5);
  }
  // Rows: grey bars, the urgent ones with a red dot.
  const rows = Math.min(5, Math.ceil(count / 6));
  for (let r = 0; r < rows; r++) {
    const y = H * (0.6 + r * 0.08);
    const urgent = !calm && r % 2 === 0;
    ctx.fillStyle = urgent ? "#B3261E" : "#9AA59E";
    ctx.beginPath();
    ctx.arc(W * 0.07, y, H * 0.018, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#C2CBC3";
    ctx.fillRect(W * 0.11, y - H * 0.015, W * (0.5 + rnd(r, 9) * 0.35), H * 0.03);
  }
}

/** Chapter 7: the PC fills in the viewing form by itself, then waits for Alex's OK. */
function drawForm(canvas: HTMLCanvasElement, fill: number, approved: boolean, pal: Palette, k: number) {
  const W = canvas.width / k;
  const H = canvas.height / k;
  const ctx = screenCtx(canvas, k);
  ctx.fillStyle = "#F4F6F2";
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#26322C";
  ctx.fillRect(0, 0, W, H * 0.13);
  ctx.fillStyle = "#F4F6F2";
  ctx.font = `600 ${Math.round(H * 0.075)}px ${pal.font}`;
  ctx.fillText("Book a viewing \u00b7 Flat 3B", W * 0.04, H * 0.09);
  const fields: [string, string][] = [
    ["Name", "Alex Morgan"],
    ["Day", "Thursday"],
    ["Time", "6:00 pm"],
  ];
  const per = 1 / fields.length;
  ctx.font = `500 ${Math.round(H * 0.07)}px ${pal.font}`;
  fields.forEach(([label, value], i) => {
    const y = H * (0.2 + i * 0.17);
    ctx.fillStyle = "#4E5A54";
    ctx.fillText(label, W * 0.05, y + H * 0.08);
    ctx.fillStyle = "#FFFFFF";
    ctx.strokeStyle = "#B9C4BC";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.roundRect(W * 0.24, y, W * 0.7, H * 0.12, 6);
    ctx.fill();
    ctx.stroke();
    const typed = Math.max(0, Math.min(1, (fill - i * per) / per));
    ctx.fillStyle = "#17201C";
    ctx.fillText(value.slice(0, Math.round(value.length * typed)), W * 0.27, y + H * 0.085);
  });
  // The send button: waits for approval, then sent.
  const by = H * 0.74;
  ctx.fillStyle = approved ? pal.primary : "#C2CBC3";
  ctx.beginPath();
  ctx.roundRect(W * 0.6, by, W * 0.34, H * 0.13, 8);
  ctx.fill();
  ctx.fillStyle = approved ? "#F4F6F2" : "#4E5A54";
  ctx.font = `600 ${Math.round(H * 0.07)}px ${pal.font}`;
  ctx.fillText(approved ? "Sent \u2713" : "Send request", W * 0.635, by + H * 0.088);
  if (fill >= 1) {
    ctx.fillStyle = approved ? "#DDE9E3" : "#F3E3B5";
    ctx.beginPath();
    ctx.roundRect(W * 0.05, by, W * 0.52, H * 0.13, 8);
    ctx.fill();
    ctx.fillStyle = "#26322C";
    ctx.font = `500 ${Math.round(H * 0.058)}px ${pal.font}`;
    ctx.fillText(approved ? "Approved from Alex's phone" : "Waiting for Alex's OK\u2026", W * 0.08, by + H * 0.083);
    if (!approved) {
      // The ghost cursor, parked by the button.
      const cx = W * 0.8;
      const cy = by + H * 0.06;
      ctx.fillStyle = "#17201C";
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx, cy + H * 0.1);
      ctx.lineTo(cx + W * 0.025, cy + H * 0.075);
      ctx.lineTo(cx + W * 0.05, cy + H * 0.075);
      ctx.closePath();
      ctx.fill();
    }
  }
}

/** Labels mirror apps/web/src/lib/tiers.ts TIERS (that module is app code; keep in step). */
const TIER_ROWS = ["Automatic", "Low risk", "Review carefully", "Blocked"] as const;
/** The tier this story's action sits in: "types for you" changes the computer. */
const STORY_TIER = 2;

/**
 * Epilogue (trust): the four risk tiers, rows revealing with t 0..1; tier 2 is lime. The
 * monitor fills the frame here, so the type is big: 36 design px (the 512 x 290 space) is
 * ~40 px at the trust shot's final resolution, and each row is just "Tier n  Name".
 */
/** The screen is a lit display: its tier-2 highlight stays lime in both themes (the dark-theme token is a dark olive, unreadable under the dark ink). */
const SCREEN_LIME = "#DDF07E";

function drawTiers(canvas: HTMLCanvasElement, t: number, pal: Palette, k: number) {
  const W = canvas.width / k;
  const H = canvas.height / k;
  const ctx = screenCtx(canvas, k);
  ctx.fillStyle = "#F4F6F2";
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#26322C";
  ctx.fillRect(0, 0, W, H * 0.14);
  ctx.fillStyle = "#F4F6F2";
  ctx.font = `600 ${Math.round(H * 0.09)}px ${pal.font}`;
  ctx.fillText("What it may do", W * 0.04, H * 0.103);
  TIER_ROWS.forEach((label, i) => {
    const show = Math.max(0, Math.min(1, (t - i * 0.2) / 0.25));
    if (show <= 0) return;
    const y = H * (0.18 + i * 0.205);
    const mine = i === STORY_TIER;
    ctx.globalAlpha = show;
    ctx.fillStyle = mine ? SCREEN_LIME : "#E3E8E1";
    ctx.beginPath();
    ctx.roundRect(W * 0.03, y, W * 0.94 * (0.4 + 0.6 * show), H * 0.18, 8);
    ctx.fill();
    ctx.fillStyle = "#17201C";
    ctx.font = `700 ${Math.round(H * 0.125)}px ${pal.font}`;
    ctx.fillText(`Tier ${i}`, W * 0.06, y + H * 0.135);
    ctx.font = `600 ${Math.round(H * 0.125)}px ${pal.font}`;
    ctx.fillText(label, W * 0.31, y + H * 0.135);
    ctx.globalAlpha = 1;
  });
}

/**
 * Epilogue (how-3): the PC asks before it acts. The filled form is summarised, a big lime
 * "Approve" button waits (the ghost cursor parked on it); once approved the card reads
 * "Sent" and the lime plane takes off.
 */
function drawApprove(canvas: HTMLCanvasElement, approved: boolean, pal: Palette, k: number) {
  const W = canvas.width / k;
  const H = canvas.height / k;
  const ctx = screenCtx(canvas, k);
  ctx.fillStyle = "#F4F6F2";
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#26322C";
  ctx.fillRect(0, 0, W, H * 0.14);
  ctx.fillStyle = "#F4F6F2";
  ctx.font = `600 ${Math.round(H * 0.09)}px ${pal.font}`;
  ctx.fillText(approved ? "Book a viewing" : "Approve?", W * 0.04, H * 0.103);
  ctx.fillStyle = "#17201C";
  ctx.font = `700 ${Math.round(H * 0.13)}px ${pal.font}`;
  ctx.fillText("Flat 3B viewing", W * 0.05, H * 0.33);
  ctx.fillStyle = "#4E5A54";
  ctx.font = `500 ${Math.round(H * 0.105)}px ${pal.font}`;
  ctx.fillText("Thursday \u00b7 6:00 pm", W * 0.05, H * 0.47);
  const by = H * 0.6;
  ctx.fillStyle = approved ? "#DDE9E3" : SCREEN_LIME;
  ctx.beginPath();
  ctx.roundRect(W * 0.05, by, W * 0.9, H * 0.28, 12);
  ctx.fill();
  ctx.fillStyle = "#17201C";
  ctx.font = `700 ${Math.round(H * 0.15)}px ${pal.font}`;
  ctx.fillText(approved ? "Sent \u2713" : "Approve", W * 0.1, by + H * 0.2);
  if (!approved) {
    const cx = W * 0.78;
    const cy = by + H * 0.12;
    ctx.fillStyle = "#17201C";
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx, cy + H * 0.14);
    ctx.lineTo(cx + W * 0.03, cy + H * 0.105);
    ctx.lineTo(cx + W * 0.065, cy + H * 0.105);
    ctx.closePath();
    ctx.fill();
  }
}

export type Clutter = ReturnType<typeof createClutter>;

/** `scale` 2 draws the monitor at twice the pixels (crisp at DPR 2). */
export function createClutter(pal: Palette, scale = 1) {
  const slots = layout();
  const geo = new PlaneGeometry(0.075, 0.075);
  const mat = patchWorld(new MeshBasicMaterial({ color: "#ffffff", side: DoubleSide, fog: false }), { key: "notes" });
  const notes = new InstancedMesh(geo, mat, MAX);
  notes.instanceMatrix.setUsage(DynamicDrawUsage);
  notes.frustumCulled = false;
  notes.name = "sticky-notes";
  const col = new Color();
  for (let i = 0; i < MAX; i++) notes.setColorAt(i, col.set(NOTE[Math.floor(rnd(i, 5) * NOTE.length)]));
  const dummy = new Object3D();

  const canvas = document.createElement("canvas");
  canvas.width = 512 * scale;
  canvas.height = 290 * scale;
  const tex = new CanvasTexture(canvas);
  tex.colorSpace = SRGBColorSpace;
  const screenGeo = new PlaneGeometry(SCREEN.w, SCREEN.h);
  const screenMat = patchWorld(new MeshBasicMaterial({ map: tex, fog: false }), { key: "screen" });
  const screen = new Mesh(screenGeo, screenMat);
  screen.position.set(SCREEN.x, SCREEN.y, SCREEN.z);
  screen.rotation.y = -Math.PI / 2;
  screen.name = "inbox";

  let shown = -1;
  let drawn = "";
  let palette = pal;

  return {
    notes,
    screen,
    texture: tex,
    /** clutter 0..1 → how many notes are stuck; count → the inbox; form/approved → ch7; ask → the epilogue's Approve? card. */
    update(clutter: number, count: number, form = 0, approved = false, tiers = 0, ask = false) {
      const n = clutter * MAX;
      const visible = Math.ceil(n);
      if (visible !== shown || n % 1 !== 0) {
        for (let i = 0; i < MAX; i++) {
          const s = slots[i];
          const pop = Math.min(1, Math.max(0, n - i)); // each note pops in over one step
          dummy.position.set(s.x, s.y, s.z);
          dummy.rotation.set(s.rx, s.ry, s.rz);
          dummy.scale.setScalar(pop < 0.01 ? 0.0001 : 0.6 + 0.4 * pop);
          dummy.updateMatrix();
          notes.setMatrixAt(i, dummy.matrix);
        }
        notes.instanceMatrix.needsUpdate = true;
        shown = visible;
      }
      const key =
        tiers > 0.02 ? `tiers:${Math.round(tiers * 24)}` : ask ? `ask:${approved}` : form > 0 ? `form:${Math.round(form * 30)}:${approved}` : `inbox:${count}`;
      if (key !== drawn) {
        if (tiers > 0.02) drawTiers(canvas, Math.round(tiers * 24) / 24, palette, scale);
        else if (ask) drawApprove(canvas, approved, palette, scale);
        else if (form > 0) drawForm(canvas, form, approved, palette, scale);
        else drawInbox(canvas, count, palette, scale);
        tex.needsUpdate = true;
        drawn = key;
      }
    },
    setPalette(p: Palette) {
      palette = p;
      drawn = "";
    },
    dispose() {
      geo.dispose();
      mat.dispose();
      screenGeo.dispose();
      screenMat.dispose();
      tex.dispose();
    },
  };
}
