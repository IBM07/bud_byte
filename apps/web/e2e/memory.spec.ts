import { expect, test } from "@playwright/test";

test.describe("Memory", () => {
  test("search narrows the list and marks matches", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await expect(main.getByRole("article")).toHaveCount(9);
    await main.getByLabel("Search memories").fill("sam");
    await expect(main.getByRole("article")).toHaveCount(1);
    await expect(main.getByText('1 memory matching "sam"')).toBeVisible();
    await expect(main.getByRole("article").locator("mark")).toHaveText("Sam");
  });

  test("filters by kind and shows unverified memories", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("radio", { name: /People/ }).click();
    await expect(main.getByRole("article")).toHaveCount(2);
    await main.getByRole("radio", { name: /Unverified/ }).click();
    await expect(main.getByRole("article")).toHaveCount(1);
    await expect(main.getByText(/Never used to approve actions/)).toBeVisible();
  });

  test("forget removes a memory and Undo brings it back", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    const card = main.getByRole("article", { name: /good printer/ });
    await card.getByRole("button", { name: "Forget memory" }).click();
    await expect(card).toHaveCount(0);
    await page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Undo" }).click();
    await expect(main.getByRole("article", { name: /good printer/ })).toBeVisible();
  });

  test("pinning toggles state", async ({ page }) => {
    await page.goto("/memory");
    const card = page.getByRole("main").getByRole("article", { name: /passport/ });
    await card.getByRole("button", { name: "Pin memory" }).click();
    await expect(card.getByRole("button", { name: "Unpin memory" })).toHaveAttribute("aria-pressed", "true");
  });

  test("a memory can be edited inline", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("article", { name: /good printer/ }).getByRole("button", { name: "Edit memory" }).click();
    const field = main.getByRole("textbox", { name: "Edit memory" });
    await field.fill("The good printer is on the 3rd floor.");
    await field.press("Enter");
    await expect(main.getByRole("article", { name: /3rd floor/ })).toBeVisible();
  });

  test("BudByte's profile suggestion shows a diff and can be accepted", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("tab", { name: /Profile/ }).click();
    await expect(main.getByRole("heading", { name: "BudByte suggests an update" })).toBeVisible();
    await expect(main.getByText("2 added, 2 removed", { exact: true })).toBeVisible();
    await main.getByRole("button", { name: "Accept change" }).click();
    await expect(main.getByRole("heading", { name: "BudByte suggests an update" })).toHaveCount(0);
    await expect(main.getByText("Gentle tone. Nothing after 21:00.", { exact: true })).toBeVisible();
    await expect(main.getByText("Accepted BudByte's suggestion")).toBeVisible();
  });

  test("editing the profile goes through a review diff", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("tab", { name: /Profile/ }).click();
    await main.getByRole("button", { name: "Edit profile" }).click();
    const editor = main.getByLabel("Edit your profile");
    await editor.press("ControlOrMeta+End");
    await editor.pressSequentially("\n- Prefers mornings for calls.");
    await main.getByRole("button", { name: "Review changes" }).click();
    await expect(main.getByText("1 added, 0 removed", { exact: true })).toBeVisible();
    await main.getByRole("button", { name: "Save changes" }).click();
    await expect(main.getByRole("listitem").filter({ hasText: /^Prefers mornings for calls\.$/ })).toBeVisible();
  });
});
