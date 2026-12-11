import { expect, test } from "@playwright/test";

test("status page shows API status", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });

  await page.goto("/status");
  await expect(page.getByRole("heading", { level: 1, name: "Service status" })).toBeVisible();

  const status = page.getByRole("main").getByTestId("api-status");
  await expect(status).toBeVisible();
  await expect(status).toHaveAttribute("data-state", "ok");
  await expect(page.getByRole("main").getByTestId("check-database")).toHaveText("ok");
  await expect(page.getByRole("main").getByTestId("check-redis")).toHaveText("ok");

  expect(errors).toEqual([]);
});

test("respects reduced motion", async ({ browser }) => {
  const context = await browser.newContext({ reducedMotion: "reduce" });
  const page = await context.newPage();
  await page.goto("/status");
  await expect(page.getByRole("main").getByTestId("api-status")).toBeVisible();
  await context.close();
});

test("landing page: headline, primary action and no console errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await page.goto("/?debug");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("You said you’d call Sam.");
  await expect(page.getByRole("link", { name: "Try the preview" }).first()).toHaveAttribute("href", "/sign-in");
  await page.waitForFunction(() => window.__story !== undefined);
  // Each station's heading is really shown (its card faded in) once the page is scrolled there.
  const stations = [
    ["trust", "It asks before it acts."],
    ["how-1", "How it works"],
    ["faq", "Questions, answered"],
  ] as const;
  for (const [id, name] of stations) {
    const heading = page.getByRole("heading", { level: 2, name });
    await expect
      .poll(async () => {
        await page.evaluate((sid) => window.__story!.seekStation(sid, { immediate: true }), id);
        return heading.evaluate((el) => {
          const card = el.closest<HTMLElement>("[data-qcard]");
          return Number(getComputedStyle(card ?? el).opacity);
        });
      }, { message: `${name} is visible at its station` })
      .toBeGreaterThan(0.5);
    await expect(heading).toBeInViewport();
  }
  expect(errors).toEqual([]);
});
