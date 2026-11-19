import { expect, test } from "@playwright/test";

test.describe("Sign-in", () => {
  test("email is validated, then a link is 'sent'", async ({ page }) => {
    await page.goto("/sign-in");
    const field = page.getByLabel("Email");
    await expect(async () => {
      await page.getByRole("button", { name: "Email me a sign-in link" }).click();
      await expect(page.getByText("Enter an email like name@example.com.")).toBeVisible();
    }).toPass();
    await expect(field).toHaveAttribute("aria-invalid", "true");
    await field.fill("sam@example.com");
    await page.getByRole("button", { name: "Email me a sign-in link" }).click();
    await expect(page.getByText("Check your email")).toBeVisible();
    await expect(page.getByText("sam@example.com")).toBeVisible();
    await page.getByRole("button", { name: "Use a different email" }).click();
    await expect(page.getByLabel("Email")).toBeVisible();
  });

  test("Telegram sign-in moves on to set-up", async ({ page }) => {
    await page.goto("/sign-in");
    await expect(async () => {
      await page.getByRole("button", { name: "Continue with Telegram" }).click();
      await expect(page.getByText("Waiting for Telegram")).toBeVisible({ timeout: 1000 });
    }).toPass();
    await expect(page).toHaveURL(/\/onboarding$/);
  });
});

test.describe("Onboarding", () => {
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
    await expect(page.getByRole("button", { name: "Skip for now" })).toBeVisible();
    await page.getByRole("button", { name: "I've sent /start" }).click();
    await expect(page.getByText("Telegram connected")).toBeVisible();
    await page.getByRole("button", { name: "Continue" }).click();

    await expect(page.getByRole("heading", { level: 1, name: "How should it nudge you?" })).toBeVisible();
    await page.getByRole("radio", { name: "Direct" }).check();
    await page.getByRole("button", { name: "Continue" }).click();

    await expect(page.getByRole("heading", { level: 1, name: "You're all set" })).toBeVisible();
    const summary = page.getByRole("definition");
    await expect(summary.filter({ hasText: "Connected" })).toBeVisible();
    await expect(summary.filter({ hasText: "Direct" })).toBeVisible();
    await page.getByRole("button", { name: "Open BudByte" }).click();
    await expect(page).toHaveURL(/\/today$/);
  });

  test("Back keeps your choices", async ({ page }) => {
    await page.goto("/onboarding");
    await page.getByRole("checkbox", { name: /I understand BudByte stores/ }).check();
    await page.getByRole("button", { name: "Continue" }).click();
    await page.getByRole("button", { name: "Continue" }).or(page.getByRole("button", { name: "Skip for now" })).click();
    await page.getByRole("radio", { name: "Playful" }).check();
    await page.getByRole("button", { name: "Back" }).click();
    await page.getByRole("button", { name: "Continue" }).or(page.getByRole("button", { name: "Skip for now" })).click();
    await expect(page.getByRole("radio", { name: "Playful" })).toBeChecked();
  });
});
