import { expect, test, type Browser, type Page } from "@playwright/test";

/*
 * The landing story's layout rule (owner feedback 2026-12-10): the words are a caption bar
 * docked at the bottom, the scenery is open above it, and the chapter control sits on the
 * card's top edge without covering any of its words. Very short landscape screens keep the
 * side-by-side layout. Checked for every card and station on six screen shapes.
 */

const SHAPES = [
  { name: "small phone", width: 360, height: 640, mobile: true },
  { name: "phone", width: 390, height: 844, mobile: true },
  { name: "landscape phone", width: 844, height: 390, mobile: true },
  { name: "portrait tablet", width: 768, height: 1024, mobile: true },
  { name: "small laptop", width: 1024, height: 768, mobile: false },
  { name: "desktop", width: 1440, height: 900, mobile: false },
];

type Shape = (typeof SHAPES)[number];

const isShortLandscape = (s: Shape) => s.height <= 480 && s.width > s.height;
/** Caption band as a share of the screen: ordinary cards fit inside it. */
const cap = (s: Shape) => (s.width < 768 && s.height > s.width ? 0.34 : 0.3);
/** Chats, trust tiers, FAQ and closer may grow to this share. */
const TALL = 0.45;

async function open(browser: Browser, shape: Shape) {
  const ctx = await browser.newContext({
    viewport: { width: shape.width, height: shape.height },
    isMobile: shape.mobile,
    hasTouch: shape.mobile,
  });
  const page = await ctx.newPage();
  await page.goto("/?debug");
  // The display font is held back until after load (.fonts-ready); fallback metrics are taller.
  await page.waitForSelector("html.fonts-ready");
  await page.evaluate(() => document.fonts.load("700 1em 'Bricolage Grotesque'").then(() => document.fonts.ready));
  await page.waitForFunction(() => window.__story !== undefined);
  return { ctx, page };
}

/** Geometry of one card (a [data-card], or a station's [data-paper]) as it is on screen now. */
function measure(page: Page, selector: string, index: number) {
  return page.evaluate(
    ([sel, i]) => {
      const el = document.querySelectorAll<HTMLElement>(sel as string)[i as number];
      const r = el.getBoundingClientRect();
      const pic = document.querySelector("[data-picture]")!.getBoundingClientRect();
      // The nav's pills, not the full-width transparent header strip.
      const navBottom = Math.max(...[...document.querySelectorAll("header > *")].map((e) => e.getBoundingClientRect().bottom));
      const visible = [...document.querySelectorAll<HTMLElement>("[data-card], [data-qcard]")].filter(
        (c) => Number(getComputedStyle(c).opacity) > 0.5,
      ).length;
      // The chapter control must not cover any word or control of the card.
      const bar = document.querySelector<HTMLElement>("[data-chapter-bar]");
      const covered: string[] = [];
      let barBox: { top: number; bottom: number; left: number; right: number } | null = null;
      if (bar && bar.checkVisibility()) {
        const b = bar.getBoundingClientRect();
        barBox = { top: b.top, bottom: b.bottom, left: b.left, right: b.right };
        const hits = (x: DOMRect) =>
          x.width > 1 && x.height > 1 && x.left < b.right - 1 && x.right > b.left + 1 && x.top < b.bottom - 1 && x.bottom > b.top + 1;
        const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        for (let n = walk.nextNode(); n; n = walk.nextNode()) {
          const text = n.textContent!.trim();
          const parent = n.parentElement!;
          if (!text || parent.closest(".sr-only") || !parent.checkVisibility()) continue;
          const range = document.createRange();
          range.selectNodeContents(n);
          if ([...range.getClientRects()].some(hits)) covered.push(text);
        }
        for (const c of el.querySelectorAll("a, button, summary")) {
          if (c.checkVisibility() && hits(c.getBoundingClientRect())) covered.push(c.textContent!.trim());
        }
      }
      return {
        tall: el.hasAttribute("data-tall"),
        visible,
        card: { top: r.top, bottom: r.bottom, left: r.left, right: r.right },
        picLeft: pic.left,
        navBottom,
        bar: barBox,
        covered,
      };
    },
    [selector, index] as const,
  );
}

/** Highlighter marks that are on screen but not drawn (the trust tier's is dark ink: unreadable). */
function undrawn(page: Page, selector: string, index: number) {
  return page.locator(selector).nth(index).evaluate((el) =>
    [...el.querySelectorAll<HTMLElement>("mark.highlight-off")]
      .filter((m) => {
        const r = m.getBoundingClientRect();
        return r.height > 0 && r.bottom > 0 && r.top < innerHeight;
      })
      .map((m) => m.textContent),
  );
}

function check(geo: Awaited<ReturnType<typeof measure>>, shape: Shape, where: string) {
  const { width, height } = shape;
  expect.soft(geo.visible, `${where}: exactly one card visible`).toBe(1);
  expect.soft(geo.card.top, `${where}: below the nav`).toBeGreaterThanOrEqual(geo.navBottom - 1);
  expect.soft(geo.card.bottom, `${where}: not cut off at the bottom`).toBeLessThanOrEqual(height + 1);
  expect.soft(geo.card.left, `${where}: not cut off on the left`).toBeGreaterThanOrEqual(0);
  expect.soft(geo.card.right, `${where}: not cut off on the right`).toBeLessThanOrEqual(width + 1);
  if (isShortLandscape(shape)) {
    expect.soft(geo.card.right, `${where}: beside the picture`).toBeLessThanOrEqual(geo.picLeft + 1);
  } else {
    expect.soft(height - geo.card.bottom, `${where}: docked to the bottom`).toBeLessThanOrEqual(32);
    const limit = (geo.tall ? TALL : cap(shape)) * height;
    expect.soft(Math.round(height - geo.card.top), `${where}: inside the ${geo.tall ? "tall" : "caption"} band`).toBeLessThanOrEqual(Math.ceil(limit) + 2);
  }
  expect.soft(geo.covered, `${where}: the chapter control covers no text`).toEqual([]);
  if (geo.bar) {
    expect.soft(geo.bar.top, `${where}: control below the nav`).toBeGreaterThanOrEqual(geo.navBottom - 1);
    expect.soft(geo.bar.left, `${where}: control on screen`).toBeGreaterThanOrEqual(0);
    expect.soft(geo.bar.right, `${where}: control on screen`).toBeLessThanOrEqual(width + 1);
    // On the card's top edge: it straddles it (tilt allowed for).
    expect.soft(geo.bar.top, `${where}: control starts above the card`).toBeLessThan(geo.card.top + 8);
    expect.soft(geo.bar.bottom, `${where}: control reaches the card`).toBeGreaterThan(geo.card.top - 8);
  }
}

for (const shape of SHAPES) {
  test(`${shape.name} ${shape.width}x${shape.height}: story cards dock at the bottom, one at a time`, async ({ browser }) => {
    test.slow();
    const { ctx, page } = await open(browser, shape);
    const ranges = await page.$$eval("[data-card]", (els) =>
      els.map((el) => [Number((el as HTMLElement).dataset.p0), Number((el as HTMLElement).dataset.p1)]),
    );
    expect(ranges.length).toBeGreaterThan(15);

    // Page top, before any scroll: the first thing a visitor sees.
    check(await measure(page, "[data-card]", 0), shape, "card 0 at the page top");

    for (const [i, [p0, p1]] of ranges.entries()) {
      // Late in the panel, so a chat has all its lines (its tallest state).
      const mid = p0 + (p1 - p0) * 0.6;
      // window.__story exists before the scroll timeline does (gsap loads after the page
      // settles) and the timeline re-measures once fonts land, so a one-shot seek can be a
      // no-op or land stale. Re-seek inside the poll until the card has faded in.
      await expect
        .poll(
          async () => {
            await page.evaluate((p) => window.__story!.seek(p, { immediate: true }), mid);
            return page.locator("[data-card]").nth(i).evaluate((el) => Number(getComputedStyle(el).opacity));
          },
          { message: `card ${i} fades in at p=${mid.toFixed(3)}`, timeout: 15_000 },
        )
        .toBeGreaterThan(0.97);
      // The control follows the card (and the chat finishes building) a frame or two later.
      await expect.poll(async () => (await measure(page, "[data-card]", i)).covered, { message: `card ${i}: control clear of text` }).toEqual([]);
      check(await measure(page, "[data-card]", i), shape, `card ${i} (p=${mid.toFixed(3)})`);
      await expect.poll(() => undrawn(page, "[data-card]", i), { message: `card ${i}: highlighter drawn` }).toEqual([]);
    }
    await ctx.close();
  });

  test(`${shape.name} ${shape.width}x${shape.height}: station cards dock at the bottom, one at a time`, async ({ browser }) => {
    const { ctx, page } = await open(browser, shape);
    const ids = await page.$$eval("[data-station]", (els) => els.map((e) => (e as HTMLElement).dataset.station!));
    expect(ids).toEqual(["trust", "how-1", "how-2", "how-3", "faq", "closer"]);

    for (const [i, id] of ids.entries()) {
      await expect
        .poll(
          async () => {
            await page.evaluate((s) => window.__story!.seekStation(s as "trust", { immediate: true }), id);
            return page.locator("[data-station]").nth(i).evaluate((el) => Number(getComputedStyle(el).opacity));
          },
          { message: `station ${id} fades in`, timeout: 15_000 },
        )
        .toBeGreaterThan(0.97);
      check(await measure(page, "[data-station] [data-paper]", i), shape, `station ${id}`);
      await expect.poll(() => undrawn(page, "[data-station]", i), { message: `station ${id}: highlighter drawn` }).toEqual([]);
    }
    await ctx.close();
  });
}

test("a real click reaches chapter 7's Approve (no later panel or faded card in the way)", async ({ browser }) => {
  test.slow();
  for (const shape of [SHAPES[0], SHAPES[1], SHAPES[5]]) {
    const { ctx, page } = await open(browser, shape);
    // The ?debug HUD floats bottom-left, over the card; visitors never have it.
    await page.addStyleTag({ content: "[data-testid=story-hud] { display: none !important; }" });
    // By position, not text: a short screen keeps only the newest lines of the chat.
    const card = page.locator("#ch7 [data-card]").last();
    // A pointer click where the button is on screen, as a visitor would: locator.click()
    // auto-scrolls on retry, which here moves the story itself and takes the card away.
    await expect(async () => {
      await page.evaluate(() => window.__story!.seek(0.745, { immediate: true }));
      expect(await card.evaluate((el) => Number(getComputedStyle(el).opacity))).toBeGreaterThan(0.97);
      const box = (await card.getByRole("button", { name: "Approve" }).boundingBox({ timeout: 1000 }))!;
      expect(box.y + box.height, `${shape.name}: Approve on screen`).toBeLessThanOrEqual(page.viewportSize()!.height);
      await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
      await expect(card.getByRole("status")).toContainText("Approved. BudByte is filling in the form", { timeout: 1000 });
    }).toPass({ timeout: 20_000 });
    await ctx.close();
  }
});
