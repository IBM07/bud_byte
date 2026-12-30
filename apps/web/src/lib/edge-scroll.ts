/** How close to the top or bottom of the window a held card starts scrolling the page. */
export const EDGE = 96;
const MAX_SPEED = 900; // px per second, right at the edge

/** Pixels per second to scroll for a pointer at `y` in a window `height` tall. Up is negative. */
export function edgeSpeed(y: number, height: number): number {
  const edge = Math.min(EDGE, height / 4);
  if (y < edge) return -MAX_SPEED * Math.min(1, (edge - y) / edge);
  if (y > height - edge) return MAX_SPEED * Math.min(1, (y - (height - edge)) / edge);
  return 0;
}
