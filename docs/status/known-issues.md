# Known issues

| Issue | Impact | Plan |
|---|---|---|
| GitGuardian flags a local compose password in commit 67a175c | PR #1 shows one red check | False positive: the password is throwaway and local-only, and compose now reads it from `LOCAL_PG_PASSWORD`. The user marks it in the dashboard. |
| The git guardrail hook scans the whole command text | Commands that only *mention* force-push or reset phrases get blocked | Workaround: `git commit -F <file>`. Retro candidate. |
| No Docker on the dev PC | Integration tests and the Docker build run only in CI | Accepted; CI covers them |
| Windows: stopping `pnpm start` can leave the `node` child holding port 3100 | Playwright then reuses the stale server and the smoke test fails | Kill the leftover `node` process on 3100 before running e2e locally |
| Chat replies in preview are canned (keyword rules in `mock-reply.ts`) | Chat feels real but isn't smart | Phase 2 swaps in the LLM gateway stream |
| UI shows mock data | Screens look real but nothing is saved | Expected until Phases 2 to 4 |
