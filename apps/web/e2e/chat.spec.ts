import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

const toasts = (page: Page) => page.getByRole("region", { name: /Notifications/ });

test.describe("Chat", () => {
  test("shows the existing conversation from the API", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    await expect(log.getByText("when is Sam's birthday again?")).toBeVisible();
    await expect(log.getByText("3 December. Want me to remind you a week before?")).toBeVisible();
    await expect(page.getByRole("status")).toHaveCount(0); // full tier: no badge
  });

  test("sending is instant and the reply streams in token by token", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    // Record every distinct state of the conversation text so we can prove it grew in steps.
    await log.evaluate((el) => {
      const seen = new Set<string>();
      (window as unknown as { __seen: Set<string> }).__seen = seen;
      new MutationObserver(() => seen.add(el.textContent ?? "")).observe(el, { subtree: true, childList: true, characterData: true });
    });

    const input = page.getByLabel("Message BudByte");
    await input.fill("hello there");
    await input.press("Enter");
    await expect(log.getByText("hello there")).toBeVisible();
    await expect(input).toHaveValue("");
    await expect(log.getByText("Got it. I'll keep that in mind.")).toBeVisible();

    const partials = await page.evaluate(() =>
      [...(window as unknown as { __seen: Set<string> }).__seen].filter((t) => /Got it\./.test(t) && !t.includes("in mind.")),
    );
    expect(partials.length).toBeGreaterThanOrEqual(2);
  });

  test("a captured to-do shows as a chip that can be corrected", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remind me to buy oat milk");
    await input.press("Enter");
    await page.getByRole("button", { name: /To-do: buy oat milk/ }).click();
    const field = page.getByLabel("Edit to-do");
    await field.fill("Buy oat milk and tea");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("button", { name: /To-do: Buy oat milk and tea/ })).toBeVisible();
  });

  test("a suggestion fills the composer", async ({ page }) => {
    await page.goto("/chat");
    await page.getByRole("button", { name: "Where was I?" }).click();
    await expect(page.getByLabel("Message BudByte")).toHaveValue("Where was I?");
  });

  for (const [tier, label] of [
    ["small", "Running lean"],
    ["no_llm", "Budget mode"],
    ["queued", "Queued"],
  ] as const) {
    test(`shows the ${label} badge when the tier is ${tier}`, async ({ page, mock }) => {
      await mock.set({ tier });
      await page.goto("/chat");
      await expect(page.getByRole("status").getByText(label)).toBeVisible();
    });
  }

  test("the tier badge appears when a reply comes back degraded", async ({ page, mock }) => {
    await page.goto("/chat");
    await expect(page.getByRole("status")).toHaveCount(0);
    await mock.set({ tier: "small" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("how are you");
    await input.press("Enter");
    await expect(page.getByRole("status").getByText("Running lean")).toBeVisible();
  });

  test("a quota error rolls the message back and gives the text back", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("!error:quota please");
    await input.press("Enter");
    await expect(toasts(page).getByText("Daily allowance used")).toBeVisible();
    await expect(log.getByText("!error:quota please")).toHaveCount(0);
    await expect(input).toHaveValue("!error:quota please");
  });

  test("a busy error is explained kindly", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("!error:busy");
    await input.press("Enter");
    await expect(toasts(page).getByText(/still answering your last message/)).toBeVisible();
  });

  test("a dropped connection is reported, not swallowed", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("!drop");
    await input.press("Enter");
    await expect(toasts(page).getByText(/Couldn't reach BudByte/)).toBeVisible();
    await expect(input).toHaveValue("!drop");
  });

  test("a connection lost after the server got the message does not invite a duplicate", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("!lost call the plumber");
    await input.press("Enter");
    await expect(toasts(page).getByText(/BudByte got your message/)).toBeVisible();
    await expect(log.getByText("!lost call the plumber")).toHaveCount(1);
    await expect(input).toHaveValue("");
  });
});
