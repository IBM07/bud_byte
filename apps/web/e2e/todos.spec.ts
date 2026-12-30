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
    const handle = card.getByTitle("Drag to move");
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

  test("on a phone the board scrolls while a card is held near the edge", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/todos");
    const today = column(page, "Today");
    const card = column(page, "Upcoming").getByRole("listitem").filter({ hasText: "Book passport renewal appointment" });
    const handle = card.getByTitle("Drag to move");
    await column(page, "Upcoming").evaluate((el) => el.scrollIntoView({ block: "start", behavior: "instant" }));
    const heading = today.getByRole("heading", { name: "Today" });
    await expect(heading).not.toBeInViewport();

    const from = (await handle.boundingBox())!;
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
    await page.mouse.down();
    await page.mouse.move(200, 40, { steps: 10 }); // then held still
    await expect(heading).toBeInViewport();
    expect((await card.boundingBox())!.y).toBeLessThan(80); // still under the finger
    await page.mouse.move(200, 400, { steps: 5 });
    await expect(today).toHaveClass(/border-primary/);
    const y = await page.evaluate(() => window.scrollY);
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
    expect(await page.evaluate(() => window.scrollY)).toBe(y); // away from the edge it stops
    await page.mouse.up();
    await expect(today.getByText("Book passport renewal appointment")).toBeVisible();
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

  test("clicking a to-do's name edits it, and a finished one can be removed", async ({ page }) => {
    await page.goto("/todos");
    await page.getByRole("button", { name: 'Edit "Call Sam about the weekend"' }).click();
    const dialog = page.getByRole("dialog", { name: "Edit to-do" });
    await expect(dialog.getByLabel("What do you need to do?")).toHaveValue("Call Sam about the weekend");
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);

    await page.getByRole("checkbox", { name: 'Mark "Call Sam about the weekend" as done' }).click();
    const done = column(page, "Done");
    await expect(done.getByText("Call Sam about the weekend")).toBeVisible();
    await expect(page.getByRole("button", { name: 'Edit "Call Sam about the weekend"' })).toHaveCount(0);
    await done.getByRole("button", { name: 'Remove "Call Sam about the weekend"' }).click();
    await expect(page.getByRole("main").getByText("Call Sam about the weekend")).toHaveCount(0);
    await page.reload();
    await expect(done).toBeVisible();
    await expect(page.getByRole("main").getByText("Call Sam about the weekend")).toHaveCount(0);
  });

  test("one to-do is counted as one", async ({ page }) => {
    await page.goto("/todos");
    const counts = page.getByRole("main").locator("header [aria-label]");
    for (const label of await counts.evaluateAll((els) => els.map((el) => el.getAttribute("aria-label")))) {
      expect(label).toMatch(/^(1 to-do|(0|[2-9]|\d{2,}) to-dos)$/);
    }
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

  test("editing a title or retyping the day leaves the repeat alone", async ({ page, mock }) => {
    const row = {
      id: "r1", title: "Pay rnet", context: null, due_at: "2027-02-28T09:00:00Z", due_kind: "datetime", status: "open", snoozed_until: null,
      recurrence: { freq: "monthly", days: null, day_of_month: 31, time: "09:00" }, source_channel: "web", quote: null, created_at: "2026-12-01T09:00:00Z", completed_at: null,
    };
    await mock.set({ commitments: [row] });
    await page.goto("/todos");
    const edit = async () => {
      await page.getByRole("button", { name: /^Move "Pay/ }).click();
      await page.getByRole("menuitem", { name: "Edit" }).click();
    };
    const dialog = page.getByRole("dialog", { name: "Edit to-do" });
    await edit();
    await dialog.getByLabel("What do you need to do?").fill("Pay rent");
    await dialog.getByRole("button", { name: "Save" }).click();
    await expect(column(page, "Upcoming").getByText("Pay rent")).toBeVisible();
    await expect(column(page, "Upcoming").getByText("Monthly on the 31st")).toBeVisible();

    await edit();
    await dialog.getByLabel("Day").fill(""); // what a half-typed date looks like
    await expect(dialog.getByLabel("Time")).toHaveValue("09:00");
    await dialog.getByLabel("Day").fill("2027-02-15");
    await dialog.getByRole("button", { name: "Save" }).click();
    await expect(column(page, "Upcoming").getByText("Monthly on the 15th")).toBeVisible();
    await expect(column(page, "Upcoming").getByText(/9\sam/)).toBeVisible();
  });

  test("putting back a snoozed to-do keeps its snooze and context", async ({ page }) => {
    await page.goto("/todos");
    await page.getByRole("button", { name: 'Move "Reply to the CodeRabbit review comments"' }).click();
    await page.getByRole("menuitem", { name: "Edit" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
    await page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Put it back" }).click();
    await expect(column(page, "Upcoming").getByText(/^Snoozed until/)).toHaveCount(1); // the removed card has faded out
    await page.reload();
    await expect(column(page, "Upcoming").getByText(/^Snoozed until/)).toBeVisible();
  });

  test("a removed to-do stays gone when an earlier change is answered late", async ({ page }) => {
    await page.goto("/todos");
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/api/commitments/c1", async (route) => {
      if (route.request().method() === "PATCH") await held;
      await route.continue();
    });
    const title = "Call Sam about the weekend";
    await page.getByRole("button", { name: `Move "${title}"` }).click();
    await page.getByRole("menuitem", { name: "Tomorrow" }).click();
    await column(page, "Upcoming").getByRole("button", { name: `Move "${title}"` }).click();
    await page.getByRole("menuitem", { name: "Edit" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
    release();
    await expect(page.getByRole("region", { name: /Notifications/ }).getByText("To-do removed")).toBeVisible();
    await expect(page.getByRole("button", { name: `Move "${title}"` })).toHaveCount(0);
  });

  test("a half-saved change shows what the server has", async ({ page }) => {
    await page.goto("/todos");
    // Reopening works, setting the new date doesn't.
    await page.route("**/api/commitments/c7", (route) =>
      route.request().postData()?.includes("due_at") ? route.fulfill({ status: 409, json: { error: "duplicate" } }) : route.continue(),
    );
    await page.getByRole("button", { name: 'Move "Pay electricity bill"', exact: true }).click();
    await page.getByRole("menuitem", { name: "Tomorrow" }).click();
    await expect(page.getByRole("region", { name: /Notifications/ }).getByText("Couldn't save that change")).toBeVisible();
    // Reopened on the server with its old date, so it belongs in Today, not back in Done.
    await expect(column(page, "Today").getByRole("checkbox", { name: 'Mark "Pay electricity bill" as done' })).toBeVisible();
    await expect(column(page, "Done").getByRole("checkbox")).toHaveCount(0);
  });
});
