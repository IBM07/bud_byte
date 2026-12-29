import { expect, test } from "./fixtures";

test.describe("Onboarding", () => {
  test("shows the Send /start deep link when the bot is known", async ({ page }) => {
    await page.addInitScript(() => window.localStorage.setItem("bb_bot", "budbyte_mock_bot"));
    await page.goto("/onboarding");
    await page.getByRole("checkbox", { name: /I understand BudByte stores/ }).check();
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByRole("link", { name: "Send /start to the bot" })).toHaveAttribute(
      "href",
      "https://telegram.me/budbyte_mock_bot?start=hello",
    );
  });

  test("walks four steps, needs the disclosure, and lands on Today", async ({ page }) => {
    await page.goto("/onboarding");
    const progress = page.getByRole("list", { name: "Set-up progress" });
    await expect(progress.locator('[aria-current="step"]')).toContainText("Welcome");

    const next = page.getByRole("button", { name: "Continue" });
    await expect(next).toBeDisabled();
    await page.getByRole("checkbox", { name: /I understand BudByte stores/ }).check();
    await expect(next).toBeEnabled();
    await next.click();

    await expect(page.getByRole("heading", { level: 1, name: "Connect Telegram" })).toBeFocused();
    await expect(progress.locator('[aria-current="step"]')).toContainText("Telegram");
    // Signed in with Telegram, so the step shows the linked account from /me.
    await expect(page.getByText("Telegram connected")).toBeVisible();
    await expect(page.getByText("@sam_mock")).toBeVisible();
    await page.getByRole("button", { name: "Continue" }).click();

    await expect(page.getByRole("heading", { level: 1, name: "How should it nudge you?" })).toBeVisible();
    await page.getByRole("radio", { name: "Direct" }).check();
    await page.getByRole("button", { name: "Continue" }).click();

    await expect(page.getByRole("heading", { level: 1, name: "You're all set" })).toBeVisible();
    const summary = page.getByRole("definition");
    await expect(summary.filter({ hasText: "Connected as @sam_mock" })).toBeVisible();
    await expect(summary.filter({ hasText: "Direct" })).toBeVisible();
    await page.getByRole("button", { name: "Open BudByte" }).click();
    await expect(page).toHaveURL(/\/today$/);
    // Saved on the account, with the settings it didn't ask about left as they were.
    await page.goto("/settings");
    await expect(page.getByRole("radio", { name: "Direct" })).toBeChecked();
    await expect(page.getByLabel("From")).toHaveValue("22:30");
  });

  test("Back keeps your choices", async ({ page }) => {
    await page.goto("/onboarding");
    await page.getByRole("checkbox", { name: /I understand BudByte stores/ }).check();
    await page.getByRole("button", { name: "Continue" }).click();
    await page.getByRole("button", { name: "Continue" }).click();
    await page.getByRole("radio", { name: "Playful" }).check();
    await page.getByRole("button", { name: "Back" }).click();
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByRole("radio", { name: "Playful" })).toBeChecked();
  });
});
