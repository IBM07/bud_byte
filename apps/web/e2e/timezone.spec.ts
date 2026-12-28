import { expect, test } from "./fixtures";

// The mock account starts on Europe/London. A browser in another zone saves its own zone,
// and times are then shown in it.
test.describe("Time zone", () => {
  test.use({ timezoneId: "Asia/Dubai" });

  test("the browser's time zone is saved and chat times follow it", async ({ page, mock }) => {
    const sent = new Date(Date.UTC(2026, 0, 15, 9, 5)).toISOString();
    await mock.set({ messages: [{ id: "m1", role: "user", text: "morning check", at: sent, channel: "telegram" }] });

    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    // 09:05 UTC is 1:05 pm in Dubai (UTC+4), not 9:05 am London time.
    await expect(log.getByText("1:05 pm, via Telegram")).toBeVisible();
    expect((await mock.me()).timezone).toBe("Asia/Dubai");
  });
});

test.describe("Time zone already saved", () => {
  test.use({ timezoneId: "Europe/London" });

  test("nothing is sent when the saved zone matches the browser", async ({ page, mock }) => {
    const patches: string[] = [];
    page.on("request", (r) => {
      if (r.method() === "PATCH" && r.url().endsWith("/api/me")) patches.push(r.url());
    });
    await page.goto("/chat");
    await expect(page.getByRole("log", { name: "Conversation" })).toBeVisible();
    expect(patches).toEqual([]);
    expect((await mock.me()).timezone).toBe("Europe/London");
  });
});

test.describe("Time zone never confirmed", () => {
  test.use({ timezoneId: "Europe/London" });

  test("a matching zone is still sent once, so the account counts as confirmed", async ({ page, mock }) => {
    await mock.set({ timezoneConfirmed: false });
    const saved = page.waitForRequest((r) => r.method() === "PATCH" && r.url().endsWith("/api/me"));
    await page.goto("/chat");
    expect((await saved).postDataJSON()).toEqual({ timezone: "Europe/London" });
  });
});
