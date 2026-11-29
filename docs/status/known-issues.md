# Known issues

| Issue | Impact | Plan |
|---|---|---|
| `/readyz` reports `database: timeout` when the api runs on the dev PC | Local only. The PC is ~200 ms from Neon US East, a fresh connection takes ~4.6 s, and the 2 s check cancels it every time, so the pool never warms. Migrations and real queries work. On Render (Virginia, same region) a round trip is a few ms. | Ignore locally. If it ever shows up when hosted: warm the pool at startup, or don't cancel an in-progress connect. Found 2026-11-29. |
| sentry-sdk deprecates `send_default_pii` (use `data_collection`) | A DeprecationWarning in one test; no effect while Sentry is off | Switch the option when Sentry is set up |
| gitleaks-action sometimes fails with "missing gitleaks license" | False failure: GitHub's user API returned a server error, so the action assumed an org account | Re-run the failed job (`gh run rerun <id> --failed`) |
| `BUDBYTE_WEB_ORIGIN` is set (`https://budbyte.vercel.app`) but no code reads it yet | None today: the browser reaches the api only through Vercel's same-origin `/api/*` rewrite | Phase 2 uses it for sign-in links; add CORS middleware only if a browser calls the api directly |
| Vercel deploys every push to `main` without waiting for CI | A broken commit on `main` would still deploy the web app | `main` only gets PRs that passed CI; add Vercel Deployment Checks if we want a hard gate |
| GitGuardian incident 40831949 (old local compose password, commit 67a175c) | Dashboard only; PR #1 is merged | False positive; the user may mark it |
| Production and dev share one Upstash database (`budbyte-dev`) | A local worker, or a local api receiving dev-bot updates, can mix jobs with production; dedupe and rate-limit keys are shared too | Nothing local talks to Telegram while production is live. Before real users, move production to a new Upstash account (`docs/services/upstash.md`). If sharing lasts, prefix Redis keys with the environment |
| Upstash free tier: 500k Redis commands/month | A 24/7 worker uses ~105k at the 25 s idle wait; health probes and later crons add more | Watch the Upstash usage tab after deploy |
| Shutdown requeue can fail if Redis is down at that moment | The job taken after shutdown is lost | Phase 2 ticket 01 (BLMOVE processing list) |
| No Docker on the dev PC | Integration tests and the Docker build run only in CI | Accepted; CI covers them |
| Windows: stopping `pnpm start` (a background task, or `taskkill` from Git Bash) can leave the `node` child holding port 3100 | Playwright reuses whatever answers on 3100 locally, so e2e silently tests the old build | Before a local e2e run, stop it in PowerShell: `Get-NetTCPConnection -LocalPort 3100 -State Listen` then `Stop-Process` on that `node` id |
| Chat replies in preview are canned (keyword rules in `mock-reply.ts`) | Chat feels real but isn't smart | Phase 2 swaps in the LLM gateway stream |
| Memory search is plain substring matching in preview | Searching "coffee" finds it, "gift ideas" does not | Phase 3 swaps in hybrid vector + full-text search |
| Board dates use the browser's clock and zone | Fine in preview (same machine) | Pass the user's zone from the server when accounts exist (Phase 2) |
| The Approvals nav badge doesn't drop after you decide | Badge still says 2 until the next page load | Shared client state or a revalidate once the real API lands (Phase 6) |
| Settings changes aren't saved anywhere | Keys, nudge settings and device changes reset on reload | Expected in preview; Phases 2 and 6 wire them |
| UI shows mock data | Screens look real but nothing is saved | Expected until Phases 2 to 4 |
| Sign-in is a preview and nothing is guarded | Either button leads to onboarding, and every app page opens without signing in | Phase 2 adds real Telegram/email sign-in, sessions and a route guard |
| impeccable launcher blocked by the auto-mode permission classifier (it downloads + runs a checksum-verified binary) | No `shot`, `detect`, `concept-seed`, `motion-capture`, design hook | Using the skill's documented fallback; the user can enable it (see docs/agents/impeccable.md) |
| Lighthouse not run | Ticket 14's "Lighthouse >= 95" is the one unproven criterion. `npx lighthouse` was blocked by the auto-mode permission check on 2026-11-29 (it downloads a tool) | Owner either runs Lighthouse in Chrome DevTools on https://budbyte.vercel.app, or OKs `npx lighthouse` for Claude. Proxy numbers so far: see the mobile row below |
| Headless Chromium renders WebGL in software (SwiftShader) by default | Perf probes show fake long tasks on the 3D hero | Launch with `--enable-gpu --use-angle=d3d11 --ignore-gpu-blocklist` (real GPU) for perf numbers |
| Dev only: React StrictMode + `AnimatePresence mode="popLayout"` can show a chat bubble twice in the landing's stacked phones | Cosmetic, dev server only | Not reproducible in production builds |
| Preview data adds 600 ms latency on purpose | `/today` LCP ~1.2 to 1.5 s in probes | Goes away when real data lands (Phase 2+) |
| Mobile at 4x CPU throttle: one 110-140 ms hydration task on `/` | TBT ~60-90 ms (Lighthouse's "good" is under 200), LCP ~230 ms, CLS 0, no long tasks while scrolling the whole page (re-measured 2026-11-29, Pixel 7 emulation) | Low priority. Tried and reverted: wrapping the landing sections in `<Suspense>` split it into two tasks and doubled TBT (~155 ms) |
