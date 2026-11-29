import { expect, test } from "./fixtures";

// Records window.open calls instead of opening a real tab.
const stubWindowOpen = () => {
  const w = window as unknown as { __opened: string[] };
  w.__opened = [];
  window.open = (url) => {
    w.__opened.push(String(url));
    return null;
  };
};

test.describe("Telegram sign-in", () => {
  test.use({ signedIn: false, onboarded: false });

  test("opens the deep link, waits calmly, polls, then lands on set-up on a first sign-in", async ({ page }) => {
    await page.addInitScript(stubWindowOpen);
    await page.goto("/sign-in");
    await page.getByRole("button", { name: "Continue with Telegram" }).click();

    await expect(page.getByText("Waiting for you in Telegram")).toBeVisible();
    await expect(page.getByText(/This link works for \d+:\d\d/)).toBeVisible();
    const again = page.getByRole("link", { name: "Open Telegram again" });
    await expect(again).toHaveAttribute("href", /^https:\/\/t\.me\/budbyte_mock_bot\?start=login_[\w-]+$/);
    const opened = await page.evaluate(() => (window as unknown as { __opened: string[] }).__opened);
    expect(opened).toHaveLength(1);
    expect(opened[0]).toMatch(/^https:\/\/t\.me\/budbyte_mock_bot\?start=login_/);

    // The mock flips to "done" on the second poll (about 3 s).
    await expect(page).toHaveURL(/\/onboarding$/, { timeout: 15_000 });
    await expect(page.getByRole("heading", { level: 1, name: "Your buddy remembers, so you don't have to" })).toBeVisible();
  });

  test("cancel returns to the button", async ({ page }) => {
    await page.addInitScript(stubWindowOpen);
    await page.goto("/sign-in");
    await page.getByRole("button", { name: "Continue with Telegram" }).click();
    await page.getByRole("button", { name: "Cancel" }).click();
    await expect(page.getByRole("button", { name: "Continue with Telegram" })).toBeVisible();
  });

  test("the email form is hidden while the feature flag is off", async ({ page }) => {
    await page.goto("/sign-in");
    await expect(page.getByRole("button", { name: "Continue with Telegram" })).toBeVisible();
    await expect(page.getByLabel("Email")).toHaveCount(0);
  });

  test("an expired code offers a fresh link", async ({ page, context, baseURL }) => {
    await page.addInitScript(stubWindowOpen);
    await context.addCookies([{ name: "mock_login", value: "expired", url: baseURL! }]);
    await page.goto("/sign-in");
    await page.getByRole("button", { name: "Continue with Telegram" }).click();
    await expect(page.getByRole("alert").getByText("That link expired")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("button", { name: "Get a new link" })).toBeVisible();
  });

  test("a code that runs out its timer expires on the page", async ({ page, context, baseURL }) => {
    await page.addInitScript(stubWindowOpen);
    await context.addCookies([{ name: "mock_login", value: "fast-expiry", url: baseURL! }]);
    await page.goto("/sign-in");
    await page.getByRole("button", { name: "Continue with Telegram" }).click();
    await expect(page.getByRole("alert").getByText("That link expired")).toBeVisible({ timeout: 15_000 });
  });

  test("an account linked elsewhere is explained", async ({ page, context, baseURL }) => {
    await page.addInitScript(stubWindowOpen);
    await context.addCookies([{ name: "mock_login", value: "conflict", url: baseURL! }]);
    await page.goto("/sign-in");
    await page.getByRole("button", { name: "Continue with Telegram" }).click();
    await expect(page.getByText("That Telegram account is linked elsewhere")).toBeVisible({ timeout: 15_000 });
  });
});

test.describe("Signed-out guard", () => {
  test.use({ signedIn: false });

  test("app routes redirect to sign-in and sign-in returns to the page you wanted", async ({ page }) => {
    await page.addInitScript(stubWindowOpen);
    await page.goto("/settings");
    await expect(page).toHaveURL(/\/sign-in\?next=%2Fsettings$/);
    await page.getByRole("button", { name: "Continue with Telegram" }).click();
    await expect(page).toHaveURL(/\/settings$/, { timeout: 15_000 });
    await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  });

  test("public pages stay public", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/$/);
    await page.goto("/status");
    await expect(page.getByRole("heading", { level: 1, name: "Service status" })).toBeVisible();
  });

  test("a stale cookie lands on sign-in with a notice, not a redirect loop", async ({ page, context, baseURL }) => {
    await context.addCookies([{ name: "bb_session", value: "revoked-session", url: baseURL! }]);
    await page.goto("/chat");
    await expect(page).toHaveURL(/\/sign-in\?expired=1$/);
    await expect(page.getByText("Your session ended")).toBeVisible();
  });
});

test.describe("Signed in", () => {
  test("visiting sign-in goes straight to Today", async ({ page }) => {
    await page.goto("/sign-in");
    await expect(page).toHaveURL(/\/today$/);
  });

  test("signing out from settings ends the session", async ({ page }) => {
    await page.goto("/settings");
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/sign-in$/);
    await page.goto("/today");
    await expect(page).toHaveURL(/\/sign-in\?next=%2Ftoday$/);
  });
});

test.describe("Preview badge", () => {
  test("shows only on screens that still run on sample data", async ({ page }) => {
    await page.goto("/today");
    await expect(page.getByText("Preview data").first()).toBeVisible();
    await page.goto("/chat");
    await expect(page.getByRole("heading", { level: 1, name: "Chat" })).toBeVisible();
    await expect(page.getByText("Preview data")).toHaveCount(0);
    await page.goto("/settings");
    await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
    await expect(page.getByText("Preview data")).toHaveCount(0);
  });
});
