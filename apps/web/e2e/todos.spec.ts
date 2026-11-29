import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

const column = (page: Page, name: "Today" | "Upcoming" | "Done") =>
  page.getByRole("main").getByRole("region", { name, exact: true });

test.describe("To-dos board", () => {
  test("sorts to-dos into Today, Upcoming and Done", async ({ page }) => {
    await page.goto("/todos");
    await expect(column(page, "Today").getByText("Call Sam about the weekend")).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Book passport renewal appointment")).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Snoozed")).toBeVisible();
    await expect(column(page, "Done").getByText("Pay electricity bill")).toBeVisible();
  });

  test("keyboard: the Move menu reschedules a to-do", async ({ page }) => {
    await page.goto("/todos");
    const trigger = page.getByRole("button", { name: 'Move "Book passport renewal appointment"' });
    // Retry: an Enter that lands before hydration has no handler yet.
    await expect(async () => {
      await trigger.focus();
      await page.keyboard.press("Enter");
      await expect(page.getByRole("menuitem", { name: "Today" })).toBeFocused({ timeout: 1000 });
    }).toPass({ timeout: 10_000 });
    await page.keyboard.press("Enter");
    await expect(column(page, "Today").getByText("Book passport renewal appointment")).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Book passport renewal appointment")).toHaveCount(0);
  });

  test("dragging a card to another column moves it", async ({ page }) => {
    await page.goto("/todos");
    const card = column(page, "Upcoming").getByRole("listitem").filter({ hasText: "Book passport renewal appointment" });
    const handle = card.getByTitle("Drag to move");
    const target = column(page, "Today");
    // Retry the gesture: a press that lands before hydration has no drag handler yet.
    await expect(async () => {
      await page.mouse.up();
      const from = (await handle.boundingBox())!;
      const to = (await target.boundingBox())!;
      await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
      await page.mouse.down();
      await page.mouse.move(to.x + to.width / 2, to.y + 60, { steps: 12 });
      await expect(target).toHaveClass(/border-primary/, { timeout: 1000 });
    }).toPass({ timeout: 10_000 });
    await page.mouse.up();
    await expect(target.getByText("Book passport renewal appointment")).toBeVisible();
  });

  test("Mark done moves it to Done, and Undo puts it back", async ({ page }) => {
    await page.goto("/todos");
    await page.getByRole("button", { name: 'Move "Call Sam about the weekend"' }).click();
    await page.getByRole("menuitem", { name: "Mark done" }).click();
    await expect(column(page, "Done").getByText("Call Sam about the weekend")).toBeVisible();
    await page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Undo" }).click();
    await expect(column(page, "Today").getByText("Call Sam about the weekend")).toBeVisible();
  });
});
