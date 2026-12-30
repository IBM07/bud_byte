import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

/*
 * Next keeps visited pages alive in the background, with their state. Coming back must show what
 * changed meanwhile (live issue 33), without losing what the user was doing there.
 */

const open = (page: Page, name: string) =>
  page.getByRole("navigation", { name: "Main" }).first().getByRole("link", { name: new RegExp(`^${name}`) }).click();

/** Leave for the chat and wait until it is there, so the old page is really in the background. */
const leave = async (page: Page) => {
  await open(page, "Chat");
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByRole("main").getByRole("textbox")).toBeVisible();
};

/** The window gets the focus back, as after switching from another app. */
const focusWindow = (page: Page) => page.evaluate(() => window.dispatchEvent(new Event("focus")));

const NEW_MEMORY = { id: "mem-new", content: "The spare key is under the blue pot." };
const toasts = (page: Page) => page.getByRole("region", { name: /Notifications/ });
const card = (page: Page, name: RegExp) => page.getByRole("main").getByRole("article", { name });

test.describe("Memory shows what changed meanwhile", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/memory");
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(9);
  });

  test("a memory saved while away is there on return, and the search is kept", async ({ page, mock }) => {
    await page.getByLabel("Search memories").fill("the");
    await expect(page.getByText(/matching "the"/)).toBeVisible();
    await leave(page);
    await mock.set({ addMemories: [NEW_MEMORY] });
    await open(page, "Memory");
    await expect(page.getByLabel("Search memories")).toHaveValue("the");
    // Without the search: the search asks the server by itself, so it would hide an old list.
    await page.getByRole("button", { name: "Clear search" }).click();
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(10);
  });

  test("a memory saved elsewhere appears when the window gets the focus", async ({ page, mock }) => {
    await mock.set({ addMemories: [NEW_MEMORY] });
    await focusWindow(page);
    await expect(card(page, /spare key/)).toBeVisible();
  });

  test("an open edit is kept, even when the memory is gone from the fresh list", async ({ page, mock }) => {
    await card(page, /good printer/).getByRole("button", { name: "Edit memory" }).click();
    const field = page.getByRole("textbox", { name: "Edit memory" });
    await field.fill("The good printer is on the 3rd floor.");
    await mock.set({ hiddenFromList: ["mem-5"], addMemories: [NEW_MEMORY] });
    await focusWindow(page);
    await expect(card(page, /spare key/)).toBeVisible();
    await expect(field).toHaveValue("The good printer is on the 3rd floor.");
  });

  test("a forget that waits for Undo stays hidden, and Undo still works", async ({ page, mock }) => {
    await card(page, /good printer/).getByRole("button", { name: "Forget memory" }).click();
    await mock.set({ addMemories: [NEW_MEMORY] }); // the server still has the printer
    await focusWindow(page);
    await expect(card(page, /spare key/)).toBeVisible();
    await expect(card(page, /good printer/)).toHaveCount(0);
    await toasts(page).getByRole("button", { name: "Undo" }).click();
    await expect(card(page, /good printer/)).toBeVisible();
  });

  test("a forget sent while leaving does not come back with a list from before it", async ({ page, mock }) => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route("**/api/memories/mem-5**", async (route) => {
      await gate;
      await route.continue().catch(() => {});
    });
    await card(page, /good printer/).getByRole("button", { name: "Forget memory" }).click();
    await leave(page);
    await mock.set({ addMemories: [NEW_MEMORY] });
    await open(page, "Memory");
    await expect(card(page, /spare key/)).toBeVisible();
    await expect(card(page, /good printer/)).toHaveCount(0);
    release();
  });

  test("a pin that is still being saved is not undone by a fresh list", async ({ page, mock }) => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route("**/api/memories/mem-3", async (route) => {
      await gate;
      await route.continue();
    });
    await card(page, /passport/).getByRole("button", { name: "Pin memory" }).click();
    await mock.set({ addMemories: [NEW_MEMORY] });
    await focusWindow(page);
    await expect(card(page, /spare key/)).toBeVisible();
    await expect(card(page, /passport/).getByRole("button", { name: "Unpin memory" })).toBeVisible();
    release();
  });

  test("a card opened for editing starts from the newest text", async ({ page, mock }) => {
    await leave(page);
    await mock.set({ memories: [], addMemories: [{ id: "mem-5", content: "The good printer moved to the attic." }] });
    await open(page, "Memory");
    await card(page, /attic/).getByRole("button", { name: "Edit memory" }).click();
    await expect(page.getByRole("textbox", { name: "Edit memory" })).toHaveValue("The good printer moved to the attic.");
  });

  test("a failed delete brings the card back in a search typed meanwhile", async ({ page, mock }) => {
    const box = page.getByLabel("Search memories");
    await box.fill("landlord payment");
    const rent = card(page, /Rent goes out/);
    await rent.getByRole("button", { name: "Forget memory" }).click();
    await mock.set({ failMemoryWrites: true });
    const answered = page.waitForResponse((r) => r.url().includes("/api/memories/search") && r.url().includes("paying"));
    await box.fill("landlord paying");
    await answered;
    await toasts(page).getByRole("button", { name: "Dismiss" }).click();
    await expect(rent).toBeVisible();
  });

  test("a search answer from before the delete does not show the forgotten card", async ({ page }) => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route("**/api/memories/mem-4**", async (route) => {
      await gate;
      await route.continue();
    });
    const box = page.getByLabel("Search memories");
    await box.fill("landlord payment");
    const rent = card(page, /Rent goes out/);
    await rent.getByRole("button", { name: "Forget memory" }).click();
    await toasts(page).getByRole("button", { name: "Dismiss" }).click(); // the delete is on its way
    await box.fill("landlord paying");
    await expect(page.getByText(/matching "landlord paying"/)).toBeVisible();
    await expect(page.getByText("Searching by meaning")).toHaveCount(0);
    await expect(rent).toHaveCount(0);
    release();
  });
});

test.describe("The profile shows what changed meanwhile", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/memory");
    await page.getByRole("tab", { name: /Profile/ }).click();
  });

  test("a change made elsewhere is there on return, and so is the badge", async ({ page, mock }) => {
    await expect(page.getByRole("tab", { name: /1 suggestion/ })).toBeVisible();
    await leave(page);
    await mock.set({ bumpProfileVersion: true, proposal: null });
    await open(page, "Memory");
    await expect(page.getByText("Changed somewhere else.", { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "BudByte suggests an update" })).toHaveCount(0);
    await expect(page.getByRole("tab", { name: /1 suggestion/ })).toHaveCount(0);
  });

  test("a draft is kept; the fresh text shows after Cancel", async ({ page, mock }) => {
    await page.getByRole("button", { name: "Edit profile" }).click();
    const editor = page.getByLabel("Edit your profile");
    await editor.fill("my own words");
    await leave(page);
    await mock.set({ bumpProfileVersion: true });
    const fresh = page.waitForResponse((r) => r.url().includes("/memory") && r.ok());
    await open(page, "Memory");
    await fresh;
    await expect(editor).toHaveValue("my own words");
    await page.getByRole("button", { name: "Cancel" }).click();
    await expect(page.getByText("Changed somewhere else.", { exact: true })).toBeVisible();
  });
});

test.describe("To-dos show what changed meanwhile", () => {
  const NEW_TODO = { id: "c-new", title: "Collect the parcel" };

  test("the board shows a to-do added while away", async ({ page, mock }) => {
    await page.goto("/todos");
    await leave(page);
    await mock.set({ addCommitments: [NEW_TODO] });
    await open(page, "To-dos");
    await expect(page.getByRole("main").getByText("Collect the parcel")).toBeVisible();
  });

  test("the focus brings a new to-do, and keeps a change that is being saved", async ({ page, mock }) => {
    await page.goto("/todos");
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route("**/api/commitments/c1", async (route) => {
      await gate;
      await route.continue();
    });
    const done = page.getByRole("main").getByRole("region", { name: "Done", exact: true });
    await page.getByRole("checkbox", { name: 'Mark "Call Sam about the weekend" as done' }).click();
    await expect(done.getByText("Call Sam about the weekend")).toBeVisible();
    await mock.set({ addCommitments: [NEW_TODO] });
    await focusWindow(page);
    await expect(page.getByRole("main").getByText("Collect the parcel")).toBeVisible();
    await expect(done.getByText("Call Sam about the weekend")).toBeVisible();
    release();
  });

  test("Today shows a to-do added while away", async ({ page, mock }) => {
    await page.goto("/today");
    await expect(page.getByRole("checkbox", { name: /Call Sam about the weekend/ })).toBeVisible();
    await leave(page);
    await mock.set({ addCommitments: [{ ...NEW_TODO, due_at: new Date().toISOString(), due_kind: "datetime" }] });
    await open(page, "Today");
    await expect(page.getByRole("checkbox", { name: /Collect the parcel/ })).toBeVisible();
  });
});

test("a list from before Undo does not bring the next repeat back", async ({ page }) => {
  await page.goto("/todos");
  const main = page.getByRole("main");
  const column = (name: string) => main.getByRole("region", { name, exact: true });
  await page.getByRole("checkbox", { name: 'Mark "Water the plants" as done' }).click();
  await expect(column("Upcoming").getByText("Water the plants")).toBeVisible();
  let release!: () => void;
  const gate = new Promise<void>((r) => (release = r));
  let read!: () => void;
  const wasRead = new Promise<void>((r) => (read = r));
  await page.route("**/todos?_rsc=**", async (route) => {
    const old = await route.fetch();
    read();
    await gate;
    await route.fulfill({ response: old });
  });
  await focusWindow(page);
  await wasRead;
  await toasts(page).getByRole("button", { name: "Undo" }).click();
  await expect(column("Upcoming").getByText("Water the plants")).toHaveCount(0);
  const late = page.waitForResponse((r) => r.url().includes("/todos?_rsc="));
  release();
  await (await late).finished();
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
  await expect(column("Upcoming").getByText("Water the plants")).toHaveCount(0);
});

test.describe("Settings show what changed meanwhile", () => {
  const nudges = (tone: string) => ({
    quiet_start: "22:30", quiet_end: "08:00", tone, channel: "telegram", max_per_day: 8,
    checkin_enabled: true, checkin_time: "08:30", paused_until: null,
  });

  test("nudge settings changed elsewhere are there on return", async ({ page, mock }) => {
    await page.goto("/settings");
    await expect(page.getByRole("radio", { name: "Gentle" })).toBeChecked();
    await leave(page);
    await mock.set({ nudges: nudges("direct") });
    await open(page, "Settings");
    await expect(page.getByRole("radio", { name: "Direct" })).toBeChecked();
  });

  test("unsaved nudge edits are kept", async ({ page, mock }) => {
    await page.goto("/settings");
    await page.getByRole("radio", { name: "Playful" }).check();
    await leave(page);
    await mock.set({ nudges: nudges("direct") });
    const fresh = page.waitForResponse((r) => r.url().includes("/settings") && r.ok());
    await open(page, "Settings");
    await fresh;
    await expect(page.getByRole("radio", { name: "Playful" })).toBeChecked();
    await expect(page.getByText("You have unsaved changes.")).toBeVisible();
    // The copy that waited is older than what is saved now.
    await page.getByRole("button", { name: /^Save/ }).click();
    await expect(toasts(page).getByText(/saved/i).first()).toBeVisible();
    await expect(page.getByRole("radio", { name: "Playful" })).toBeChecked();
  });
});
