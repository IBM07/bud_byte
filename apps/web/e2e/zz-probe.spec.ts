// TEMPORARY: measures on CI what a press on the drag handle hits, and which trust card line wraps. Removed before merging.
/* eslint-disable @typescript-eslint/no-explicit-any */
import { test } from "./fixtures";

for (const phone of [true, false]) {
  test(`probe drag ${phone}`, async ({ page }) => {
    test.setTimeout(240_000);
    const seen: Record<string, number> = {};
    await page.addInitScript(() => {
      const w = window as any;
      w.ev = [];
      const start = performance.now();
      for (const n of ["pointerdown", "mousedown", "selectstart", "pointercancel"])
        window.addEventListener(n, (e) => {
          const t = e.target as Element;
          const p = e as PointerEvent;
          const hs = [...document.querySelectorAll('[title="Drag to move"]')];
          const near = hs.map((x) => x.getBoundingClientRect()).filter((r) => Math.abs(r.x + r.width / 2 - p.clientX) < 20)
            .map((r) => Math.round(r.y + r.height / 2 - p.clientY)).sort((a, b) => Math.abs(a) - Math.abs(b))[0];
          const el = t.closest?.('[title="Drag to move"]') ?? hs[0];
          const k = Object.keys(el ?? {}).find((x) => x.startsWith("__reactFiber$"));
          let f = k && (el as any)[k];
          let flags = "";
          for (; f; f = f.return) { if (f.flags & 4098) flags += `${f.tag}:${f.flags & 4098},`; if (f.tag === 3) flags += `root dehydrated=${f.stateNode.current.memoizedState?.isDehydrated} cur=${f.stateNode.current === f || f.alternate === f.stateNode.current}`; }
          const at = Math.round((performance.now() - start) / 100) * 100;
          setTimeout(() => w.ev.push(`${n} on ${t.nodeName}.${(t as any).title ?? ""}.${(t.className as any)?.toString?.().slice(0, 30)} prevented=${e.defaultPrevented} off=${near} fiber=${!!k} ${flags} t~${at}`), 0);
        }, true);
    });
    if (phone) await page.setViewportSize({ width: 390, height: 844 });
    for (let i = 0; i < 40; i++) {
      await page.goto("/todos");
      const up = page.getByRole("main").getByRole("region", { name: "Upcoming", exact: true });
      const card = up.getByRole("listitem").filter({ hasText: "Book passport renewal appointment" });
      if (phone) await up.evaluate((el) => el.scrollIntoView({ block: "start", behavior: "instant" }));
      const f = (await card.getByTitle("Drag to move").boundingBox())!;
      await page.mouse.move(f.x + f.width / 2, f.y + f.height / 2);
      await page.mouse.down();
      await page.mouse.move(200, 40, { steps: 10 });
      const ok = await card.evaluate((el) => el.style.cursor === "grabbing" || el.style.zIndex === "50");
      const ev = await page.evaluate(() => (window as any).ev.join(" | "));
      await page.mouse.up();
      const key = `${ok ? "OK" : "MISS"} ${ev}`;
      seen[key] = (seen[key] ?? 0) + 1;
    }
    throw new Error("PROBE " + JSON.stringify(seen, null, 1));
  });
}

test("probe trust", async ({ page }) => {
  await page.setViewportSize({ width: 780, height: 360 });
  await page.goto("/");
  await page.waitForSelector("html.fonts-ready");
  await page.evaluate(() => document.fonts.load("700 1em 'Bricolage Grotesque'").then(() => document.fonts.ready));
  const r = await page.locator("[data-station=trust] [data-tall]").evaluate((el) => ({
    over: el.scrollHeight - el.clientHeight, client: el.clientHeight, width: el.clientWidth,
    fonts: [...document.fonts].filter((f) => f.status === "loaded").map((f) => f.family + f.weight),
    parts: [...el.querySelectorAll("h2, p, li, li span")].filter((x) => (x as HTMLElement).offsetHeight).map((x) => `${x.tagName} ${(x as HTMLElement).offsetWidth}x${(x as HTMLElement).offsetHeight} ${x.textContent!.slice(0, 24)}`),
  }));
  throw new Error("PROBE " + JSON.stringify(r, null, 1));
});
