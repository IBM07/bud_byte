# @budbyte/web

Next.js 16 web app for BudByte (landing page + app). See the root `README.md`.

- `pnpm dev`: local dev server (expects the API at `API_BASE_URL`, default `http://localhost:8000`). Set it in `apps/web/.env.local`: Next.js does not read the repo-root `.env`.
- `pnpm test`: Vitest unit tests for pure logic (`src/lib/*.test.ts`).
- `pnpm test:e2e`: Playwright (builds the app, starts a mock API).

## Tests
- **e2e specs import `test` and `expect` from `e2e/fixtures.ts`**, never from `@playwright/test` (ESLint enforces it). Its `page.goto` waits until React has hydrated and committed every control and no View Transition is running (one swallows every click while it plays: hit-tests land on `<html>`), so specs need no retry loops. Mark non-button controls a test drags or presses with a `data-testid` and add it to `CONTROLS` there. Give phone or reduced-motion tests `test.use({ viewport })` / `test.use({ reducedMotion })` instead of a new browser context, so they keep the fixture.
- `e2e/a11y.spec.ts`: axe, WCAG 2.2 AA, every page in light and dark. Add new pages to its `PAGES` list (and to `keyboard.spec.ts`).
- `e2e/keyboard.spec.ts`: tabs through each page in normal and reduced motion; every stop must be on screen and look different while focused. Don't put `outline-none` on anything focusable without another focus style.
- ESLint blocks `aria-label` on a plain `div`/`span`/`p`/`section` (screen readers ignore it there): add a role or use sr-only text.
- Lighthouse: `npx -y lighthouse@13.6.0 <url> --chrome-flags="--headless=new"` against production or a local `pnpm start` (Vercel previews are login-protected). Keep each page's largest text in the static shell, outside `<Suspense>`, or LCP waits for the JS.
- Before a local e2e run, make sure nothing stale holds port 3100 (see `docs/status/known-issues.md`).

UI rules: `docs/agents/ui.md`.
