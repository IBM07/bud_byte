import { expect, test } from "@playwright/test";

test.describe("Approvals", () => {
  test("each request shows what will happen, its risk and a countdown", async ({ page }) => {
    await page.goto("/approvals");
    const vlc = page.getByRole("article", { name: "Install VLC media player" });
    await expect(vlc.getByText("Review carefully")).toBeVisible();
    await expect(vlc.getByText("winget install --exact --id VideoLAN.VLC")).toBeVisible();
    await expect(vlc.getByText(/Expires in \d+:\d\d/)).toBeVisible();
    await expect(page.getByRole("article", { name: /Open Figma/ }).getByText("Low risk")).toBeVisible();
  });

  test("approving moves the request to Decided", async ({ page }) => {
    await page.goto("/approvals");
    const figma = page.getByRole("article", { name: /Open Figma/ });
    await figma.getByLabel("Always allow this on Desk PC").check();
    await figma.getByRole("button", { name: "Approve" }).click();
    await expect(figma).toHaveCount(0);
    const decided = page.getByRole("region", { name: "Decided just now" });
    await expect(decided.getByText("Open Figma and the landing page file")).toBeVisible();
    await expect(decided.getByText("Approved")).toBeVisible();
    await expect(page.getByText("1 request", { exact: true })).toBeVisible();
  });

  test("denying can be undone", async ({ page }) => {
    await page.goto("/approvals");
    await page.getByRole("article", { name: "Install VLC media player" }).getByRole("button", { name: "Deny" }).click();
    await expect(page.getByRole("article", { name: "Install VLC media player" })).toHaveCount(0);
    await page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Undo" }).click();
    await expect(page.getByRole("article", { name: "Install VLC media player" })).toBeVisible();
  });

  test("unanswered requests expire and can't be approved", async ({ page }) => {
    await page.clock.install();
    await page.goto("/approvals");
    const vlc = page.getByRole("article", { name: "Install VLC media player" });
    await expect(vlc.getByText(/Expires in \d+:\d\d/)).toBeVisible();
    await page.clock.fastForward("16:00");
    await expect(vlc.getByText("This request timed out, so BudByte didn't do it.")).toBeVisible();
    await expect(vlc.getByRole("button", { name: "Approve" })).toHaveCount(0);
    await expect(page.getByText("Nothing waiting", { exact: true })).toBeVisible();
  });
});
