/**
 * Page auto-scroll while dragging near the top or bottom of the window, so a to-do can
 * be carried to a column that is off screen (phones stack the board vertically).
 */
export const EDGE_SCROLL = {
  /** Height of each hot zone in px; capped at a quarter of the window on short screens. */
  zone: 96,
  /** Pixels per frame at the very edge (about 1000 px/s at 60 fps). */
  maxSpeed: 18,
  /** A drag that starts inside a zone must head this far toward its edge before it scrolls. */
  armDistance: 24,
} as const;

const zoneFor = (height: number) => Math.min(EDGE_SCROLL.zone, height / 4);

/**
 * Scroll speed in px per frame for a pointer at `clientY` in a window `height` tall:
 * negative scrolls up, positive scrolls down, 0 outside the hot zones. Eases in, so
 * brushing the zone barely moves the page and the edge itself is fastest.
 */
export function edgeScrollSpeed(clientY: number, height: number): number {
  const zone = zoneFor(height);
  const intoTop = zone - clientY;
  const intoBottom = clientY - (height - zone);
  const depth = Math.max(intoTop, intoBottom);
  if (depth <= 0) return 0;
  const t = Math.min(depth / zone, 1);
  const speed = EDGE_SCROLL.maxSpeed * t * t;
  return intoTop > 0 ? -speed : speed;
}

/**
 * Whole pixels to scroll this frame, plus the fraction to carry into the next one.
 * Browsers may round sub-pixel scrolls away, so slow speeds would never move without it.
 */
export function scrollStep(carry: number, speed: number): { step: number; carry: number } {
  const total = carry + speed;
  const step = Math.trunc(total);
  return { step, carry: total - step };
}

/**
 * Whether a drag that started at `startY` may auto-scroll with the pointer at `clientY`.
 * A grip can sit inside a hot zone already (under the sticky header, above the bottom
 * bar); its drag only scrolls once it leaves that zone or heads further toward the edge.
 */
export function edgeScrollArmed(startY: number, clientY: number, height: number): boolean {
  const zone = zoneFor(height);
  const startTop = startY < zone;
  const startBottom = startY > height - zone;
  if (!startTop && !startBottom) return true;
  if (edgeScrollSpeed(clientY, height) === 0) return true;
  if (startTop) return clientY > height - zone || startY - clientY >= EDGE_SCROLL.armDistance;
  return clientY < zone || clientY - startY >= EDGE_SCROLL.armDistance;
}
