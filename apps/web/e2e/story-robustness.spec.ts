import { expect, test } from "@playwright/test";

/* Ways the landing story must not break: a GPU that cannot start, a mouse wheel over a tall
 * card, and leaving the page by client navigation. */

test("if the 3D renderer cannot start, the page stays and keeps its picture", async ({ page }) => {
  // The capability probe gets its context; the renderer, asking later, gets none.
  await page.addInitScript(() => {
    const real = HTMLCanvasElement.prototype.getContext;
    let asked = 0;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...rest: unknown[]) {
      if (type.startsWith("webgl") && ++asked > 1) return null;
      return (real as (...a: unknown[]) => unknown).call(this, type, ...rest);
    } as typeof real;
  });
  await page.goto("/?debug&tier=1");
  await page.mouse.move(20, 200);
  await page.waitForTimeout(4000); // the world loads on first interaction, then an idle slot
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("You said you’d call Sam.");
});

test("the mouse wheel scrolls a tall FAQ card before it scrolls the page", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto("/?debug");
  await page.waitForFunction(() => window.__story !== undefined);
  await expect(page.locator("html.lenis")).toHaveCount(1);
  const card = page.locator('[data-station="faq"] [data-paper]');
  await expect
    .poll(async () => {
      await page.evaluate(() => window.__story!.seekStation("faq", { immediate: true }));
      return card.evaluate((el) => Number(getComputedStyle(el.closest("[data-qcard]")!).opacity));
    })
    .toBeGreaterThan(0.9);
  await card.evaluate((el) => el.querySelectorAll("details").forEach((d) => (d.open = true)));
  expect(await card.evaluate((el) => el.scrollHeight - el.clientHeight)).toBeGreaterThan(40);
  await card.hover();
  await page.mouse.wheel(0, 120);
  await expect.poll(() => card.evaluate((el) => el.scrollTop)).toBeGreaterThan(40);
});

test("the landing page's large-screen type does not follow you to sign-in", async ({ page }) => {
  await page.setViewportSize({ width: 2560, height: 1440 });
  await page.goto("/");
  const rootSize = () => page.evaluate(() => parseFloat(getComputedStyle(document.documentElement).fontSize));
  await expect.poll(rootSize).toBeGreaterThan(20);
  await page.getByRole("navigation").first().getByRole("link", { name: "Try BudByte" }).click();
  await expect(page).toHaveURL(/sign-in/);
  await expect.poll(rootSize).toBeLessThan(17.5);
  await page.goBack();
  await expect.poll(rootSize).toBeGreaterThan(20);
});
