/*
 * Device tier (spec §7). 0 = illustrated stills (no three.js at all), 1 = lite scene,
 * 2 = full, 3 = ultra. `scoreTier` is pure (unit-tested); `probeDevice` gathers the facts
 * in the browser. The live governor (governor.ts) corrects any wrong guess within ~2 s.
 */

export type Tier = 0 | 1 | 2 | 3;

export type DeviceFacts = {
  webgl: 0 | 1 | 2;
  /** UNMASKED_RENDERER_WEBGL (lower-cased) or "" when hidden. */
  renderer: string;
  reducedMotion: boolean;
  saveData: boolean;
  /** navigator.deviceMemory in GB, undefined when the browser hides it. */
  memoryGb?: number;
  cores?: number;
  coarsePointer: boolean;
  /** CSS px of the larger screen side x DPR. */
  screenPx: number;
  /** Explicit override from `?story=static` or `?tier=N`. */
  forced?: Tier;
};

const SOFTWARE = /swiftshader|llvmpipe|softpipe|software|basic render|microsoft basic/;
const WEAK_GPU = /mali-4|mali-t[0-7]|adreno \(tm\) [2-5]\d\d|powervr sgx|intel\(r\) (hd )?graphics (2|3|4)\d\d\d|gma/;
const STRONG_GPU = /nvidia|geforce|rtx|radeon rx|radeon pro|apple m[1-9]|apple gpu|arc a\d/;

export function scoreTier(f: DeviceFacts): Tier {
  if (f.forced !== undefined) return f.forced;
  if (f.reducedMotion || f.saveData || f.webgl < 2) return 0; // three.js needs WebGL2
  if (SOFTWARE.test(f.renderer)) return 0;
  if ((f.memoryGb !== undefined && f.memoryGb < 2) || (f.cores !== undefined && f.cores < 2)) return 0;
  if (WEAK_GPU.test(f.renderer)) return f.coarsePointer ? 0 : 1;
  if (f.coarsePointer) return 1;
  if ((f.memoryGb !== undefined && f.memoryGb < 4) || (f.cores !== undefined && f.cores < 4)) return 1;
  if (STRONG_GPU.test(f.renderer) && (f.memoryGb ?? 8) >= 8 && (f.cores ?? 8) >= 8) return 3;
  return 2;
}

export function parseForced(search: string): Tier | undefined {
  const q = new URLSearchParams(search);
  if (q.get("story") === "static") return 0;
  const t = q.get("tier");
  return t === "0" || t === "1" || t === "2" || t === "3" ? (Number(t) as Tier) : undefined;
}

/** Browser-only. The probe context is released so it doesn't count against the live-context cap. */
export function probeDevice(): DeviceFacts {
  let webgl: 0 | 1 | 2 = 0;
  let renderer = "";
  try {
    const c = document.createElement("canvas");
    let gl: WebGLRenderingContext | WebGL2RenderingContext | null = c.getContext("webgl2");
    if (gl) webgl = 2;
    else {
      gl = c.getContext("webgl");
      if (gl) webgl = 1;
    }
    if (gl) {
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      renderer = String(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)).toLowerCase();
      gl.getExtension("WEBGL_lose_context")?.loseContext();
    }
  } catch {
    webgl = 0;
  }
  const nav = navigator as Navigator & { deviceMemory?: number; connection?: { saveData?: boolean } };
  return {
    webgl,
    renderer,
    reducedMotion: matchMedia("(prefers-reduced-motion: reduce)").matches,
    saveData: nav.connection?.saveData === true,
    memoryGb: nav.deviceMemory,
    cores: nav.hardwareConcurrency,
    coarsePointer: matchMedia("(pointer: coarse)").matches,
    screenPx: Math.max(screen.width, screen.height) * devicePixelRatio,
    forced: parseForced(location.search),
  };
}
