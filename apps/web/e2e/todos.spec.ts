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
    await trigger.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("menuitem", { name: "Today" })).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(column(page, "Today").getByText("Book passport renewal appointment")).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Book passport renewal appointment")).toHaveCount(0);
  });

  test("dragging a card to another column moves it", async ({ page }) => {
    await page.goto("/todos");
    const card = column(page, "Upcoming").getByRole("listitem").filter({ hasText: "Book passport renewal appointment" });
    const handle = card.getByTestId("drag-handle");
    const target = column(page, "Today");
    const from = (await handle.boundingBox())!;
    const to = (await target.boundingBox())!;
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
    await page.mouse.down();
    await page.mouse.move(to.x + to.width / 2, to.y + 60, { steps: 12 });
    await expect(target).toHaveClass(/border-primary/);
    await page.mouse.up();
    await expect(target.getByText("Book passport renewal appointment")).toBeVisible();
  });

  test.describe("on a phone", () => {
    test.use({ viewport: { width: 390, height: 844 } });

    test("holding a dragged card at the top edge scrolls up to Today", async ({ page }) => {
      await page.goto("/todos");
      // The second card: the first one's grip sits right under the sticky mobile header.
      const card = column(page, "Upcoming").getByRole("listitem").nth(1);
      const title = (await card.getByRole("checkbox").getAttribute("aria-label"))!;
      const handle = card.getByTestId("drag-handle");
      const today = column(page, "Today");
      // Scroll Upcoming to the top of the screen, so Today (stacked above it) is off screen.
      await column(page, "Upcoming").evaluate((el) => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY));
      await expect.poll(async () => {
        const box = (await today.boundingBox())!;
        return box.y + box.height;
      }).toBeLessThan(0);

      const from = (await handle.boundingBox())!;
      const x = from.x + from.width / 2;
      const y = from.y + from.height / 2;
      // Press only once nothing (header, bottom bar) covers the grip.
      await expect
        .poll(() => page.evaluate(([px, py]) => document.elementFromPoint(px, py)?.closest("[data-testid]")?.getAttribute("data-testid"), [x, y]))
        .toBe("drag-handle");
      await page.mouse.move(x, y);
      await page.mouse.down();
      await page.mouse.move(x, 4, { steps: 12 });
      // The pointer now rests in the top hot zone: the page scrolls until Today is under it.
      await expect(today).toHaveClass(/border-primary/);
      await page.mouse.up();
      await expect(today.getByRole("checkbox", { name: title })).toBeVisible();
    });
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
