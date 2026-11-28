# Urgent

Ordered: most urgent first.

Nothing is broken. Production api is live on Render (2026-11-29).

Worth doing soon (not blocking):
1. **Confirm the Telegram pong:** message @prod_budbyte_bot, expect `pong 🏓 DB time: …`. Closes Phase 1's first exit criterion.
2. **Vercel** (web app), then **set `BUDBYTE_WEB_ORIGIN` on Render** to the Vercel URL. See [../services/render.md](../services/render.md) "Two env vars still to add".
3. **Prove "green CI auto-deploys"** (push to `main`, check Render waits for CI).
4. **Decide ticket 14 timing** (UI quality pass now, or in Phase 8).
5. Optional: Sentry, then add `BUDBYTE_SENTRY_DSN` on Render.

Standing rule while production is live: nothing BudByte runs on the dev PC against Telegram or the job queue (no local worker, no dev webhook to a local api). Production shares the dev Redis.
