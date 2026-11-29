import AxeBuilder from "@axe-core/playwright";

import { expect, test } from "./fixtures";

/** Every page a visitor can reach. Each is scanned in light and dark. */
const PAGES = [
  "/",
  "/sign-in",
  "/onboarding",
  "/status",
  "/today",
  "/chat",
  "/todos",
  "/memory",
  "/approvals",
  "/activity",
  "/settings",
];

// WCAG 2.2 AA, the bar in docs/agents/ui.md.
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

for (const scheme of ["light", "dark"] as const) {
  test.describe(`axe (${scheme})`, () => {
    test.use({ colorScheme: scheme });

    for (const path of PAGES) {
      test(`${path} has no WCAG 2.2 AA violations`, async ({ page }) => {
        await page.goto(path);
        const scan = async () => {
          const { violations } = await new AxeBuilder({ page }).withTags(TAGS).analyze();
          return violations.map((v) => ({
            rule: v.id,
            nodes: v.nodes.slice(0, 5).map((n) => `${n.target.join(" ")}: ${n.failureSummary?.split("\n")[1]?.trim() ?? ""}`),
          }));
        };
        // Re-scan until clean: text that is still fading in (Motion animates in JS) reads as
        // low contrast for a moment. Real violations stay, and fail with the last scan's list.
        await expect.poll(scan, { timeout: 15_000, intervals: [250, 500, 1000] }).toEqual([]);
      });
    }
  });
}
