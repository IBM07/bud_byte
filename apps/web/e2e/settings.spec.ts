import { expect, test } from "./fixtures";

test.describe("Settings", () => {
  test("account shows the linked Telegram from /me", async ({ page }) => {
    await page.goto("/settings");
    const account = page.getByRole("region", { name: "Account" });
    await expect(account.getByText("Sam", { exact: true })).toBeVisible();
    await expect(account.getByText("@sam_mock")).toBeVisible();
    await expect(account.getByText("Connected")).toBeVisible();
    await expect(account.getByRole("button", { name: "Sign out" })).toBeVisible();
  });

  test("usage shows credits, the tier badge and where you are on the ladder", async ({ page }) => {
    await page.goto("/settings");
    const meter = page.getByRole("meter", { name: "Credits used today" });
    await expect(meter).toHaveAttribute("aria-valuenow", "37");
    await expect(page.getByText("37 of 120 credits used")).toBeVisible();
    await expect(page.getByRole("region", { name: "Usage today" }).getByText("Full speed").first()).toBeVisible();
    await expect(page.getByRole("region", { name: "Usage today" }).locator('[aria-current="step"]')).toContainText("Full speed");
  });

  test("a degraded tier shows in usage", async ({ page, mock }) => {
    await mock.set({ tier: "small" });
    await page.goto("/settings");
    await expect(page.getByRole("region", { name: "Usage today" }).locator('[aria-current="step"]')).toContainText("Running lean");
  });

  test("the theme switch is one tab stop with arrow keys", async ({ page }) => {
    await page.goto("/settings");
    const theme = page.getByRole("main").getByRole("radiogroup", { name: "Theme" });
    const option = (name: string) => theme.getByRole("radio", { name });
    await option("Light").click();
    await expect(option("Light")).toBeChecked();
    await expect(theme.locator('[tabindex="0"]')).toHaveCount(1);
    await page.keyboard.press("ArrowRight");
    await expect(option("System")).toBeFocused();
    await expect(option("System")).toBeChecked();
    await page.keyboard.press("End");
    await expect(option("Dark")).toBeChecked();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await page.keyboard.press("ArrowRight"); // round to the first
    await expect(option("Light")).toBeFocused();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
  });

  test("adding your own provider key validates, shows the last four and can be removed", async ({ page }) => {
    await page.goto("/settings");
    await page.getByRole("button", { name: "Add your own Groq key" }).click();
    const dialog = page.getByRole("dialog", { name: "Use your own Groq key" });
    const field = dialog.getByLabel("API key");

    await field.fill("short");
    await dialog.getByRole("button", { name: "Save key" }).click();
    await expect(dialog.getByText(/looks too short/)).toBeVisible();
    await expect(field).toHaveAttribute("aria-invalid", "true");

    await field.fill("gsk_invalid_0123456789abcdefghijkl");
    await dialog.getByRole("button", { name: "Save key" }).click();
    await expect(dialog.getByText(/provider rejected that key/)).toBeVisible();
    await expect(dialog).toBeVisible();

    await field.fill("gsk_test_0123456789abcdefghijWXYZ");
    await dialog.getByRole("button", { name: "Save key" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(page.getByText("…WXYZ")).toBeVisible();

    // Saved server-side: it survives a reload, and usage notes the key.
    await page.reload();
    await expect(page.getByText("…WXYZ")).toBeVisible();
    await expect(page.getByText(/using your own key, so the daily allowance/)).toBeVisible();

    await page.getByRole("button", { name: "Remove your Groq key" }).click();
    await expect(page.getByRole("button", { name: "Add your own Groq key" })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("button", { name: "Add your own Groq key" })).toBeVisible();
  });

  test("usage follows a key being added or removed without a reload", async ({ page }) => {
    await page.goto("/settings");
    const usage = page.getByRole("region", { name: "Usage today" });
    await expect(usage.getByText("37 of 120 credits used")).toBeVisible();

    await page.getByRole("button", { name: "Add your own Groq key" }).click();
    const dialog = page.getByRole("dialog", { name: "Use your own Groq key" });
    await dialog.getByLabel("API key").fill("gsk_test_0123456789abcdefghijWXYZ");
    await dialog.getByRole("button", { name: "Save key" }).click();
    await expect(usage.getByText(/using your own key, so the daily allowance/)).toBeVisible();

    await page.getByRole("button", { name: "Remove your Groq key" }).click();
    await expect(usage.getByText(/using your own key, so the daily allowance/)).toHaveCount(0);
    await expect(usage.getByText("37 of 120 credits used")).toBeVisible();
  });

  test("a provider that can't be reached says so and keeps the dialog open", async ({ page }) => {
    await page.goto("/settings");
    await page.getByRole("button", { name: "Add your own Groq key" }).click();
    const dialog = page.getByRole("dialog", { name: "Use your own Groq key" });
    await dialog.getByLabel("API key").fill("gsk_unavailable_0123456789abcdefgh");
    await dialog.getByRole("button", { name: "Save key" }).click();
    await expect(dialog.getByText(/isn't answering right now/)).toBeVisible();
  });

  test("a failed key check is not saved", async ({ page }) => {
    await page.goto("/settings");
    await page.getByRole("button", { name: "Add your own Groq key" }).click();
    const dialog = page.getByRole("dialog", { name: "Use your own Groq key" });
    await dialog.getByLabel("API key").fill("gsk_flaky_0123456789abcdefghijkl");
    await dialog.getByRole("button", { name: "Save key" }).click();
    await expect(dialog.getByText(/couldn't check the key right now/)).toBeVisible();
  });

  test("nudge changes show a save bar and save", async ({ page }) => {
    await page.goto("/settings");
    await page.getByRole("radio", { name: "Direct" }).check();
    await page.getByRole("button", { name: "More nudges" }).click();
    await expect(page.getByText("You have unsaved changes.")).toBeVisible();
    await page.getByRole("button", { name: "Save nudge settings" }).click();
    await expect(page.getByRole("region", { name: /Notifications/ }).getByText("Nudge settings saved")).toBeVisible();
    await expect(page.getByText("You have unsaved changes.")).toHaveCount(0);
    await page.reload();
    await expect(page.getByRole("radio", { name: "Direct" })).toBeChecked();
  });

  test("the check-in can be moved or turned off, and the desktop app isn't offered yet", async ({ page }) => {
    await page.goto("/settings");
    const nudges = page.getByRole("region", { name: "Nudges" });
    await expect(nudges.getByText("Desktop app")).toHaveCount(0);
    await nudges.getByLabel("Check-in time").fill("07:15");
    await expect(page.getByText("You have unsaved changes.")).toBeVisible();
    await nudges.getByLabel("Check-in time").fill("");
    await expect(page.getByRole("button", { name: "Save nudge settings" })).toBeDisabled();
    await nudges.getByLabel("Check-in time").fill("07:15");
    await page.getByRole("button", { name: "Save nudge settings" }).click();
    await expect(page.getByText("You have unsaved changes.")).toHaveCount(0);
    await page.reload();
    await expect(nudges.getByLabel("Check-in time")).toHaveValue("07:15");
    await nudges.getByRole("checkbox", { name: "Send me a check-in" }).uncheck();
    await expect(nudges.getByLabel("Check-in time")).toHaveCount(0);
  });

  test("pausing works at once and keeps unsaved edits", async ({ page }) => {
    await page.goto("/settings");
    const nudges = page.getByRole("region", { name: "Nudges" });
    await nudges.getByRole("radio", { name: "Playful" }).check();
    await nudges.getByRole("button", { name: "Pause until tomorrow" }).click();
    await expect(nudges.getByText("Nudges are paused")).toBeVisible();
    await expect(nudges.getByText("They start again tomorrow, 12 am.")).toBeVisible();
    await expect(page.getByText("You have unsaved changes.")).toBeVisible();
    await page.reload();
    await expect(nudges.getByRole("radio", { name: "Gentle" })).toBeChecked();
    await nudges.getByRole("button", { name: "Resume nudges" }).click();
    await expect(nudges.getByText("Nudges are on")).toBeVisible();
  });

  test("saving keeps a pause made on Telegram meanwhile", async ({ page, mock }) => {
    await page.goto("/settings");
    const nudges = page.getByRole("region", { name: "Nudges" });
    await expect(nudges.getByText("Nudges are on")).toBeVisible();
    const paused_until = new Date(Date.now() + 86_400_000).toISOString();
    await mock.set({ nudges: { quiet_start: "22:30", quiet_end: "08:00", tone: "gentle", channel: "telegram", max_per_day: 8, checkin_enabled: true, checkin_time: "08:30", paused_until } });
    await nudges.getByRole("radio", { name: "Direct" }).check();
    await page.getByRole("button", { name: "Save nudge settings" }).click();
    await expect(nudges.getByText("Nudges are paused")).toBeVisible();
    await expect(nudges.getByRole("radio", { name: "Direct" })).toBeChecked();
  });

  test("nudge settings that can't be saved stay unsaved", async ({ page, mock }) => {
    await page.goto("/settings");
    await mock.set({ failTodoWrites: true });
    await page.getByRole("radio", { name: "Direct" }).check();
    await page.getByRole("button", { name: "Save nudge settings" }).click();
    await expect(page.getByRole("region", { name: /Notifications/ }).getByText("Couldn't save nudge settings")).toBeVisible();
    await expect(page.getByText("You have unsaved changes.")).toBeVisible();
  });

  test("devices can be paused, and removing one asks first", async ({ page }) => {
    await page.goto("/settings");
    await page.getByRole("button", { name: "Pause Desk PC" }).click();
    await expect(page.getByText("Paused: BudByte won't act on it")).toBeVisible();
    await page.getByRole("button", { name: "Remove Laptop" }).click();
    const confirm = page.getByRole("alertdialog", { name: "Remove Laptop?" });
    await expect(confirm.getByRole("button", { name: "Cancel" })).toBeFocused();
    await confirm.getByRole("button", { name: "Remove device" }).click();
    await expect(page.getByRole("button", { name: "Remove Laptop" })).toHaveCount(0);
  });

  test("what isn't built yet says so and can't be pressed", async ({ page }) => {
    await page.goto("/settings");
    await expect(page.getByRole("button", { name: "Pair a new device" })).toBeDisabled();
    await expect(page.getByRole("region", { name: "Devices" }).getByText(/Coming later/)).toBeVisible();
  });

  test("export downloads the zip, and says so when it fails", async ({ page, mock }) => {
    await page.goto("/settings");
    const button = page.getByRole("button", { name: "Export my data" });
    const download = page.waitForEvent("download");
    await button.click();
    expect((await download).suggestedFilename()).toBe("budbyte-export-2026-12-29.zip");
    await mock.set({ failExport: true });
    await button.click();
    await expect(page.getByRole("region", { name: /Notifications/ }).getByText("Couldn't download your data")).toBeVisible();
  });

  test("deleting with an ended session doesn't claim it worked", async ({ page }) => {
    await page.goto("/settings");
    await page.route("**/api/me/delete", (route) => route.fulfill({ status: 401, json: { detail: "not signed in" } }));
    await page.getByRole("button", { name: "Delete account" }).click();
    const dialog = page.getByRole("alertdialog");
    await dialog.getByRole("textbox").fill("delete my account");
    await dialog.getByRole("button", { name: "Delete everything" }).click();
    await expect(dialog.getByRole("alert")).toContainText("nothing was deleted");
    await expect(page).toHaveURL(/\/settings/);
  });

  test("deleting the account needs the typed phrase, starts on Cancel and signs out", async ({ page, mock }) => {
    await mock.set({ busyDelete: true });
    await page.goto("/settings");
    await page.getByRole("button", { name: "Delete account" }).click();
    const dialog = page.getByRole("alertdialog", { name: "Delete your account?" });
    await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
    await expect(dialog.getByRole("button", { name: "Export my data" })).toBeVisible();
    const confirm = dialog.getByRole("button", { name: "Delete everything" });
    await expect(confirm).toBeDisabled();
    await dialog.getByRole("textbox").fill("Delete my account");
    await confirm.click();
    await expect(dialog.getByRole("alert")).toContainText("nothing was deleted");
    await mock.set({ busyDelete: false });
    await confirm.click();
    await expect(page).toHaveURL(/\/sign-in\?deleted/);
    await expect(page.getByText(/everything in it is deleted/)).toBeVisible();
    await page.goto("/settings");
    await expect(page).toHaveURL(/\/sign-in/);
  });

  test("quiet hours are said in words, with a warning when they cover most of the day", async ({ page }) => {
    await page.goto("/settings");
    const quiet = page.getByRole("group", { name: "Quiet hours" });
    await expect(quiet.getByText(/^Quiet from .+ to .+ \(.+\)\.$/)).toBeVisible();
    await quiet.getByLabel("From").fill("10:00");
    await quiet.getByLabel("to", { exact: true }).fill("08:00");
    await expect(quiet.getByText("Quiet from 10:00 am to 8:00 am (22 hours).")).toBeVisible();
    await expect(quiet.getByText(/most of the day/)).toBeVisible();
    await quiet.getByLabel("From").fill("22:00");
    await expect(quiet.getByText("Quiet from 10:00 pm to 8:00 am (10 hours).")).toBeVisible();
    await expect(quiet.getByText(/most of the day/)).toHaveCount(0);
  });
});
