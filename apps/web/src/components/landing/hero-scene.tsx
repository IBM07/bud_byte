"use client";

import { useEffect, useRef } from "react";
import {
  CanvasTexture,
  Mesh,
  MeshBasicMaterial,
  PerspectiveCamera,
  PlaneGeometry,
  SRGBColorSpace,
  Scene,
  WebGLRenderer,
} from "three";

import { SCRAPS, type Scrap } from "./scraps";

/*
 * Hero 3D field, plain three.js (named imports, so the bundle is tree-shaken; React Three
 * Fiber pulled in all of three plus a reconciler and blocked the main thread for ~400 ms).
 * Loaded lazily (next/dynamic, ssr:false) only on desktop (>= 1024px) with motion allowed,
 * WebGL available and Save-Data off; the HTML poster in hero-field.tsx shows until the
 * first frame. Budget: unlit planes, canvas textures built one per frame, no
 * post-processing, DPR <= 1.75, and the render loop stops entirely while the hero is off
 * screen or the tab is hidden.
 */

type Palette = { paper: string; ink: string; mark: string; shadow: string; font: string };

const TEX_W = 640;
const PAD = 44; // room for the soft shadow inside the texture
const SCRAP_W = 1.9; // world units

function readPalette(): Palette {
  const css = getComputedStyle(document.documentElement);
  const dark = document.documentElement.classList.contains("dark");
  return {
    paper: css.getPropertyValue("--paper").trim() || "#fffef8",
    ink: css.getPropertyValue("--paper-ink").trim() || "#23302a",
    mark: css.getPropertyValue("--highlight").trim() || "#ddf07e",
    shadow: dark ? "rgba(0,0,0,0.55)" : "rgba(16,40,32,0.22)",
    font: getComputedStyle(document.body).fontFamily,
  };
}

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

/** Draws one scrap (paper, shadow, text, optional highlighter at `markP` 0..1). Returns its height. */
function drawScrap(canvas: HTMLCanvasElement, text: string, pal: Palette, markP: number) {
  const ctx = canvas.getContext("2d")!;
  const fontPx = 50;
  ctx.font = `500 ${fontPx}px ${pal.font}`;
  const inner = TEX_W - PAD * 2 - 64;
  const lines = wrap(ctx, text, inner);
  const lineH = fontPx * 1.3;
  const paperH = 56 + lines.length * lineH + 40;
  const h = paperH + PAD * 2;
  if (canvas.height !== h) canvas.height = h;
  canvas.width = TEX_W; // also clears

  ctx.save();
  ctx.shadowColor = pal.shadow;
  ctx.shadowBlur = 30;
  ctx.shadowOffsetY = 14;
  ctx.fillStyle = pal.paper;
  ctx.beginPath();
  ctx.roundRect(PAD, PAD, TEX_W - PAD * 2, paperH, 14);
  ctx.fill();
  ctx.restore();

  ctx.font = `500 ${fontPx}px ${pal.font}`;
  ctx.textBaseline = "alphabetic";
  lines.forEach((l, i) => {
    const x = PAD + 32;
    const y = PAD + 56 + i * lineH + fontPx * 0.72;
    const fill = markP * lines.length - i;
    if (fill > 0) {
      const w = ctx.measureText(l).width + 16;
      ctx.fillStyle = pal.mark;
      ctx.beginPath();
      ctx.roundRect(x - 8, y - fontPx * 0.78, w * Math.min(1, fill), fontPx * 1.0, 8);
      ctx.fill();
    }
    ctx.fillStyle = pal.ink;
    ctx.fillText(l, x, y);
  });
  return h;
}

const easeOutExpo = (x: number) => (x >= 1 ? 1 : 1 - Math.pow(2, -10 * x));

type Item = {
  scrap: Scrap;
  index: number;
  mesh: Mesh;
  canvas: HTMLCanvasElement;
  tex: CanvasTexture;
  born: number;
  marked: boolean;
};

/** Imperative scene: created once per mount, fed palette changes, disposed on unmount. */
function createField(host: HTMLDivElement, onFirstFrame: () => void) {
  const renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
  renderer.domElement.style.cssText = "display:block;width:100%;height:100%";
  host.appendChild(renderer.domElement);

  const scene = new Scene();
  const camera = new PerspectiveCamera(35, 1, 0.1, 100);
  camera.position.set(0, 0, 10);
  const plane = new PlaneGeometry(1, 1);
  // Far scraps first, so the field fills in from the back.
  const queue = SCRAPS.map((scrap, index) => ({ scrap, index })).sort((a, b) => a.scrap.p[2] - b.scrap.p[2]);
  const items: Item[] = [];
  let pal: Palette | null = null;
  let layout = { xScale: 1, xShift: 0 };
  const pointer = { x: 0, y: 0 };
  let raf = 0;
  let visible = true;
  let told = false;
  const t0 = performance.now();

  const resize = () => {
    const w = host.clientWidth;
    const h = Math.max(1, host.clientHeight);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    // Narrower than 16:9: tighten the field a little and slide it right, away from the
    // headline, instead of squeezing scraps into the copy.
    const xScale = Math.max(0.65, Math.min(1, camera.aspect / 1.78));
    layout = { xScale, xShift: (1 - xScale) * 3.2 };
  };

  const buildOne = (now: number) => {
    if (!pal) return;
    const next = queue.shift();
    if (!next) return;
    const canvas = document.createElement("canvas");
    const h = drawScrap(canvas, next.scrap.text, pal, 0);
    const tex = new CanvasTexture(canvas);
    tex.colorSpace = SRGBColorSpace;
    tex.anisotropy = 4;
    const mesh = new Mesh(plane, new MeshBasicMaterial({ map: tex, transparent: true, opacity: 0, depthWrite: false }));
    mesh.scale.set(SCRAP_W, (h / TEX_W) * SCRAP_W, 1);
    scene.add(mesh);
    items.push({ ...next, mesh, canvas, tex, born: now, marked: false });
  };

  const frame = (nowMs: number) => {
    raf = 0;
    if (!visible || document.hidden) return;
    const now = (nowMs - t0) / 1000;
    if (queue.length) buildOne(now); // one texture per frame keeps every frame short
    const scroll = Math.min(1, window.scrollY / window.innerHeight);

    for (const it of items) {
      const { scrap, index, mesh } = it;
      const intro = easeOutExpo(Math.max(0, Math.min(1, (now - it.born - 0.05) / 1.3)));
      const x = scrap.p[0] * layout.xScale + layout.xShift;
      const [, y, z] = scrap.p;
      const bob = Math.sin(now * 0.55 + index * 1.7) * 0.07;
      if (scrap.hero) {
        // The caught promise comes forward as the visitor scrolls into the story.
        mesh.position.set(x - scroll * 1.2, y + bob + scroll * 0.6, z - (1 - intro) * 6 + scroll * 3.2);
      } else {
        mesh.position.set(x, y + bob + scroll * 1.4, z - (1 - intro) * 6 - scroll * 3);
      }
      mesh.rotation.z = scrap.rz + Math.sin(now * 0.35 + index) * 0.035;
      mesh.rotation.y = Math.sin(now * 0.3 + index * 2.1) * 0.08;
      (mesh.material as MeshBasicMaterial).opacity = intro * (scrap.hero ? 1 : 1 - scroll * 0.9);

      // Highlighter swipe on the hero scrap, once, shortly after it arrives.
      if (scrap.hero && !it.marked && pal) {
        const p = Math.max(0, Math.min(1, (now - it.born - 0.9) / 0.42));
        if (p > 0) {
          drawScrap(it.canvas, scrap.text, pal, easeOutExpo(p));
          it.tex.needsUpdate = true;
          if (p >= 1) it.marked = true;
        }
      }
    }

    camera.position.x += (pointer.x * 0.55 - camera.position.x) * 0.04;
    camera.position.y += (pointer.y * 0.35 - camera.position.y) * 0.04;
    camera.lookAt(0.6, 0, 0);
    renderer.render(scene, camera);
    if (!told && items.length) {
      told = true;
      onFirstFrame();
    }
    raf = requestAnimationFrame(frame);
  };
  const start = () => {
    if (!raf && visible && !document.hidden) raf = requestAnimationFrame(frame);
  };

  const onPointer = (e: PointerEvent) => {
    pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
    pointer.y = -((e.clientY / window.innerHeight) * 2 - 1);
  };
  const ro = new ResizeObserver(resize);
  ro.observe(host);
  const io = new IntersectionObserver(
    ([e]) => {
      visible = e.isIntersecting;
      start();
    },
    { rootMargin: "100px" },
  );
  io.observe(host);
  window.addEventListener("pointermove", onPointer, { passive: true });
  document.addEventListener("visibilitychange", start);
  resize();

  return {
    setPalette(next: Palette) {
      pal = next;
      for (const it of items) {
        drawScrap(it.canvas, it.scrap.text, next, it.marked ? 1 : 0);
        it.tex.needsUpdate = true;
      }
      start();
    },
    dispose() {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      window.removeEventListener("pointermove", onPointer);
      document.removeEventListener("visibilitychange", start);
      for (const it of items) {
        it.tex.dispose();
        (it.mesh.material as MeshBasicMaterial).dispose();
      }
      plane.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    },
  };
}

export default function HeroScene({ theme, onReady }: { theme: string | undefined; onReady: () => void }) {
  const host = useRef<HTMLDivElement>(null);
  const field = useRef<ReturnType<typeof createField> | null>(null);
  const readyRef = useRef(onReady);
  useEffect(() => {
    readyRef.current = onReady;
  }, [onReady]);

  useEffect(() => {
    if (!host.current) return;
    const f = createField(host.current, () => readyRef.current());
    field.current = f;
    return () => {
      f.dispose();
      field.current = null;
    };
  }, []);

  useEffect(() => {
    let alive = true;
    // Wait for the web font so the scraps use Atkinson, then read colours for this theme.
    document.fonts.ready.then(() => requestAnimationFrame(() => alive && field.current?.setPalette(readPalette())));
    return () => {
      alive = false;
    };
  }, [theme]);

  return <div ref={host} className="absolute inset-0" />;
}
