import { expect, test } from "./fixtures";

test.describe("Activity", () => {
  test("nudges are grouped by day, newest first, with what came of them", async ({ page }) => {
    await page.goto("/activity");
    const main = page.getByRole("main");
    // Seeded entries span ~50 hours, so there are always at least two day groups.
    await expect(main.getByRole("article").first()).toContainText("Call Sam about the weekend");
    expect(await main.getByRole("heading", { level: 2 }).count()).toBeGreaterThanOrEqual(2);
    await expect(main.getByRole("article").filter({ hasText: "Pay electricity bill" }).getByText("Done", { exact: true })).toBeVisible();
    // Only nudges so far: nothing to filter by.
    await expect(main.getByRole("radio")).toHaveCount(0);
  });

  test("filter pills work with arrow keys once there are several kinds", async ({ page, mock }) => {
    const entry = (id: string, kind: string, title: string) => ({ id, at: new Date().toISOString(), kind, title, detail: null, channel: "telegram", outcome: null });
    await mock.set({ activity: [entry("a", "nudge", "Call Sam"), entry("b", "action", "Opened Figma"), entry("c", "nudge", "Pay rent")] });
    await page.goto("/activity");
    const all = page.getByRole("radio", { name: /^All/ });
    const actions = page.getByRole("radio", { name: /Actions/ });
    await expect(async () => {
      await all.focus();
      await page.keyboard.press("ArrowRight");
      await expect(actions).toHaveAttribute("aria-checked", "true", { timeout: 1000 });
    }).toPass({ timeout: 10_000 });
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(1);
  });

  test("an empty log says what will appear", async ({ page, mock }) => {
    await mock.set({ activity: [] });
    await page.goto("/activity");
    await expect(page.getByText("Nothing logged yet")).toBeVisible();
  });
});
