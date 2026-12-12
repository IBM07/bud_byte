# Known issues

| Issue | Impact | Plan |
|---|---|---|
| `/readyz` reports `database: timeout` when the api runs on the dev PC | Local only. The PC is ~200 ms from Neon US East, a fresh connection takes ~4.6 s, and the 2 s check cancels it every time, so the pool never warms. Migrations and real queries work. On Render (Virginia, same region) a round trip is a few ms. | Ignore locally. If it ever shows up when hosted: warm the pool at startup, or don't cancel an in-progress connect. Found 2026-11-29. |
| sentry-sdk deprecates `send_default_pii` (use `data_collection`) | A DeprecationWarning in one test; no effect while Sentry is off | Switch the option when Sentry is set up |
| gitleaks-action sometimes fails with "missing gitleaks license" | False failure: GitHub's user API returned a server error, so the action assumed an org account | Re-run the failed job (`gh run rerun <id> --failed`) |
| Vercel deploys every push to `main` without waiting for CI | A broken commit on `main` would still deploy the web app | `main` only gets PRs that passed CI; add Vercel Deployment Checks if we want a hard gate |
| GitGuardian incident 40831949 (old local compose password, commit 67a175c) | Dashboard only; PR #1 is merged | False positive; the user may mark it |
| Production and dev share one Upstash database (`budbyte-dev`) | Keys are separated by prefix (`prod:` / `dev:`); the command budget is still shared | Before real users, move production to a new Upstash account (`docs/services/upstash.md`) |
| Upstash free tier: 500k Redis commands/month | A 24/7 worker uses ~105k at the 25 s idle wait; health probes and later crons add more | Watch the Upstash usage tab after deploy |
| No Docker on the dev PC | Integration tests and the Docker build run only in CI | Accepted; CI covers them |
| Windows: stopping `pnpm start` can leave the `node` child holding port 3100 | Playwright then reuses the stale server and the smoke test fails | Kill the leftover `node` process on 3100 before running e2e locally |
| Memory search is plain substring matching in preview | Searching "coffee" finds it, "gift ideas" does not | Phase 3 swaps in hybrid vector + full-text search |
| No unit-test runner in `apps/web` yet | `lib/diff.ts` is covered only through e2e | Add Vitest in ticket 14 (quality pass) |
| Board drag doesn't auto-scroll the page | On phones, dragging from Upcoming to Today needs Today on screen | Use the Move menu; add edge auto-scroll in ticket 14 if it bothers testers |
| The Approvals nav badge doesn't drop after you decide | Badge still says 2 until the next page load | Shared client state or a revalidate once the real API lands (Phase 6) |
| The theme switch radios don't support arrow keys yet | Keyboard users tab through all three options | Move it onto the same roving-tabindex pattern as `FilterPills` in ticket 14 |
| e2e tests can act before React hydrates | A key press or drag right after load hits server HTML with no handler; two tests flaked this way | Those tests retry the gesture now. Ticket 14: a shared "wait until interactive" helper for all specs |
| impeccable launcher blocked by the auto-mode permission classifier (it downloads + runs a checksum-verified binary) | No `shot`, `detect`, `concept-seed`, `motion-capture`, design hook | Using the skill's documented fallback; the user can enable it (see docs/agents/impeccable.md) |
| Lighthouse is run with `npx -y lighthouse@13.6.0` (owner OK'd 2026-11-29) | App screens: all 100 except `/today` Performance 92. Landing (2026-12-11): desktop 99, mobile median 92; not re-run on the merged build (`bbc86b8`) | Re-run on https://budbyte.vercel.app; compare builds only side by side, several runs each (a busy PC reads 57-69) |
| Headless Chromium renders WebGL in software (SwiftShader) by default | Perf probes show fake long tasks on the 3D hero | Launch with `--enable-gpu --use-angle=d3d11 --ignore-gpu-blocklist` (real GPU) for perf numbers |
| Dev only: React StrictMode + `AnimatePresence mode="popLayout"` can show a chat bubble twice in the landing's stacked phones | Cosmetic, dev server only | Not reproducible in production builds |
| Windows: `taskkill` from Git Bash can silently fail to stop `next start` | A stale server keeps serving the old build on the port | Use PowerShell `Stop-Process` (via `Get-NetTCPConnection -LocalPort <port>`) |
| Preview data adds 600 ms latency on purpose | `/today` LCP ~1.2 to 1.5 s in probes | Goes away when real data lands (Phase 2+) |
| Mobile at 4x CPU throttle: one ~150 ms hydration task on `/`, scroll tasks 59-81 ms | Slight jank risk on low-end phones | Revisit in ticket 14 (split the stacked story's in-view work) |
| No axe run yet | Contrast and focus were checked by eye and probe, not by axe | Ticket 14 |
| Screens other than chat, sign-in and account settings still run on sample data | Their changes are not saved; they carry a "Preview data" badge | Phases 3, 4 and 6 |
| A shutdown in the middle of a Telegram turn can record the message twice | Rare: the redelivered job runs the turn again | Pass a message id derived from the update into the graph (Phase 3) |
| A Telegram message sent while a web reply is still running (over 30 s) is not processed | The bot asks the user to send it again | Queue it instead, if it happens in practice |
| Chat never reports the `quota` or `providers_down` error events | Both show as a template reply, which reads fine | Drop the codes or emit them (Phase 3) |
| `usage_daily` table is never written | Usage is counted in Redis only | Write it when a screen needs history (Phase 3) |
| Web Chat learns about Telegram turns by polling, not push | Up to 5 s delay while you use the page, 30 s when idle; after 15 idle minutes it stops until you come back to the tab | Push (SSE/WebSocket) if the delay bothers anyone |
| Browser tests flake under full-suite load on the dev PC: chat "reply streams in token by token" (the proxied stream arrives in one chunk), today "shows a skeleton while loading" and settings "usage shows credits" (the usage panel briefly renders twice, strict-mode locator error) | Local only: with 4 workers (116 tests, 2026-12-12) two of them fail every full run, and pass alone. CI retries twice and was green | Run the full suite locally as CI does: `CI=1 pnpm --filter @budbyte/web exec playwright test --workers=2`. Ticket 14: fix the double-rendered usage panel (Suspense/PPR) and make the streaming check load-proof |
| The api supports linking Telegram to an account, but the web has no button for it | Nothing today: every account starts from Telegram | With email login |
| Landing: 3D edges look jagged on phones | Phones run the `lite` level (DPR cap 1.5, no outlines) to stay smooth (about 28-30 fps headless) | Sharpness vs frame rate trade-off; revisit with a real-phone check ([landing.md](../frontend/landing.md)) |
| Landing: with reduced motion on a phone, the chapter control bar can overlap the scrolling text | Cosmetic; the control sits at the bottom of the screen in the stacked layout | Give the stacked layout bottom padding or hide the bar there |
| Landing: sticky notes in the 3D scene render black in dark mode | Cosmetic | Check the note material's dark grade |
| Landing: the trust card scrolls on short landscape phones (844x390) | Its content is taller than the side column | Tighter type or two columns there |
| Landing: in chapter 5, Alex is briefly cut off while walking in during the zoom-out | Cosmetic, a fraction of a second | Finishing the move sooner breaks the camera speed test; needs a new path |
| Landing: tall cards (chat, trust, FAQ, closer) cover up to 45% of the screen | By design; the rest stay at 30-34% | Accepted (owner chose the caption bar) |
| Secret scan (gitleaks) flags the invented login code in `services/api/tests/test_logging.py` (commit `0be82a7`) | CI on that `main` commit is red; later pushes are green because the push scan covers only the newest commit, so any change to that file will trip it again | Add the finding's fingerprint to `.gitleaksignore`, or use an obviously fake value (retro 02) |
| CodeRabbit and Sourcery skip big PRs on this repo | PR #13 got neither (CodeRabbit: under 10 stars; Sourcery: over 150,000 diff characters) | Local `/code-review` + security pass are the gate; tick "Trigger review" on CodeRabbit when wanted |
