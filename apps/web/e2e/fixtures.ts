/**
 * Shared Playwright fixtures. Every spec imports `test` and `expect` from here (ESLint
 * enforces it), so `page.goto` waits until the page is interactive.
 *
 * Why: the app streams server HTML first and React hydrates it afterwards, one Suspense
 * boundary at a time. A click, key press or drag that lands on a control before React
 * has attached to it does nothing, which made tests flaky.
 */
import { test as base, type Page } from "@playwright/test";

export { expect } from "@playwright/test";

/** Controls a test may act on. Each must be hydrated before the page counts as ready. */
const CONTROLS = "button, a[href], input, select, textarea, [role=button], [role=radio], [role=checkbox], [data-testid=drag-handle]";

/**
 * Resolves once React has hydrated and committed every control on the page.
 *
 * React tags each DOM node it hydrates with a `__reactFiber$<id>` key, but it does so
 * while rendering, before the commit that makes event handlers live. So a control
 * counts only when its fiber (or that fiber's alternate, after later updates) leads up
 * to the root fiber React has committed as current. A control without a key at all is
 * still dead server HTML, e.g. inside a Suspense boundary that hasn't hydrated yet.
 * It also waits out any running View Transition, which swallows clicks while it plays.
 */
export async function waitForInteractive(page: Page) {
  await page.waitForFunction((selector) => {
    if (document.readyState === "loading") return false;
    type Fiber = { tag: number; return: Fiber | null; alternate: Fiber | null; stateNode: { current?: Fiber } | null };
    const HOST_ROOT = 3;
    const onCurrentTree = (fiber: Fiber | null) => {
      let node = fiber;
      while (node && node.tag !== HOST_ROOT) node = node.return;
      return !!node && node.stateNode?.current === node;
    };
    const live = (el: Element) => {
      const key = Object.keys(el).find((k) => k.startsWith("__reactFiber$"));
      const fiber = key ? ((el as unknown as Record<string, Fiber>)[key] ?? null) : null;
      return !!fiber && (onCurrentTree(fiber) || onCurrentTree(fiber.alternate));
    };
    // While a View Transition runs (route change, streamed content reveal, theme switch),
    // its snapshot layer sits on top and every click lands on <html>.
    const transitioning = document
      .getAnimations()
      .some((a) => (a.effect as KeyframeEffect | null)?.pseudoElement?.startsWith("::view-transition"));
    return !transitioning && [...document.querySelectorAll(selector)].every(live);
  }, CONTROLS);
}

export const test = base.extend<{ page: Page }>({
  page: async ({ page }, provide) => {
    const goto = page.goto.bind(page);
    page.goto = async (...args) => {
      const response = await goto(...args);
      await waitForInteractive(page);
      return response;
    };
    await provide(page);
  },
});
