import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

const section = (page: Page) => page.getByRole("region", { name: "Devices" });
const row = (page: Page, name: string) => section(page).getByRole("listitem").filter({ hasText: name });

const typeCode = async (page: Page, code: string) => {
  await section(page).getByRole("button", { name: "Pair a new device" }).click();
  await page.getByRole("dialog").getByLabel("Code from your PC").fill(code);
  await page.getByRole("dialog").getByRole("button", { name: "Continue" }).click();
};

test("pause and resume survive a reload, also for an offline PC", async ({ page }) => {
  await page.goto("/settings");
  await expect(section(page).getByText("Preview only")).toHaveCount(0);
  await page.getByRole("button", { name: "Pause Laptop" }).click();
  await expect(row(page, "Laptop").getByText("Paused: BudByte won't act on it")).toBeVisible();
  await page.reload();
  await expect(row(page, "Laptop").getByText("Paused: BudByte won't act on it")).toBeVisible();
  await page.getByRole("button", { name: "Resume Laptop" }).click();
  await expect(row(page, "Laptop").getByText("Online")).toBeVisible();
});

test("removing asks first and survives a reload", async ({ page }) => {
  await page.goto("/settings");
  await page.getByRole("button", { name: "Remove Laptop" }).click();
  const confirm = page.getByRole("alertdialog", { name: "Remove Laptop?" });
  await expect(confirm.getByRole("button", { name: "Cancel" })).toBeFocused();
  await confirm.getByRole("button", { name: "Remove device" }).click();
  await expect(row(page, "Laptop")).toHaveCount(0);
  await page.reload();
  await expect(row(page, "Desk PC")).toBeVisible();
  await expect(row(page, "Laptop")).toHaveCount(0);
});

test("a change that fails is not shown as done", async ({ page, mock }) => {
  await page.goto("/settings");
  await mock.set({ failPcWrites: true });
  await page.getByRole("button", { name: "Pause Desk PC" }).click();
  await expect(page.getByRole("region", { name: /Notifications/ }).getByText("Couldn't pause Desk PC")).toBeVisible();
  await expect(row(page, "Desk PC").getByText("Online")).toBeVisible();
});

test("what runs without asking is listed and can be taken back", async ({ page }) => {
  await page.goto("/settings");
  await expect(row(page, "Desk PC").getByText("Runs without asking: lock, open Spotify")).toBeVisible();
  await page.getByRole("button", { name: "Ask every time on Desk PC" }).click();
  await expect(row(page, "Desk PC").getByText(/Runs without asking/)).toHaveCount(0);
  await page.reload();
  await expect(row(page, "Desk PC")).toBeVisible();
  await expect(row(page, "Desk PC").getByText(/Runs without asking/)).toHaveCount(0);
});

test("pairing with the right number adds the PC", async ({ page }) => {
  await page.goto("/settings");
  await typeCode(page, "abcdefgh"); // lower case, no dash
  const dialog = page.getByRole("dialog", { name: "Which number does Studio PC show?" });
  await dialog.getByRole("button", { name: "47" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(row(page, "Studio PC")).toBeVisible();
  await page.reload();
  await expect(row(page, "Studio PC")).toBeVisible();
});

test("a wrong number pairs nothing and asks for a new code", async ({ page }) => {
  await page.goto("/settings");
  await typeCode(page, "/pair ABCD-EFGH"); // copied from the PC as it stands there
  await page.getByRole("dialog").getByRole("button", { name: "12" }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("new code");
  await expect(page.getByRole("dialog").getByLabel("Code from your PC")).toHaveValue("");
  await page.keyboard.press("Escape");
  await expect(row(page, "Studio PC")).toHaveCount(0);
});

test("an unknown code says so", async ({ page }) => {
  await page.goto("/settings");
  await typeCode(page, "WXYZ-2345");
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("doesn't match");
});

test("without a PC the section explains how to start", async ({ page, mock }) => {
  await mock.set({ devices: [] });
  await page.goto("/settings");
  await expect(section(page).getByText("No PC paired yet")).toBeVisible();
});

test("an account without PC control can't pair", async ({ page, mock }) => {
  await mock.set({ pcControl: false });
  await page.goto("/settings");
  await expect(section(page).getByText("Controlling a PC isn't open for your account yet")).toBeVisible();
  await expect(section(page).getByRole("button", { name: "Pair a new device" })).toHaveCount(0);
});
