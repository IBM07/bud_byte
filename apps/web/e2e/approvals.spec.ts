import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

const card = (page: Page, name: string) => page.getByRole("article", { name });
const decided = (page: Page) => page.getByRole("region", { name: "Decided just now" });
const answers = (page: Page) => page.waitForRequest((r) => r.method() === "POST" && r.url().includes("/api/approvals/"));

test("nothing waiting says where requests show up", async ({ page }) => {
  await page.goto("/approvals");
  await expect(page.getByText("Nothing waiting for you")).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(0);
  await expect(page.getByText(/coming later/i)).toHaveCount(0);
});

test("approve sends the answer, with always allow only when ticked", async ({ page, mock }) => {
  await mock.set({ approvals: [{ id: "a1" }, { id: "a2", summary: "Open Spotify on Desk PC", detail: "App: Spotify" }] });
  await page.goto("/approvals");
  await expect(card(page, "Lock Desk PC").getByText("Windows lock screen")).toBeVisible();

  let sent = answers(page);
  await card(page, "Lock Desk PC").getByRole("button", { name: "Approve" }).click();
  expect((await sent).url()).toMatch(/\/approvals\/a1$/);
  expect((await sent).postDataJSON()).toEqual({ approve: true, always: false });
  await expect(decided(page).getByText("Approved")).toBeVisible();

  sent = answers(page);
  await card(page, "Open Spotify on Desk PC").getByRole("checkbox", { name: "Always allow this on Desk PC" }).check();
  await card(page, "Open Spotify on Desk PC").getByRole("button", { name: "Approve" }).click();
  expect((await sent).postDataJSON()).toEqual({ approve: true, always: true });
  await expect(decided(page).getByText(/always allowed from now on/)).toBeVisible();
  await expect(page.getByText("Nothing waiting for you")).toBeVisible();
});

test("deny is final", async ({ page, mock }) => {
  await mock.set({ approvals: [{ id: "a1" }] });
  await page.goto("/approvals");
  const sent = answers(page);
  await card(page, "Lock Desk PC").getByRole("button", { name: "Deny" }).click();
  expect((await sent).postDataJSON()).toEqual({ approve: false, always: false });
  await expect(decided(page).getByText("Denied")).toBeVisible();
  await expect(page.getByRole("button", { name: "Undo" })).toHaveCount(0);
});

test("a request already answered on Telegram says so", async ({ page, mock }) => {
  await mock.set({ approvals: [{ id: "a1" }] });
  await page.goto("/approvals");
  // Hold the list back, so the page still shows the request when the button is pressed.
  await page.route("**/api/approvals", (route) => route.abort());
  await mock.set({ answered: ["a1"] });
  await card(page, "Lock Desk PC").getByRole("button", { name: "Approve" }).click();
  await expect(decided(page).getByText("Already answered")).toBeVisible();
  await expect(decided(page).getByText("Approved", { exact: true })).toHaveCount(0);
});

test("a request answered on Telegram leaves the page by itself", async ({ page, mock }) => {
  await mock.set({ approvals: [{ id: "a1" }] });
  await page.goto("/approvals");
  await expect(card(page, "Lock Desk PC")).toBeVisible();
  await mock.set({ answered: ["a1"] });
  await expect(decided(page).getByText("Already answered")).toBeVisible({ timeout: 10_000 });
  await expect(card(page, "Lock Desk PC")).toHaveCount(0);
});

test("a request made on Telegram appears without a reload", async ({ page, mock }) => {
  await page.goto("/approvals");
  await expect(page.getByText("Nothing waiting for you")).toBeVisible();
  await mock.set({ addApprovals: [{ id: "a9", summary: "Mute Desk PC" }] });
  await expect(card(page, "Mute Desk PC")).toBeVisible({ timeout: 10_000 });
});

test("an expired request can't be approved", async ({ page, mock }) => {
  await mock.set({ approvals: [{ id: "a1", expires_at: new Date(Date.now() + 6_000).toISOString() }] });
  await page.goto("/approvals");
  await expect(card(page, "Lock Desk PC").getByRole("button", { name: "Approve" })).toBeVisible();
  await expect(card(page, "Lock Desk PC").getByText(/Time ran out/)).toBeVisible({ timeout: 12_000 });
  await expect(card(page, "Lock Desk PC").getByRole("button", { name: "Approve" })).toHaveCount(0);
  await card(page, "Lock Desk PC").getByRole("button", { name: "Dismiss" }).click();
  await expect(page.getByText("Nothing waiting for you")).toBeVisible();
});

test("a PC that went offline keeps the question open and says nothing ran", async ({ page, mock }) => {
  await mock.set({ approvals: [{ id: "a1", summary: "Lock Laptop", device: "Laptop" }] });
  await page.goto("/approvals");
  await card(page, "Lock Laptop").getByRole("button", { name: "Approve" }).click();
  await expect(card(page, "Lock Laptop").getByRole("alert")).toContainText("Laptop is offline");
  await expect(card(page, "Lock Laptop").getByRole("button", { name: "Approve" })).toBeEnabled();
  await expect(decided(page)).toHaveCount(0);
});

test("an answer that didn't get through can be given again", async ({ page, mock }) => {
  await mock.set({ approvals: [{ id: "a1" }], failPcWrites: true });
  await page.goto("/approvals");
  await card(page, "Lock Desk PC").getByRole("button", { name: "Approve" }).click();
  await expect(card(page, "Lock Desk PC").getByRole("alert")).toBeVisible();
  await mock.set({ failPcWrites: false });
  await card(page, "Lock Desk PC").getByRole("button", { name: "Approve" }).click();
  await expect(decided(page).getByText("Approved")).toBeVisible();
});

test("an account without PC control is told so", async ({ page, mock }) => {
  await mock.set({ pcControl: false });
  await page.goto("/approvals");
  await expect(page.getByText("Controlling a PC isn't open for your account yet")).toBeVisible();
});
