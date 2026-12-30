import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

const toasts = (page: Page) => page.getByRole("region", { name: /Notifications/ });

test.describe("Memory", () => {
  test("follows next_cursor so a list longer than one page is complete", async ({ page, mock }) => {
    await mock.set({ memoryPageCap: 4 }); // 9 seeded memories arrive as 4 + 4 + 1
    await page.goto("/memory");
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(9);
  });

  test("says so when the list was cut at the paging cap, and not otherwise", async ({ page, mock }) => {
    await page.goto("/memory");
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(9);
    await expect(page.getByRole("note")).toHaveCount(0);
    const now = Date.now();
    const many = Array.from({ length: 12 }, (_, i) => ({
      id: `bulk-${i}`, kind: "fact", content: `Bulk memory ${i}`, source: "web", trust: "trusted", strength: 0.9,
      pinned: false, created_at: new Date(now - i * 60_000).toISOString(), last_recalled_at: null,
    }));
    await mock.set({ memories: many, memoryPageCap: 1 }); // 12 one-item pages: the 10-page cap cuts it
    await page.goto("/memory");
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(10);
    await expect(page.getByRole("note")).toHaveText("Showing your newest 5,000 memories. Search finds the rest.");
  });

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
    await expect(main.getByText(/You told me Priya wants drafts on Thursdays/).last()).toBeVisible();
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

  test("lists what the API holds, strongest and pinned first", async ({ page }) => {
    await page.goto("/memory");
    const cards = page.getByRole("main").getByRole("article");
    await expect(cards).toHaveCount(9);
    await expect(cards.first()).toHaveAccessibleName(/Sam's birthday/);
    await expect(page.getByText("Preview data")).toHaveCount(0);
  });

  test("a pin is saved on the server", async ({ page }) => {
    await page.goto("/memory");
    await page.getByRole("article", { name: /passport/ }).getByRole("button", { name: "Pin memory" }).click();
    await page.reload();
    await expect(page.getByRole("article", { name: /passport/ }).getByRole("button", { name: "Unpin memory" })).toHaveAttribute("aria-pressed", "true");
  });

  test("an edit is saved on the server", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("article", { name: /good printer/ }).getByRole("button", { name: "Edit memory" }).click();
    const field = main.getByRole("textbox", { name: "Edit memory" });
    await field.fill("The good printer is on the 3rd floor.");
    await field.press("Enter");
    await expect(toasts(page).getByText("Memory updated")).toBeVisible();
    await page.reload();
    await expect(page.getByRole("article", { name: /3rd floor/ })).toBeVisible();
  });

  /** DELETE requests the page sends, by memory id. */
  const watchDeletes = (page: Page) => {
    const sent: string[] = [];
    page.on("request", (req) => {
      if (req.method() === "DELETE" && req.url().includes("/api/memories/")) sent.push(req.url().split("/").pop() ?? "");
    });
    return sent;
  };

  test("forgetting deletes it for good once the toast closes", async ({ page }) => {
    await page.goto("/memory");
    const sent = watchDeletes(page);
    await page.getByRole("article", { name: /good printer/ }).getByRole("button", { name: "Forget memory" }).click();
    await expect(toasts(page).getByText("Forgotten", { exact: true })).toBeVisible();
    await expect(page.getByRole("article", { name: /good printer/ })).toHaveCount(0);
    expect(sent).toEqual([]); // still undoable: nothing sent yet
    const deleted = page.waitForResponse((r) => r.request().method() === "DELETE");
    await toasts(page).getByRole("button", { name: "Dismiss" }).click();
    await deleted;
    await page.reload();
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(8);
    await expect(page.getByRole("article", { name: /good printer/ })).toHaveCount(0);
  });

  test("Undo after forgetting sends nothing and keeps the memory as it was", async ({ page }) => {
    await page.goto("/memory");
    const sent = watchDeletes(page);
    const desks = page.getByRole("article", { name: /standing desks/ });
    await desks.getByRole("button", { name: "Forget memory" }).click();
    await toasts(page).getByRole("button", { name: "Undo" }).click();
    await expect(desks).toBeVisible();
    await expect(desks.getByText(/Unverified/)).toBeVisible(); // still untrusted, not promoted
    await expect(desks.getByText("Learned 25 days ago from Telegram")).toBeVisible(); // same date and source
    await page.reload();
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(9);
    await expect(desks.getByText(/Unverified/)).toBeVisible();
    expect(sent).toEqual([]);
  });

  test("leaving the page sends the pending delete", async ({ page }) => {
    await page.goto("/memory");
    await page.getByRole("article", { name: /good printer/ }).getByRole("button", { name: "Forget memory" }).click();
    const deleted = page.waitForRequest((r) => r.method() === "DELETE" && r.url().endsWith("/api/memories/mem-5?later=true"));
    await page.getByRole("navigation", { name: "Main" }).first().getByRole("link", { name: /^Chat/ }).click();
    await deleted;
  });

  test("a delete that fails brings the card back with the reason", async ({ page, mock }) => {
    await page.goto("/memory");
    await page.getByRole("article", { name: /good printer/ }).getByRole("button", { name: "Forget memory" }).click();
    await mock.set({ failMemoryWrites: true });
    await toasts(page).getByRole("button", { name: "Dismiss" }).click();
    await expect(page.getByRole("article", { name: /good printer/ })).toBeVisible();
    await expect(toasts(page).getByText("Couldn't save that change", { exact: true })).toBeVisible();
  });

  test("a delete flushed early takes its Undo toast with it", async ({ page }) => {
    await page.goto("/memory");
    await page.getByRole("article", { name: /good printer/ }).getByRole("button", { name: "Forget memory" }).click();
    await expect(toasts(page).getByRole("button", { name: "Undo" })).toBeVisible();
    const deleted = page.waitForRequest((r) => r.method() === "DELETE" && r.url().endsWith("/api/memories/mem-5?later=true"));
    // A phone sends the tab to the background: the delete goes out, so Undo can no longer work.
    await page.evaluate(() => {
      Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await deleted;
    await expect(toasts(page).getByRole("button", { name: "Undo" })).toHaveCount(0);
  });

  test("Undo on a search hit past the list limit puts it back as a hit only", async ({ page, mock }) => {
    await mock.set({ hiddenFromList: ["mem-4"] });
    await page.goto("/memory");
    const main = page.getByRole("main");
    const box = main.getByLabel("Search memories");
    await box.fill("landlord payment");
    const rent = main.getByRole("article", { name: /Rent goes out/ });
    await rent.getByRole("button", { name: "Forget memory" }).click();
    await expect(rent).toHaveCount(0);
    await toasts(page).getByRole("button", { name: "Undo" }).click();
    await expect(rent).toBeVisible();
    await main.getByRole("button", { name: "Clear search" }).click();
    await expect(main.getByRole("article")).toHaveCount(8); // it was never in the loaded list
  });

  test("a failed delete of a search hit past the list limit restores it as a hit only", async ({ page, mock }) => {
    await mock.set({ hiddenFromList: ["mem-4"] });
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByLabel("Search memories").fill("landlord payment");
    const rent = main.getByRole("article", { name: /Rent goes out/ });
    await rent.getByRole("button", { name: "Forget memory" }).click();
    await mock.set({ failMemoryWrites: true });
    await toasts(page).getByRole("button", { name: "Dismiss" }).click();
    await expect(rent).toBeVisible();
    await main.getByRole("button", { name: "Clear search" }).click();
    await expect(main.getByRole("article")).toHaveCount(8);
  });

  test("a later search answer cannot bring back a memory that is being forgotten", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    const box = main.getByLabel("Search memories");
    await box.fill("landlord payment");
    const rent = main.getByRole("article", { name: /Rent goes out/ });
    await rent.getByRole("button", { name: "Forget memory" }).click();
    await expect(rent).toHaveCount(0);
    const answered = page.waitForResponse((r) => r.url().includes("/api/memories/search") && r.url().includes("paying"));
    await box.fill("landlord paying"); // the server still has it, so it answers with it
    await answered;
    await expect(main.getByText("Searching by meaning")).toHaveCount(0);
    await expect(rent).toHaveCount(0);
  });

  test("a stuck search does not hide the empty state", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    await page.route("**/api/memories/search**", async (route) => {
      await gate;
      await route.continue().catch(() => {});
    });
    const box = main.getByLabel("Search memories");
    await box.fill("zzz");
    await page.waitForRequest((r) => r.url().includes("/api/memories/search"));
    await box.fill("zz"); // too short to search: the request above is dropped
    release();
    await expect(main.getByText('Nothing matches "zz"')).toBeVisible();
    await expect(main.getByText("Searching by meaning")).toHaveCount(0);
  });

  test("a memory past the list limit is still found, and can be pinned", async ({ page, mock }) => {
    await mock.set({ hiddenFromList: ["mem-4"] });
    await page.goto("/memory");
    const main = page.getByRole("main");
    await expect(main.getByRole("article", { name: /Rent goes out/ })).toHaveCount(0);
    await main.getByLabel("Search memories").fill("landlord payment");
    const rent = main.getByRole("article", { name: /Rent goes out/ });
    await expect(rent).toBeVisible();
    await rent.getByRole("button", { name: "Pin memory" }).click();
    await expect(rent.getByRole("button", { name: "Unpin memory" })).toHaveAttribute("aria-pressed", "true");
  });

  test("a failed change rolls back and says so", async ({ page, mock }) => {
    await page.goto("/memory");
    await mock.set({ failMemoryWrites: true });
    const card = page.getByRole("article", { name: /passport/ });
    await card.getByRole("button", { name: "Pin memory" }).click();
    await expect(toasts(page).getByText("Couldn't save that change", { exact: true })).toBeVisible();
    await expect(card.getByRole("button", { name: "Pin memory" })).toHaveAttribute("aria-pressed", "false");
  });

  test("search also finds memories by meaning", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByLabel("Search memories").fill("landlord payment");
    await expect(main.getByRole("heading", { name: "Closest matches" })).toBeVisible();
    await expect(main.getByRole("article", { name: /Rent goes out/ })).toBeVisible();
    // Nothing here contains those words, so only the meaning match is on screen.
    await expect(main.getByRole("article")).toHaveCount(1);
  });

  test("search asks the server only from three characters", async ({ page }) => {
    await page.goto("/memory");
    const asked: string[] = [];
    page.on("request", (req) => {
      if (req.url().includes("/api/memories/search")) asked.push(new URL(req.url()).searchParams.get("q") ?? "");
    });
    const box = page.getByRole("main").getByLabel("Search memories");
    await box.fill("sa");
    // The count line proves the page is interactive and the two-letter query was applied.
    await expect(page.getByRole("main").getByText(/matching "sa"/)).toBeVisible();
    const request = page.waitForRequest((req) => req.url().includes("/api/memories/search"));
    await box.fill("sam");
    await request;
    expect(asked).toEqual(["sam"]);
  });

  test("no memories yet has a warm empty state", async ({ page, mock }) => {
    await mock.set({ memories: [] });
    await page.goto("/memory");
    await expect(page.getByRole("main").getByText("Tell BudByte something to remember, on Telegram or in Chat.")).toBeVisible();
  });

  test("saving the profile keeps the new version", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("tab", { name: /Profile/ }).click();
    await main.getByRole("button", { name: "Edit profile" }).click();
    const editor = main.getByLabel("Edit your profile");
    await editor.press("ControlOrMeta+End");
    await editor.pressSequentially("\n- Likes mornings.");
    await main.getByRole("button", { name: "Review changes" }).click();
    await main.getByRole("button", { name: "Save changes" }).click();
    await expect(toasts(page).getByText("Profile saved")).toBeVisible();
    // A second save right away works: the page holds the version the server returned.
    await main.getByRole("button", { name: "Edit profile" }).click();
    await editor.press("ControlOrMeta+End");
    await editor.pressSequentially("\n- Hates meetings.");
    await main.getByRole("button", { name: "Review changes" }).click();
    await main.getByRole("button", { name: "Save changes" }).click();
    await page.reload();
    await main.getByRole("tab", { name: /Profile/ }).click();
    await expect(main.getByRole("listitem").filter({ hasText: /^Hates meetings\.$/ })).toBeVisible();
  });

  test("a profile changed elsewhere is a conflict, and the draft is kept", async ({ page, mock }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("tab", { name: /Profile/ }).click();
    await main.getByRole("button", { name: "Edit profile" }).click();
    const editor = main.getByLabel("Edit your profile");
    await editor.press("ControlOrMeta+End");
    await editor.pressSequentially("\n- Likes mornings.");
    await main.getByRole("button", { name: "Review changes" }).click();
    await mock.set({ bumpProfileVersion: true });
    await main.getByRole("button", { name: "Save changes" }).click();
    await expect(toasts(page).getByText("Your profile changed somewhere else. Reload to see the latest.")).toBeVisible();
    await expect(editor).toHaveValue(/Likes mornings\./);
  });

  test("editing the profile takes the waiting suggestion away", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("tab", { name: /1 suggestion/ }).click();
    await main.getByRole("button", { name: "Edit profile" }).click();
    const editor = main.getByLabel("Edit your profile");
    await editor.press("ControlOrMeta+End");
    await editor.pressSequentially("\n- Likes mornings.");
    await main.getByRole("button", { name: "Review changes" }).click();
    await main.getByRole("button", { name: "Save changes" }).click();
    await expect(toasts(page).getByText("Profile saved")).toBeVisible();
    await expect(main.getByRole("heading", { name: "BudByte suggests an update" })).toHaveCount(0);
    await expect(main.getByRole("tab", { name: /suggestion/ })).toHaveCount(0);
  });

  test("a suggestion made against an older profile is stale", async ({ page, mock }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("tab", { name: /Profile/ }).click();
    await mock.set({ bumpProfileVersion: true });
    await main.getByRole("button", { name: "Accept change" }).click();
    await expect(toasts(page).getByText(/changed since BudByte suggested it/)).toBeVisible();
    // Rolled back: the suggestion is still there to read.
    await expect(main.getByRole("heading", { name: "BudByte suggests an update" })).toBeVisible();
  });

  test("keeping the profile as it was dismisses the suggestion for good", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("tab", { name: /Profile/ }).click();
    await main.getByRole("button", { name: "Keep as is" }).click();
    await page.reload();
    await main.getByRole("tab", { name: /Profile/ }).click();
    await expect(main.getByRole("heading", { name: "BudByte suggests an update" })).toHaveCount(0);
  });

  test("an accepted suggestion is saved and shows in history", async ({ page }) => {
    await page.goto("/memory");
    const main = page.getByRole("main");
    await main.getByRole("tab", { name: /Profile/ }).click();
    await main.getByRole("button", { name: "Accept change" }).click();
    await page.reload();
    await main.getByRole("tab", { name: /Profile/ }).click();
    await expect(main.getByText("Gentle tone. Nothing after 21:00.", { exact: true })).toBeVisible();
    await expect(main.getByRole("heading", { name: "BudByte suggests an update" })).toHaveCount(0);
  });
});
