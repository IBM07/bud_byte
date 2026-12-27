import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

const column = (page: Page, name: "Today" | "Upcoming" | "Done") =>
  page.getByRole("main").getByRole("region", { name, exact: true });

test.describe("To-dos board", () => {
  test("sorts to-dos into Today, Upcoming and Done", async ({ page }) => {
    await page.goto("/todos");
    await expect(column(page, "Today").getByText("Call Sam about the weekend")).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Book passport renewal appointment")).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Snoozed until Tomorrow, 10 am")).toBeVisible();
    await expect(column(page, "Today").getByText("Any time today").first()).toBeVisible();
    await expect(column(page, "Today").getByText("From yesterday")).toBeVisible();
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

  test("a move is saved, and a repeating to-do brings its next one", async ({ page }) => {
    await page.goto("/todos");
    await page.getByRole("checkbox", { name: 'Mark "Water the plants" as done' }).click();
    const next = column(page, "Upcoming").getByText("Water the plants");
    await expect(next).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Every day")).toBeVisible();
    await page.reload();
    await expect(column(page, "Done").getByText("Water the plants")).toBeVisible();
    await expect(next).toBeVisible();

    await page.getByRole("checkbox", { name: 'Mark "Water the plants" as not done' }).click();
    await expect(column(page, "Today").getByText("Water the plants")).toBeVisible();
  });

  test("Undo after a repeat takes the next one away again", async ({ page }) => {
    await page.goto("/todos");
    await page.getByRole("checkbox", { name: 'Mark "Water the plants" as done' }).click();
    await expect(column(page, "Upcoming").getByText("Water the plants")).toBeVisible();
    await page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Undo" }).click();
    await expect(column(page, "Today").getByText("Water the plants")).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Water the plants")).toHaveCount(0);
  });

  test("adding a to-do with a repeat", async ({ page }) => {
    await page.goto("/todos");
    await page.getByRole("button", { name: "Add a to-do" }).click();
    const dialog = page.getByRole("dialog", { name: "Add a to-do" });
    await dialog.getByLabel("What do you need to do?").fill("Stretch");
    await dialog.getByLabel("Repeat").selectOption({ label: "Every weekday" });
    await expect(dialog.getByLabel("Day")).not.toHaveValue("");
    await dialog.getByRole("button", { name: "Add to-do" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(column(page, "Today").getByText("Every weekday")).toBeVisible();
    await page.reload();
    await expect(column(page, "Today").getByText("Stretch")).toBeVisible();
  });

  test("editing shows what you said, saves, and removing can be put back", async ({ page }) => {
    await page.goto("/todos");
    const open = async (title: string) => {
      await page.getByRole("button", { name: `Move "${title}"` }).click();
      await page.getByRole("menuitem", { name: "Edit" }).click();
    };
    await open("Call Sam about the weekend");
    const dialog = page.getByRole("dialog", { name: "Edit to-do" });
    await expect(dialog.getByText(/remind me to call Sam this evening/)).toBeVisible();
    await dialog.getByLabel("What do you need to do?").fill("Call Sam");
    await dialog.getByLabel("Day").fill("");
    await dialog.getByRole("button", { name: "Save" }).click();
    await expect(column(page, "Upcoming").getByText("Call Sam", { exact: true })).toBeVisible();

    await open("Call Sam");
    await dialog.getByRole("button", { name: "Remove" }).click();
    await expect(page.getByRole("main").getByText("Call Sam", { exact: true })).toHaveCount(0);
    await page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Put it back" }).click();
    await expect(column(page, "Upcoming").getByText("Call Sam", { exact: true })).toBeVisible();
  });

  test("a change that can't be saved goes back", async ({ page, mock }) => {
    await page.goto("/todos");
    await mock.set({ failTodoWrites: true });
    await page.getByRole("checkbox", { name: 'Mark "Call Sam about the weekend" as done' }).click();
    await expect(page.getByRole("region", { name: /Notifications/ }).getByText("Couldn't save that change")).toBeVisible();
    await expect(column(page, "Today").getByText("Call Sam about the weekend")).toBeVisible();
  });

  test("no to-dos yet", async ({ page, mock }) => {
    await mock.set({ commitments: [] });
    await page.goto("/todos");
    await expect(column(page, "Today").getByText(/Nothing due today/)).toBeVisible();
    await expect(page.getByText("Preview data")).toHaveCount(0);
  });

  test("nothing sticks out sideways on a small phone", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 780 });
    await page.goto("/todos");
    await expect(page.getByText(/^Snoozed until/)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });
});
