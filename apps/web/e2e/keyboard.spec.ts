import { expect, test } from "./fixtures";

const PAGES = [
  "/",
  "/sign-in",
  "/onboarding",
  "/status",
  "/today",
  "/chat",
  "/todos",
  "/memory",
  "/approvals",
  "/activity",
  "/settings",
];

/** Tab stops checked per page: enough to cover the nav and the first screen of content. */
const STOPS = 30;

/**
 * Keyboard-only walkthrough: every Tab stop is on screen (after the browser scrolls it
 * into view) and looks different while focused (outline, ring, border or colour). Runs with normal and reduced motion,
 * since reduced motion swaps animations and must not drop focus feedback.
 */
for (const motion of ["no-preference", "reduce"] as const) {
  test.describe(`keyboard walkthrough (motion: ${motion})`, () => {
    test.use({ reducedMotion: motion });

    for (const path of PAGES) {
      test(`${path}: every tab stop is visible and shows focus`, async ({ page }) => {
        await page.goto(path);
        // Styles snap instantly, so a focus style is visible to the before/after comparison below.
        await page.addStyleTag({ content: "*, *::before, *::after { transition: none !important; }" });
        const problems: string[] = [];
        for (let i = 0; i < STOPS; i++) {
          await page.keyboard.press("Tab");
          const stop = await page.evaluate(() => {
            const el = document.activeElement as HTMLElement | null;
            if (!el || el === document.body) return null;
            if (el.dataset.kbSeen) return { seen: true } as const;
            el.dataset.kbSeen = "1";
            const name = `${el.tagName.toLowerCase()} "${(el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 40)}"`;
            const r = el.getBoundingClientRect();
            const s = getComputedStyle(el);
            const onScreen = r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight && s.visibility !== "hidden";
            // A focus indicator is any visible style change on the element or a close wrapper
            // (a composer draws the ring around its text field) between focused and blurred.
            const look = () => {
              const parts: string[] = [];
              for (let n: HTMLElement | null = el, k = 0; n && k < 3; n = n.parentElement, k++) {
                const c = getComputedStyle(n);
                // An outline only shows when it has a style and a width (`outline-none` keeps the colour).
                const outline =
                  c.outlineStyle === "none" || parseFloat(c.outlineWidth) === 0 ? "none" : `${c.outlineStyle} ${c.outlineWidth} ${c.outlineColor}`;
                parts.push([outline, c.boxShadow, c.borderColor, c.backgroundColor, c.color].join(" "));
              }
              return parts.join(" | ");
            };
            const focused = look();
            el.blur();
            const blurred = look();
            el.focus();
            const ring = focused !== blurred;
            return { seen: false, name, ring, onScreen } as const;
          });
          if (!stop || stop.seen) break; // focus left the page or wrapped around
          if (!stop.onScreen) problems.push(`${stop.name} is off screen or hidden`);
          if (!stop.ring) problems.push(`${stop.name} has no focus indicator`);
        }
        expect(problems).toEqual([]);
      });
    }
  });
}
