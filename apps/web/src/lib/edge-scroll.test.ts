import { describe, expect, it } from "vitest";

import { EDGE_SCROLL, edgeScrollArmed, edgeScrollSpeed, scrollStep } from "./edge-scroll";

const H = 800;
const { zone, maxSpeed } = EDGE_SCROLL;

describe("edgeScrollSpeed", () => {
  it("is still in the middle of the screen", () => {
    expect(edgeScrollSpeed(H / 2, H)).toBe(0);
    expect(edgeScrollSpeed(zone, H)).toBe(0);
    expect(edgeScrollSpeed(H - zone, H)).toBe(0);
  });

  it("scrolls up near the top and down near the bottom", () => {
    expect(edgeScrollSpeed(zone / 2, H)).toBeLessThan(0);
    expect(edgeScrollSpeed(H - zone / 2, H)).toBeGreaterThan(0);
  });

  it("speeds up toward the edge, up to the cap", () => {
    expect(edgeScrollSpeed(H - 10, H)).toBeGreaterThan(edgeScrollSpeed(H - zone / 2, H));
    expect(edgeScrollSpeed(H, H)).toBe(maxSpeed);
    expect(edgeScrollSpeed(0, H)).toBe(-maxSpeed);
    // A pointer dragged past the window edge doesn't exceed the cap.
    expect(edgeScrollSpeed(H + 200, H)).toBe(maxSpeed);
    expect(edgeScrollSpeed(-200, H)).toBe(-maxSpeed);
  });

  it("shrinks the zones on short screens so they never overlap", () => {
    const short = 200;
    expect(edgeScrollSpeed(short / 2, short)).toBe(0);
  });
});

describe("scrollStep", () => {
  it("scrolls whole pixels and carries the fraction, so slow speeds still move", () => {
    let carry = 0;
    let moved = 0;
    for (let i = 0; i < 10; i++) {
      const next = scrollStep(carry, 0.25);
      moved += next.step;
      carry = next.carry;
    }
    expect(moved).toBe(2); // 10 frames x 0.25 px, minus the 0.5 still carried
    expect(carry).toBeCloseTo(0.5);
  });

  it("works upwards too", () => {
    expect(scrollStep(-0.75, -0.5)).toEqual({ step: -1, carry: -0.25 });
  });
});

describe("edgeScrollArmed", () => {
  it("arms once the pointer is outside the hot zones", () => {
    expect(edgeScrollArmed(H / 2, H / 2, H)).toBe(true);
  });

  it("stays off while a drag that began in a zone hasn't moved toward the edge", () => {
    // Grip under the sticky header (y 70): dragging down toward Done mustn't scroll up.
    expect(edgeScrollArmed(70, 80, H)).toBe(false);
    expect(edgeScrollArmed(70, 60, H)).toBe(false);
    expect(edgeScrollArmed(H - 70, H - 80, H)).toBe(false);
  });

  it("arms when that drag heads 24px further toward the edge", () => {
    expect(edgeScrollArmed(70, 46, H)).toBe(true);
    expect(edgeScrollArmed(H - 70, H - 46, H)).toBe(true);
  });
});
