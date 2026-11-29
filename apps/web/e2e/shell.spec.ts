import { expect, test } from "./fixtures";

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
    await page.goto("/today");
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

  test("theme switch is one tab stop; arrow keys move and select", async ({ page }) => {
    await page.goto("/settings");
    const group = page.getByRole("main").getByRole("radiogroup", { name: "Theme" });
    const radio = (name: string) => group.getByRole("radio", { name });
    await radio("Light").click();
    await expect(radio("Light")).toBeChecked();
    // Only the checked option is in the tab order.
    await expect(radio("Light")).toHaveAttribute("tabindex", "0");
    await expect(radio("System")).toHaveAttribute("tabindex", "-1");
    await expect(radio("Dark")).toHaveAttribute("tabindex", "-1");

    await radio("Light").focus();
    await page.keyboard.press("ArrowRight");
    await expect(radio("System")).toBeFocused();
    await expect(radio("System")).toBeChecked();
    await page.keyboard.press("End");
    await expect(radio("Dark")).toBeFocused();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await page.keyboard.press("ArrowRight"); // wraps
    await expect(radio("Light")).toBeChecked();
    await page.keyboard.press("ArrowLeft"); // wraps back
    await expect(radio("Dark")).toBeChecked();
    await page.keyboard.press("Alt+ArrowRight"); // the browser's Forward, not ours
    await expect(radio("Dark")).toBeChecked();
  });
});

test.describe("app shell on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("shows the bottom bar and the More sheet", async ({ page }) => {
    await page.goto("/today");
    await page.getByRole("button", { name: /More/ }).click();
    const sheet = page.getByRole("dialog", { name: "More" });
    await expect(sheet).toBeVisible();
    await sheet.getByRole("link", { name: /^Settings/ }).click();
    await expect(page).toHaveURL(/\/settings$/);
  });
});
