/**
 * Runs `fn` once the page has loaded and the browser is idle (at most `maxWait` ms after
 * load), or earlier on the visitor's first scroll / pointer / key / touch. Keeps non-critical
 * start-up work (scroll triggers, the WebGL probe) out of first paint, hydration and the
 * total blocking time. Returns a cancel function.
 */
const EVENTS = [
  "wheel",
  "scroll",
  "pointerdown",
  "keydown",
  "touchstart",
] as const;

export function whenSettled(fn: () => void, maxWait = 1200): () => void {
  let done = false;
  let idle: number | undefined;
  const ric =
    window.requestIdleCallback ??
    ((cb: () => void) => window.setTimeout(cb, 200));
  const cic = window.cancelIdleCallback ?? window.clearTimeout;
  const cleanup = () => {
    window.removeEventListener("load", arm);
    for (const e of EVENTS) window.removeEventListener(e, run);
    if (idle !== undefined) cic(idle);
  };
  function run() {
    if (done) return;
    done = true;
    cleanup();
    fn();
  }
  function arm() {
    idle = ric(run, { timeout: maxWait });
  }
  for (const e of EVENTS) window.addEventListener(e, run, { passive: true });
  if (document.readyState === "complete") arm();
  else window.addEventListener("load", arm, { once: true });
  return () => {
    done = true;
    cleanup();
  };
}
