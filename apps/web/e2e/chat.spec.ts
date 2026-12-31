import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

const toasts = (page: Page) => page.getByRole("region", { name: /Notifications/ });

test.describe("Chat", () => {
  test("shows the existing conversation from the API", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    await expect(log.getByText("when is Sam's birthday again?")).toBeVisible();
    await expect(log.getByText("3 December. Want me to remind you a week before?")).toBeVisible();
    await expect(page.getByRole("status")).toHaveCount(0); // full tier: no badge
  });

  test("sending is instant and the reply streams in token by token", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    // Record every distinct state of the conversation text so we can prove it grew in steps.
    await log.evaluate((el) => {
      const seen = new Set<string>();
      (window as unknown as { __seen: Set<string> }).__seen = seen;
      new MutationObserver(() => seen.add(el.textContent ?? "")).observe(el, { subtree: true, childList: true, characterData: true });
    });

    const input = page.getByLabel("Message BudByte");
    await input.fill("hello there");
    await input.press("Enter");
    await expect(log.getByText("hello there")).toBeVisible();
    await expect(input).toHaveValue("");
    await expect(log.getByText("Got it. I'll keep that in mind.")).toBeVisible();

    const partials = await page.evaluate(() =>
      [...(window as unknown as { __seen: Set<string> }).__seen].filter((t) => /Got it\./.test(t) && !t.includes("in mind.")),
    );
    expect(partials.length).toBeGreaterThanOrEqual(2);
  });

  test("a captured to-do shows as a chip that can be corrected", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remind me to buy oat milk");
    await input.press("Enter");
    await page.getByRole("button", { name: /To-do: buy oat milk/ }).click();
    const field = page.getByLabel("Edit to-do");
    await field.fill("Buy oat milk and tea");
    await page.getByRole("button", { name: "Save" }).click();
    const chip = page.getByRole("button", { name: /To-do: Buy oat milk and tea/ });
    await expect(chip).toBeVisible();
    await page.goto("/todos");
    await expect(page.getByRole("main").getByText("Buy oat milk and tea")).toBeVisible();

    await page.goto("/chat");
    await chip.click();
    await page.getByRole("button", { name: "Remove" }).click();
    await expect(chip).toHaveCount(0);
    await page.goto("/todos");
    await expect(page.getByRole("region", { name: "Upcoming" }).getByText(/coffee beans/)).toBeVisible();
    await expect(page.getByRole("main").getByText("Buy oat milk and tea")).toHaveCount(0);
  });

  for (const size of [{ width: 1280, height: 720 }, { width: 390, height: 780 }]) {
    test(`the export answer has a button straight to Your data, also after a reload (${size.width}px)`, async ({ page }) => {
      await page.setViewportSize(size);
      await page.goto("/chat");
      const input = page.getByLabel("Message BudByte");
      await input.fill("export my data");
      await input.press("Enter");
      const link = page.getByRole("link", { name: "Open Your data in Settings" });
      await expect(link).toBeVisible();
      await page.reload();
      await link.click();
      await expect(page).toHaveURL(/\/settings#data$/);
      await expect(page.getByRole("heading", { name: "Your data" })).toBeInViewport();
      await expect(page.getByRole("button", { name: "Export my data" })).toBeInViewport();
      // Again, now that Next keeps the visited page.
      await page.goBack();
      await expect(link).toBeVisible();
      await link.click();
      await expect(page.getByRole("button", { name: "Export my data" })).toBeInViewport();
    });
  }

  test("the newest message is never hidden behind the typing box", async ({ page, mock }) => {
    const now = Date.now();
    const many = Array.from({ length: 30 }, (_, i) => ({
      id: `h${i}`,
      role: i % 2 ? ("buddy" as const) : ("user" as const),
      text: `older message number ${i}`,
      at: new Date(now - 3_600_000 + i * 60_000).toISOString(),
      channel: "telegram",
    }));
    await mock.set({ messages: many });
    await page.emulateMedia({ reducedMotion: "reduce" });
    const log = page.getByRole("log", { name: "Conversation" });
    const box = page.locator("form").filter({ has: page.getByLabel("Message BudByte") });
    const gap = async (text: string) => {
      const message = await log.getByText(text, { exact: true }).last().boundingBox();
      const form = await box.boundingBox();
      return message && form ? form.y - (message.y + message.height) : -999;
    };
    for (const size of [{ width: 1280, height: 720 }, { width: 390, height: 780 }]) {
      await page.setViewportSize(size);
      await page.goto("/chat");
      await expect.poll(() => gap("older message number 29")).toBeGreaterThan(0);
      const input = page.getByLabel("Message BudByte");
      await input.fill("hello there");
      await input.press("Enter");
      await expect(log.getByText("Got it. I'll keep that in mind.").last()).toBeVisible();
      await expect(input).toBeEnabled();
      await expect(page.getByLabel("Suggestions")).toBeVisible(); // back once the reply is done
      await expect.poll(() => gap("Got it. I'll keep that in mind.")).toBeGreaterThan(0);
      await input.fill("one\ntwo\nthree\nfour\nfive"); // the box grows upwards
      await expect.poll(() => gap("Got it. I'll keep that in mind.")).toBeGreaterThan(0);
      await input.fill("");
    }
  });

  test("a to-do card shows the to-do's name on a narrow phone", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 780 });
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remind me to water all the plants on the balcony and in the kitchen");
    await input.press("Enter");
    const card = page.getByRole("button", { name: /To-do: water all the plants/ });
    await expect(card).toBeVisible();
    await card.click();
    await page.getByLabel("Time", { exact: true }).fill("16:30");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(card.getByText(/4:30/)).toBeVisible();
    const name = card.getByText("water all the plants on the balcony and in the kitchen");
    expect((await name.boundingBox())?.width).toBeGreaterThan(150);
    expect(await name.evaluate((el) => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });

  test("a promise in passing gets its chip a moment after the reply", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("I'll call the plumber");
    await input.press("Enter");
    // Found in the background: the next refresh (5 s) brings it.
    await expect(page.getByRole("button", { name: /To-do: call the plumber/ })).toBeVisible({ timeout: 12_000 });
  });

  test("a chip comes back when its change can't be saved", async ({ page, mock }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remind me to buy oat milk");
    await input.press("Enter");
    const chip = page.getByRole("button", { name: /To-do: buy oat milk/ });
    await chip.click();
    await mock.set({ failTodoWrites: true });
    await page.getByRole("button", { name: "Remove" }).click();
    await expect(page.getByRole("region", { name: /Notifications/ }).getByText("Couldn't remove that to-do")).toBeVisible();
    await expect(chip).toBeVisible();
  });

  test("a reply that saved something offers Forget and Keep", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remember that Sam hates cilantro");
    await input.press("Enter");
    await expect(page.getByRole("button", { name: "Forget: Sam hates cilantro" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Keep" })).toBeVisible();
  });

  test("Forget deletes the memory and shows Forgotten", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remember that Sam hates cilantro");
    await input.press("Enter");
    await page.getByRole("button", { name: "Forget: Sam hates cilantro" }).click();
    await expect(page.getByText("Forgotten: Sam hates cilantro")).toBeVisible();
    await page.goto("/memory");
    await expect(page.getByRole("main").getByRole("article")).toHaveCount(9);
    await expect(page.getByRole("article", { name: /cilantro/ })).toHaveCount(0);
  });

  test("a forgotten memory still says Forgotten after a reload", async ({ page, mock }) => {
    await mock.set({
      append: [
        { id: "m3", role: "buddy", text: "I have this saved.", at: new Date().toISOString(), channel: "web", actions: [{ type: "forget", memory_id: "gone-1", label: "Locker number is 42", done: true }] },
      ],
    });
    await page.goto("/chat");
    await expect(page.getByText("Forgotten: Locker number is 42")).toBeVisible();
    await expect(page.getByRole("button", { name: "Forget: Locker number is 42" })).toHaveCount(0);
  });

  test("Keep leaves the memory alone", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remember that Sam hates cilantro");
    await input.press("Enter");
    await page.getByRole("button", { name: "Keep" }).click();
    await expect(page.getByText("Kept: Sam hates cilantro")).toBeVisible();
    await page.goto("/memory");
    await expect(page.getByRole("article", { name: /cilantro/ })).toBeVisible();
  });

  test("a failed Forget rolls back and says why", async ({ page, mock }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remember that Sam hates cilantro");
    await input.press("Enter");
    const forget = page.getByRole("button", { name: "Forget: Sam hates cilantro" });
    await expect(forget).toBeVisible();
    await mock.set({ failMemoryWrites: true });
    await forget.click();
    await expect(toasts(page).getByText("Couldn't forget that")).toBeVisible();
    await expect(forget).toBeVisible();
  });

  test("actions from the history are shown after a reload", async ({ page, mock }) => {
    await mock.set({
      append: [
        { id: "m3", role: "buddy", text: "Saved: Priya wants Thursday drafts.", at: new Date().toISOString(), channel: "telegram", actions: [{ type: "forget", memory_id: "mem-9", label: "Priya wants Thursday drafts" }] },
      ],
    });
    await page.goto("/chat");
    await expect(page.getByRole("button", { name: "Forget: Priya wants Thursday drafts" })).toBeVisible();
  });

  test("a suggestion fills the composer", async ({ page }) => {
    await page.goto("/chat");
    await page.getByRole("button", { name: "Where was I?" }).click();
    await expect(page.getByLabel("Message BudByte")).toHaveValue("Where was I?");
  });

  for (const [tier, label] of [
    ["small", "Running lean"],
    ["no_llm", "Budget mode"],
    ["queued", "Queued"],
  ] as const) {
    test(`shows the ${label} badge when the tier is ${tier}`, async ({ page, mock }) => {
      await mock.set({ tier });
      await page.goto("/chat");
      await expect(page.getByRole("status").getByText(label)).toBeVisible();
    });
  }

  test("the tier badge appears when a reply comes back degraded", async ({ page, mock }) => {
    await page.goto("/chat");
    await expect(page.getByRole("status")).toHaveCount(0);
    await mock.set({ tier: "small" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("how are you");
    await input.press("Enter");
    await expect(page.getByRole("status").getByText("Running lean")).toBeVisible();
  });

  test("a quota error rolls the message back and gives the text back", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("!error:quota please");
    await input.press("Enter");
    await expect(toasts(page).getByText("Daily allowance used")).toBeVisible();
    await expect(log.getByText("!error:quota please")).toHaveCount(0);
    await expect(input).toHaveValue("!error:quota please");
  });

  test("a busy error is explained kindly", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("!error:busy");
    await input.press("Enter");
    await expect(toasts(page).getByText(/still answering your last message/)).toBeVisible();
  });

  test("a dropped connection is reported, not swallowed", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("!drop");
    await input.press("Enter");
    await expect(toasts(page).getByText(/Couldn't reach BudByte/)).toBeVisible();
    await expect(input).toHaveValue("!drop");
  });

  test("a connection lost after the server got the message does not invite a duplicate", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("!lost call the plumber");
    await input.press("Enter");
    await expect(toasts(page).getByText(/BudByte got your message/)).toBeVisible();
    await expect(log.getByText("!lost call the plumber")).toHaveCount(1);
    await expect(input).toHaveValue("");
  });

  test("an error after the server saved the message keeps it and doesn't invite a duplicate", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("!saved-error:internal book the car service");
    await input.press("Enter");
    await expect(toasts(page).getByText(/Something went wrong on our side/)).toBeVisible();
    await expect(log.getByText("!saved-error:internal book the car service")).toHaveCount(1);
    await expect(input).toHaveValue("");
  });

  test("a session that ends while a message is in flight goes to sign-in", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("!signout-drop are you there");
    await input.press("Enter");
    await expect(page).toHaveURL(/\/sign-in\?expired=1/);
  });
});

/** What the user does when they come back from Telegram: the window gets focus again. */
const comeBack = (page: Page) => page.evaluate(() => window.dispatchEvent(new Event("focus")));

const telegramTurns = (at: number) => [
  { id: "t1", role: "user" as const, text: "buy stamps on the way home", at: new Date(at).toISOString(), channel: "telegram" },
  { id: "t2", role: "buddy" as const, text: "Noted: stamps on the way home.", at: new Date(at + 2_000).toISOString(), channel: "telegram" },
];

test.describe("Chat stays in sync with Telegram", () => {
  const seed = (now: number) => [
    { id: "m1", role: "user" as const, text: "when is Sam's birthday again?", at: new Date(now - 7_200_000).toISOString(), channel: "telegram" },
  ];

  test("a message sent on Telegram appears when you come back to the tab", async ({ page, mock }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    await expect(log.getByText("3 December. Want me to remind you a week before?")).toBeVisible();

    const now = Date.now();
    await mock.set({ messages: [...seed(now), ...telegramTurns(now)] });
    await comeBack(page);
    await expect(log.getByText("buy stamps on the way home")).toBeVisible();
    await expect(log.getByText("Noted: stamps on the way home.")).toBeVisible();
  });

  test("new messages appear on their own while the page is open", async ({ page, mock }) => {
    await page.clock.install();
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    await expect(log.getByText("when is Sam's birthday again?")).toBeVisible();

    const now = Date.now();
    await mock.set({ messages: [...seed(now), ...telegramTurns(now)] });
    // No focus, no reload: only time passes. Repeated because the page's timer starts once its code
    // runs, which can be after the server-rendered text is visible.
    await expect(async () => {
      await page.clock.runFor(6_000);
      await expect(log.getByText("Noted: stamps on the way home.")).toBeVisible({ timeout: 1_000 });
    }).toPass({ intervals: [250, 500, 1_000] });
  });

  test("a refresh keeps the chip on a reply you just got", async ({ page }) => {
    await page.goto("/chat");
    const input = page.getByLabel("Message BudByte");
    await input.fill("remind me to buy oat milk");
    await input.press("Enter");
    const chip = page.getByRole("button", { name: /To-do: buy oat milk/ });
    await expect(chip).toBeVisible();
    await expect(input).toBeEnabled();

    await comeBack(page);
    await expect(page.getByRole("log", { name: "Conversation" }).getByText("Got it. I'll keep that in mind.")).toHaveCount(1);
    await expect(chip).toBeVisible();
  });

  test("someone reading older messages is not pulled down when a new one arrives", async ({ page, mock }) => {
    const now = Date.now();
    const many = Array.from({ length: 30 }, (_, i) => ({
      id: `h${i}`,
      role: i % 2 ? ("buddy" as const) : ("user" as const),
      text: `older message number ${i}`,
      at: new Date(now - 3_600_000 + i * 60_000).toISOString(),
      channel: "telegram",
    }));
    await mock.set({ messages: many });
    await page.emulateMedia({ reducedMotion: "reduce" }); // scrolls are instant, so one check is enough
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    await expect(log.getByText("older message number 29", { exact: true })).toBeVisible();
    // The page's code is running once it has scrolled to the newest message by itself.
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0);

    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
    await mock.set({ append: telegramTurns(now) });
    await comeBack(page);
    await expect(log.getByText("Noted: stamps on the way home.")).toBeAttached();
    // Let React run the scroll effect for that render (two frames), then check nothing moved.
    await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
    expect(await page.evaluate(() => window.scrollY)).toBe(0);
  });

  test("a long conversation keeps its older messages when a new one arrives", async ({ page, mock }) => {
    const now = Date.now();
    const fifty = Array.from({ length: 50 }, (_, i) => ({
      id: `h${i}`,
      role: i % 2 ? ("buddy" as const) : ("user" as const),
      text: `older message number ${i}`,
      at: new Date(now - 3_600_000 + i * 60_000).toISOString(),
      channel: "telegram",
    }));
    await mock.set({ messages: fifty });
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    await expect(log.getByText("older message number 0", { exact: true })).toBeAttached();

    // The server only sends the newest 50, so message 0 falls out of its window.
    await mock.set({ append: telegramTurns(now) });
    await comeBack(page);
    await expect(log.getByText("Noted: stamps on the way home.")).toBeAttached();
    await expect(log.getByText("older message number 0", { exact: true })).toBeAttached();
  });

  test("a reply cut off in the browser shows once, in full, after a refresh", async ({ page }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("!cut tell me something");
    await input.press("Enter");
    await expect(log.getByText("Got it.", { exact: true })).toBeVisible();
    await expect(toasts(page).getByText("The rest of the reply will show up here in a moment.")).toBeVisible();

    await comeBack(page);
    await expect(log.getByText("Got it. I'll keep that in mind.")).toHaveCount(1);
    await expect(log.getByText("Got it.", { exact: true })).toHaveCount(0);
  });

  test("coming back while a reply is streaming refreshes as soon as it ends", async ({ page, mock }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("hello again");
    await input.press("Enter");
    await expect(log.getByText(/^Got it\./)).toBeVisible(); // streaming has started

    await mock.set({ append: telegramTurns(Date.now()) });
    await comeBack(page);
    // Well under the 5 s poll: the refresh asked for mid-reply runs when the reply ends.
    await expect(log.getByText("Noted: stamps on the way home.")).toBeVisible({ timeout: 2_000 });
  });

  test("a server clock a few minutes off doesn't duplicate what you just sent", async ({ page, mock }) => {
    await mock.set({ clockSkewMs: -5 * 60_000 });
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("remind me to water the plants");
    await input.press("Enter");
    const chip = page.getByRole("button", { name: /To-do: water the plants/ });
    await expect(chip).toBeVisible();
    await expect(input).toBeEnabled();

    await mock.set({ append: telegramTurns(Date.now()) });
    await comeBack(page);
    await expect(log.getByText("Noted: stamps on the way home.")).toBeVisible();
    await expect(log.getByText("remind me to water the plants")).toHaveCount(1);
    await expect(log.getByText("Got it. I'll keep that in mind.")).toHaveCount(1);
    await expect(chip).toBeVisible();
  });

  test("nothing is duplicated after a refresh", async ({ page, mock }) => {
    await page.goto("/chat");
    const log = page.getByRole("log", { name: "Conversation" });
    const input = page.getByLabel("Message BudByte");
    await input.fill("hello there");
    await input.press("Enter");
    await expect(log.getByText("Got it. I'll keep that in mind.")).toBeVisible();

    // A Telegram message arrives too, so the refresh really changes the list.
    await mock.set({ append: telegramTurns(Date.now()) });
    await comeBack(page);
    await expect(log.getByText("Noted: stamps on the way home.")).toBeVisible();
    await expect(log.getByText("hello there")).toHaveCount(1);
    await expect(log.getByText("Got it. I'll keep that in mind.")).toHaveCount(1);
  });
});
