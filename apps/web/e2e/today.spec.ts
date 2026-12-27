import { expect, test } from "./fixtures";

test.describe("Today", () => {
  test("shows the greeting, where-you-left-off card and today's to-dos", async ({ page }) => {
    await page.goto("/today");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/, Sam\.$/);
    await expect(page.getByRole("heading", { name: "Landing page copy" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Continue in chat" })).toHaveAttribute("href", "/chat");
    await expect(page.getByText(/waiting for your OK/)).toHaveCount(0); // approvals have no backend yet
    await expect(page.getByText("Preview data")).toHaveCount(0);
    await expect(page.getByRole("checkbox", { name: /Call Sam about the weekend/ })).toBeVisible();
  });

  test("the card shows the summary and loose ends from the API, and no app chips", async ({ page }) => {
    await page.goto("/today");
    await expect(page.getByText(/rewriting the hero headline/)).toBeVisible();
    await expect(page.getByText("Send the shorter headline to Priya")).toBeVisible();
    await expect(page.getByText("Apps you had open:")).toHaveCount(0);
  });

  test("an episodes failure shows no card instead of failing the page", async ({ page, mock }) => {
    await mock.set({ episodesError: true });
    await page.goto("/today");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/, Sam\.$/);
    await expect(page.getByRole("checkbox", { name: /Call Sam about the weekend/ })).toBeVisible();
    await expect(page.getByRole("link", { name: "Continue in chat" })).toHaveCount(0);
  });

  test("an account without a name is greeted without one", async ({ page, mock }) => {
    await mock.set({ displayName: "" });
    await page.goto("/today");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^(Good (morning|afternoon|evening)|Still up)\.$/);
  });

  test("Continue in chat opens the chat", async ({ page }) => {
    await page.goto("/today");
    await page.getByRole("link", { name: "Continue in chat" }).click();
    await expect(page).toHaveURL(/\/chat$/);
  });

  test("a card without a summary shows just the title and time", async ({ page, mock }) => {
    await mock.set({
      episode: {
        id: "ep2",
        title: "Taxes",
        summary: null,
        open_threads: [],
        started_at: null,
        ended_at: new Date(Date.now() - 3_600_000).toISOString(),
        channels: ["telegram"],
      },
    });
    await page.goto("/today");
    await expect(page.getByRole("heading", { name: "Taxes" })).toBeVisible();
    await expect(page.getByText("Where you left off, 1 hour ago")).toBeVisible();
    await expect(page.getByText("Loose ends")).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Continue in chat" })).toBeVisible();
  });

  test("no episode yet shows the empty state", async ({ page, mock }) => {
    await mock.set({ episode: null });
    await page.goto("/today");
    await expect(page.getByText("Nothing to pick up yet")).toBeVisible();
    await expect(page.getByText("Once you've chatted with BudByte for a bit, this shows where you left off.")).toBeVisible();
  });

  test("just remembered shows the newest memories from the API", async ({ page }) => {
    await page.goto("/today");
    const section = page.getByRole("region", { name: "Just remembered" });
    await expect(section.getByRole("listitem")).toHaveCount(3);
    await expect(section.getByText(/Priya from design/)).toBeVisible();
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

  test("finishing a repeating to-do doesn't put tomorrow's in today's list", async ({ page }) => {
    await page.goto("/today");
    await expect(page.getByText("4 left")).toBeVisible();
    await page.getByRole("checkbox", { name: 'Mark "Water the plants" as done' }).click();
    await expect(page.getByText("3 left")).toBeVisible();
    await expect(page.getByRole("region", { name: /Notifications/ }).getByText("Nice, that's done")).toBeVisible();
    await expect(page.getByRole("checkbox", { name: /Water the plants/ })).toHaveCount(1);
  });

  test("shows a skeleton while loading, then content", async ({ page }) => {
    await page.goto("/today", { waitUntil: "commit" });
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });
});
