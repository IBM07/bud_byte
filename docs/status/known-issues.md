# Known issues

| Issue | Impact | Plan |
|---|---|---|
| GitGuardian flags a local compose password in commit 67a175c | PR #1 shows one red check | False positive: the password is throwaway and local-only, and compose now reads it from `LOCAL_PG_PASSWORD`. The user marks it in the dashboard. |
| The git guardrail hook scans the whole command text | Commands that only *mention* force-push or reset phrases get blocked | Workaround: `git commit -F <file>`. Retro candidate. |
| No Docker on the dev PC | Integration tests and the Docker build run only in CI | Accepted; CI covers them |
| Windows: stopping `pnpm start` can leave the `node` child holding port 3100 | Playwright then reuses the stale server and the smoke test fails | Kill the leftover `node` process on 3100 before running e2e locally |
| Chat replies in preview are canned (keyword rules in `mock-reply.ts`) | Chat feels real but isn't smart | Phase 2 swaps in the LLM gateway stream |
| Memory search is plain substring matching in preview | Searching "coffee" finds it, "gift ideas" does not | Phase 3 swaps in hybrid vector + full-text search |
| No unit-test runner in `apps/web` yet | `lib/diff.ts` is covered only through e2e | Add Vitest in ticket 14 (quality pass) |
| Board drag doesn't auto-scroll the page | On phones, dragging from Upcoming to Today needs Today on screen | Use the Move menu; add edge auto-scroll in ticket 14 if it bothers testers |
| Board dates use the browser's clock and zone | Fine in preview (same machine) | Pass the user's zone from the server when accounts exist (Phase 2) |
| The Approvals nav badge doesn't drop after you decide | Badge still says 2 until the next page load | Shared client state or a revalidate once the real API lands (Phase 6) |
| The theme switch radios don't support arrow keys yet | Keyboard users tab through all three options | Move it onto the same roving-tabindex pattern as `FilterPills` in ticket 14 |
| e2e tests can act before React hydrates | A key press or drag right after load hits server HTML with no handler; two tests flaked this way | Those tests retry the gesture now. Ticket 14: a shared "wait until interactive" helper for all specs |
| Settings changes aren't saved anywhere | Keys, nudge settings and device changes reset on reload | Expected in preview; Phases 2 and 6 wire them |
| UI shows mock data | Screens look real but nothing is saved | Expected until Phases 2 to 4 |
| Sign-in is a preview and nothing is guarded | Either button leads to onboarding, and every app page opens without signing in | Phase 2 adds real Telegram/email sign-in, sessions and a route guard |
