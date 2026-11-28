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
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("You said you’d call Sam.");
  await expect(page.getByRole("link", { name: "Try the preview" }).first()).toHaveAttribute("href", "/sign-in");
  await expect(page.getByRole("heading", { level: 2, name: "Here’s one forgetful day." })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "It asks before it acts." })).toBeVisible();
  expect(errors).toEqual([]);
});
