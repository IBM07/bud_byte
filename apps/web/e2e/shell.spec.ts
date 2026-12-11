import { expect, test } from "@playwright/test";

const ROUTES: { path: string; name: string; heading?: RegExp }[] = [
  { path: "/today", name: "Today", heading: /^(Good (morning|afternoon|evening)|Still up), / },
  { path: "/chat", name: "Chat" },
  { path: "/todos", name: "To-dos" },
  { path: "/memory", name: "Memory" },
  { path: "/approvals", name: "Approvals" },
  { path: "/activity", name: "Activity" },
  { path: "/settings", name: "Settings" },
];

test.describe("app shell", () => {
  test("every route renders with its nav item marked current and no console errors", async ({ page }) => {
    const errors: string[] = [];
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    page.on("pageerror", (e) => errors.push(String(e)));

    for (const { path, name, heading } of ROUTES) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: heading ?? name })).toBeVisible();
      const nav = page.getByRole("navigation", { name: "Main" }).first();
      await expect(nav.getByRole("link", { name: new RegExp(`^${name}`) })).toHaveAttribute("aria-current", "page");
    }
    expect(errors).toEqual([]);
  });

  test("nav links navigate between screens", async ({ page }) => {
    await page.goto("/today");
    await page.getByRole("navigation", { name: "Main" }).first().getByRole("link", { name: /^Memory/ }).click();
    await expect(page).toHaveURL(/\/memory$/);
    await expect(page.getByRole("heading", { level: 1, name: "Memory" })).toBeVisible();
  });

  test("skip link moves focus to the main content", async ({ page }) => {
    await page.goto("/today", { waitUntil: "load" });
    await page.waitForLoadState("networkidle"); // hydrated: a Tab/Enter before then can be lost under load
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", { name: "Skip to content" });
    await expect(skip).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.locator("#main")).toBeFocused();
  });

  test("theme switch applies dark mode", async ({ page }) => {
    await page.goto("/today");
    await page.getByRole("radio", { name: "Dark" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/);
  });

  test("mobile shows the bottom bar and the More sheet", async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await ctx.newPage();
    await page.goto("/today");
    await page.getByRole("button", { name: /More/ }).click();
    const sheet = page.getByRole("dialog", { name: "More" });
    await expect(sheet).toBeVisible();
    await sheet.getByRole("link", { name: /^Settings/ }).click();
    await expect(page).toHaveURL(/\/settings$/);
    await ctx.close();
  });
});
