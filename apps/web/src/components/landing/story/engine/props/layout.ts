/* Where things stand in the office (metres). Pure data, so layout.test.ts can check it. */

export const OFFICE = {
  alex: [-0.48, 0, 0] as const,
  lamp: [0.66, 1.2, -0.52] as const,
  phone: [0.28, 0.765, 0.42] as const,
  /** Where the desk lamp points: on the desk top, in front of the monitor. */
  lampAim: [0.42, 0.765, -0.14] as const,
  /** Inside the memory board's frame, just proud of its face. */
  clock: [-1.25, 1.98, -3.155] as const,
  board: [-0.4, 1.95, -3.17] as const,
  window: [1.9, 1.75, -3.17] as const,
  door: [-3.7, 0, -3.17] as const,
  emptyChair: [2.75, 0, -1.55] as const,
};

/**
 * The memory board's 4 x 3 grid (chapter 6), right of the wall clock so no card covers
 * it. Slot 0 (top left) is the "call Sam" note itself; card size 0.35 x 0.17 m.
 */
export const BOARD_SLOTS: readonly (readonly [number, number, number])[] = Array.from({ length: 12 }, (_, i) => {
  const col = i % 4;
  const row = Math.floor(i / 4);
  return [-0.72 + col * 0.41, 2.24 - row * 0.27, -3.12] as const;
});
export const BOARD_CARD_SCALE = 0.56;
