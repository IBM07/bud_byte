import { expect, test } from "@playwright/test";

test.describe("Chat", () => {
  test("shows the existing conversation with captured chips", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    await expect(log.getByText("when is Sam's birthday again?")).toBeVisible();
    await expect(log.getByRole("button", { name: /Remembered: Sam's birthday/ })).toBeVisible();
  });

  test("sending is instant, the reply streams in and captures a to-do", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remind me to buy oat milk");
    await input.press("Enter");

    const log = page.getByRole("log", { name: "Conversation" });
    await expect(log.getByText("remind me to buy oat milk")).toBeVisible();
    await expect(input).toHaveValue("");
    await expect(log.getByText(/Got it\. I'll nudge you tomorrow/)).toBeVisible();
    await expect(log.getByRole("button", { name: /To-do: Buy oat milk/ })).toBeVisible();
  });

  test("a captured chip can be corrected", async ({ page }) => {
    await page.goto("/chat");
    await page.getByRole("button", { name: /To-do: Call Sam about the weekend/ }).click();
    const field = page.getByLabel("Edit to-do");
    await field.fill("Call Sam about Saturday");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("button", { name: /To-do: Call Sam about Saturday/ })).toBeVisible();
  });

  test("a suggestion fills the composer", async ({ page }) => {
    await page.goto("/chat");
    await page.getByRole("button", { name: "Where was I?" }).click();
    await expect(page.getByLabel("Message BudByte")).toHaveValue("Where was I?");
  });
});
