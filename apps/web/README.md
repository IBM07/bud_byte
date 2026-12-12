# @budbyte/web

Next.js 16 web app for BudByte (landing page + app). See the root `README.md`.

- `pnpm dev`: local dev server (expects the API at `API_BASE_URL`, default `http://localhost:8000`). Set it in `apps/web/.env.local`: Next.js does not read the repo-root `.env`.
- `pnpm test:e2e`: Playwright suite against a stateful mock API (`e2e/mock-api.mjs`: login codes, session cookie, providers, usage, SSE chat). Specs import `test`/`expect` from `e2e/fixtures.ts`, which gives every test its own signed-in session (`signedIn: false` / `onboarded: false` options for sign-in flows).
- Auth: `src/proxy.ts` redirects signed-out visitors to `/sign-in?next=...` (cookie presence only; the API is the authority and a 401 sends pages to `/sign-in?expired=1`). Chat and settings read the real API; the "Preview data" badge shows only on the screens in `src/lib/preview.ts`.

UI rules: `docs/agents/ui.md`. Phase 1 page is a placeholder; the design system lands in Phase 5.
