import { expect, test } from "@playwright/test";

test.describe("Activity", () => {
  test("entries are grouped by day, newest first", async ({ page }) => {
    await page.goto("/activity");
    const main = page.getByRole("main");
    await expect(main.getByRole("heading", { level: 2, name: "Today" })).toBeVisible();
    // Seeded entries span ~50 hours, so there are always at least two day groups.
    expect(await main.getByRole("heading", { level: 2 }).count()).toBeGreaterThanOrEqual(2);
    await expect(main.getByRole("article").first()).toContainText("Asked to open Figma");
  });

  test("filtering by type shows only that type, with tier badges on actions", async ({ page }) => {
    await page.goto("/activity");
    const main = page.getByRole("main");
    await main.getByRole("radio", { name: /Actions/ }).click();
    await expect(main.getByRole("article")).toHaveCount(2);
    const winget = main.getByRole("article").filter({ hasText: "Ran winget upgrade --all" });
    await expect(winget.getByText("Review carefully")).toBeVisible();
    await expect(winget.getByText("Denied", { exact: true })).toBeVisible();
  });

  test("filter pills work with arrow keys", async ({ page }) => {
    await page.goto("/activity");
    const all = page.getByRole("radio", { name: /^All/ });
    await all.focus();
    await page.keyboard.press("ArrowRight");
    const actions = page.getByRole("radio", { name: /Actions/ });
    await expect(actions).toBeFocused();
    await expect(actions).toHaveAttribute("aria-checked", "true");
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(2);
  });
});
