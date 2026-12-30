import { expect, test } from "@playwright/test";

/*
 * "The Day Alex Forgot" (landing story). Spec: .scratch/landing-3d-story/spec.md.
 * P1: text-first story, chapter rail, skip link, timeline. 3D arrives in P2.
 */

const TITLES = [
  "You said you’d call Sam.",
  "Then it slips.",
  "Small misses add up.",
  "It’s not you. It’s the upkeep.",
  "Say it once. BudByte keeps it.",
  "Everything comes back.",
  "A nudge, not a nag.",
  "Done. And it’s only 4:30.",
  "Put it down. BudByte’s got it.",
];

/** Seeks until progress really is there (scroll bounds can still settle right after load). */
async function seekTo(page: import("@playwright/test").Page, target: string | number) {
  await page.waitForFunction(() => window.__story !== undefined);
  const want = await page.evaluate((t) => (typeof t === "number" ? t : window.__story!.labels[t]), target);
  await expect
    .poll(async () => page.evaluate((w) => {
      window.__story!.seek(w, { immediate: true });
      return Math.abs(window.__story!.state().p - w);
    }, want))
    .toBeLessThan(0.0015);
}

test("every chapter is in the server HTML, in order, with JavaScript off", async ({ browser }) => {
  const ctx = await browser.newContext({ javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto("/");
  for (const [i, title] of TITLES.entries()) {
    await expect(page.locator(`#ch${i + 1}-title`)).toHaveText(title);
  }
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(TITLES[0]);
  await expect(page.getByText("Monday 08:12").first()).toBeAttached();
  await expect(page.getByText("Tuesday 16:30").first()).toBeAttached();
  await ctx.close();
});

test("first phone viewport shows the headline and the primary action", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeInViewport();
  await expect(page.locator('[data-cta="ch1-primary"]')).toBeInViewport();
  await ctx.close();
});

test("skip link jumps past the story", async ({ page }) => {
  await page.goto("/");
  const skip = page.getByRole("link", { name: "Skip the story" });
  await skip.focus();
  await expect(skip).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page.locator("#after-story")).toBeFocused();
});

test("chapter rail: arrows move between chapters, Enter goes there", async ({ page }) => {
  await page.goto("/");
  const rail = page.getByRole("navigation", { name: "Story chapters" });
  const buttons = rail.getByRole("button", { name: /^\d\./ }); // the dots (not previous/next)
  await expect(buttons).toHaveCount(9);
  await expect(buttons.first()).toHaveAttribute("aria-current", "step");
  await buttons.first().focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowDown");
  await expect(buttons.nth(2)).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#ch3-title")).toBeFocused();
  await expect(buttons.nth(2)).toHaveAttribute("aria-current", "step");
  await expect(page.locator("#ch3-title")).toBeInViewport();
});

test("reduced motion: chapters stack, the rail still navigates", async ({ browser }) => {
  const ctx = await browser.newContext({ reducedMotion: "reduce" });
  const page = await ctx.newPage();
  await page.goto("/");
  // The stage is off, but the rendered still of chapter 1 shows in the free region.
  const still = page.locator('[data-rest-still="ch1"] img:visible');
  await expect(still).toBeVisible();
  await expect.poll(() => still.evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth > 0)).toBe(true);
  await page.getByRole("navigation", { name: "Story chapters" }).getByRole("button", { name: /^6\./ }).click();
  await expect(page.locator("#ch6-title")).toBeFocused();
  await expect(page.locator("#ch6-title")).toBeInViewport();
  await ctx.close();
});

test("scrubbing the whole story raises no console errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto("/?debug");
  await expect(page.getByTestId("story-hud")).toBeVisible();
  await page.waitForFunction(() => window.__story !== undefined);
  const labels = await page.evaluate(() => Object.keys(window.__story!.labels));
  for (const label of labels) {
    await seekTo(page, label); // waits for the (deferred) scroll timeline to exist
    const n = Number(label.slice(2, 3));
    await expect(page.getByTestId("story-hud")).toContainText(`ch${n} `);
  }
  expect(errors).toEqual([]);
});

test("chats build as you scroll: the approval is on screen at its beat", async ({ page }) => {
  await page.goto("/?debug");
  await seekTo(page, "ch7.approve"); // waits for the (deferred) scroll timeline to exist
  const away = page.locator('[data-card]').filter({ hasText: "sam says book a viewing" });
  await expect(away.getByText("Fill in the viewing form on your PC with your name and Thursday 6pm?")).toBeVisible();
});

test("chapter 7's Approve is a real button and its result is announced", async ({ page }) => {
  await page.goto("/?debug");
  await seekTo(page, 0.738);
  const card = page.locator("[data-card]").filter({ hasText: "sam says book a viewing" });
  // dispatchEvent: a real click would first scroll the button's section into view,
  // which moves the story away from this panel (the card is sticky).
  await card.getByRole("button", { name: "Approve" }).dispatchEvent("click");
  await expect(card.getByRole("status")).toHaveText("Approved. BudByte is filling in the form on Alex's PC.");
  await expect(card.getByRole("button", { name: "Approve" })).toHaveCount(0);
});

test("scrolling past the approval beat approves for the visitor (the story reaches its payoff)", async ({ page }) => {
  await page.goto("/?debug");
  await seekTo(page, 0.758); // just past ch7.approve
  const card = page.locator("[data-card]").filter({ hasText: "sam says book a viewing" });
  await expect(card.getByRole("status")).toContainText("Alex approved from the bus");
});

test("the 3D world loads (forced on), reaches its first frame and scrubs without errors", async ({ page }) => {
  test.slow(); // software WebGL in CI
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto("/?debug&tier=1");
  await expect(page.locator("[data-ready]")).toBeAttached({ timeout: 30_000 });
  await expect(page.locator("[data-tier]")).toHaveAttribute("data-tier", "1");
  for (const label of ["ch2", "ch4", "ch5.wipe", "ch6", "ch8", "ch9"]) {
    await page.evaluate((l) => window.__story!.seek(l, { immediate: true }), label);
  }
  await expect.poll(() => page.evaluate(() => window.__world?.stats().calls ?? 0)).toBeGreaterThan(10);
  // Idle motion can be paused (WCAG 2.2.2): a toggle button, once the world is live.
  const pause = page.getByRole("button", { name: "Pause animation" }).first();
  await expect(pause).toHaveAttribute("aria-pressed", "false");
  await pause.click();
  await expect(pause).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});

test("without the 3D world there is nothing to pause, so no pause button", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("[data-tier]")).toHaveAttribute("data-tier", "0");
  await expect(page.getByRole("button", { name: "Pause animation" })).toHaveCount(0);
});

test("detected low-end device (software renderer) gets the flat picture, no 3D", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("[data-tier]")).toHaveAttribute("data-tier", "0");
  await expect(page.locator("[data-ready]")).toHaveCount(0);
});

test("using the rail then scrolling on does not leave the old card on screen", async ({ page }) => {
  await page.goto("/?debug");
  await page.waitForFunction(() => window.__story !== undefined);
  await page.getByRole("navigation", { name: "Story chapters" }).getByRole("button", { name: /^3\./ }).click();
  const ch3 = page.locator("#ch3-title").locator("xpath=ancestor::*[@data-card][1]");
  await expect.poll(() => ch3.evaluate((el) => Number(getComputedStyle(el).opacity))).toBeGreaterThan(0.9);
  await seekTo(page, "ch4");
  await expect.poll(() => ch3.evaluate((el) => Number(getComputedStyle(el).opacity))).toBeLessThan(0.1);
});

test("station cards hold their highlighter swipes until shown", async ({ page }) => {
  await page.goto("/?debug");
  await page.waitForFunction(() => window.__story !== undefined);
  const pending = await page.$$eval("[data-qcard]", (els) => els.every((e) => "pending" in (e as HTMLElement).dataset));
  expect(pending).toBe(true);
});

test("if the scroll timeline chunk fails to load, the story is still readable", async ({ page }) => {
  await page.route("**/_next/static/chunks/*.js", async (route) => {
    const res = await route.fetch();
    const body = await res.text();
    // The gsap core + ScrollTrigger chunks (the dynamic import); the app's own chunks stay.
    if (body.includes("_gsap")) return route.abort();
    return route.fulfill({ response: res, body });
  });
  await page.goto("/");
  await expect(page.locator("html.story-fallback")).toHaveCount(1);
  const title = page.locator("#ch3-title");
  await title.scrollIntoViewIfNeeded();
  await expect(title).toBeVisible();
  await expect(title).toBeInViewport();
  expect(await title.evaluate((el) => Number(getComputedStyle(el.closest("[data-card]")!).opacity))).toBe(1);
  // Every chat line is there, not just the first: the approval is in chapter 7's second chat.
  await expect(page.getByText("Fill in the viewing form on your PC with your name and Thursday 6pm?")).toBeAttached();
});

test("reduced motion: the chapter control names the chapter you jumped to", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/?debug");
  await page.waitForFunction(() => window.__story !== undefined);
  const nav = page.getByRole("navigation", { name: "Story chapters" });
  for (const n of [5, 8, 3]) {
    await page.evaluate((c) => window.__story!.seekChapter(c), n);
    await expect(nav.locator('[aria-current="step"]')).toHaveAccessibleName(new RegExp(`^${n}\\. `));
  }
});

test("the hero picture follows the .dark class, not the OS setting", async ({ page }) => {
  await page.goto("/");
  const light = page.locator("[data-tier] picture").first();
  const dark = page.locator("[data-tier] picture").nth(1);
  await expect(light).toBeVisible();
  await expect(dark).toBeHidden();
  await page.evaluate(() => document.documentElement.classList.add("dark"));
  await expect(dark).toBeVisible();
  await expect(light).toBeHidden();
});

for (const [width, height] of [[390, 844], [844, 390]]) {
  test(`reduced motion at ${width}x${height}: the chapter control never lies on the text`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width, height });
    await page.goto("/");
    const bar = page.locator("[data-chapter-bar]");
    const b = (await bar.boundingBox())!;
    const card = (await page.locator("[data-card]").first().boundingBox())!;
    // A solid strip on the bottom edge, as wide as the words: text ends above it.
    expect(b.y + b.height).toBeCloseTo(height, 0);
    expect(b.x).toBeLessThanOrEqual(card.x);
    expect(b.x + b.width).toBeGreaterThanOrEqual(card.x + card.width);
    expect(await bar.evaluate((el) => getComputedStyle(el).backgroundColor)).not.toMatch(/\/|rgba/); // opaque
  });
}

for (const [width, height] of [[844, 390], [780, 360], [740, 360], [667, 375]]) {
  test(`the trust card fits without scrolling at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    // The display font is held back until after load; the fallback is wider on some systems.
    await page.waitForSelector("html.fonts-ready");
    await page.evaluate(() => document.fonts.load("700 1em 'Bricolage Grotesque'").then(() => document.fonts.ready));
    const card = page.locator("[data-station=trust] [data-tall]");
    expect(await card.evaluate((el) => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(0);
  });
}
