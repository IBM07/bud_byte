import { expect, test } from "./fixtures";

// Approving, denying and expiry get their tests back with real requests, in Phase 6.
test("Approvals says it comes later and shows no made-up requests", async ({ page }) => {
  await page.goto("/approvals");
  await expect(page.getByText(/Coming later, with the desktop app/)).toBeVisible();
  await expect(page.getByText("Nothing waiting for you")).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Approve" })).toHaveCount(0);
});
