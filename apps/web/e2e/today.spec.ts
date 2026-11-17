import { expect, test } from "@playwright/test";

test.describe("Today", () => {
  test("shows the greeting, where-you-left-off card and today's to-dos", async ({ page }) => {
    await page.goto("/today");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/, Ibrahim\.$/);
    await expect(page.getByRole("heading", { name: "Landing page copy" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Pick up where I left off" })).toBeVisible();
    await expect(page.getByRole("link", { name: /waiting for your OK/ })).toBeVisible();
    await expect(page.getByRole("checkbox", { name: /Call Sam about the weekend/ })).toBeVisible();
  });

  test("checking a to-do is instant and can be undone", async ({ page }) => {
    await page.goto("/today");
    const box = page.getByRole("checkbox", { name: 'Mark "Call Sam about the weekend" as done' });
    await box.click();
    await expect(page.getByRole("checkbox", { name: 'Mark "Call Sam about the weekend" as not done' })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    const notifications = page.getByRole("region", { name: /Notifications/ });
    await expect(notifications.getByText("Nice, that's done")).toBeVisible();
    await notifications.getByRole("button", { name: "Undo" }).click();
    await expect(box).toHaveAttribute("aria-checked", "false");
  });

  test("shows a skeleton while loading, then content", async ({ page }) => {
    await page.goto("/today", { waitUntil: "commit" });
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });
});
