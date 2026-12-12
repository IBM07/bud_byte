# Deploy log: Phase 2 goes live (2026-12-12)

**Snapshot, not kept up to date.** Current facts live in `docs/services/` and the status pages.

## What was deployed
- PR #12 squash-merged as `0be82a7`. Render deploy `dep-dcem7qmk1f9s73apjim0` live; Vercel deploy succeeded.
- Checked: `/healthz` 200; `/readyz` database, redis and worker ok, directly and through the web app's `/api` rewrite; `migrations.done` in the log.
- Owner tried the live site: bot reply on @prod_budbyte_bot, number-matching sign-in at https://budbyte.vercel.app, web chat, and a Telegram message appearing on the web. All passed.
- No webhook change needed: it was already registered for `message` and `callback_query`.

## Outage before the merge (2026-12-11 to 2026-12-12)
- **What:** the production api did not start. The log showed `Can't locate revision identified by '0002'`.
- **Cause:** dev and production share one Neon database. Booting the api locally ran migration `0002` on it. The deployed Phase 1 code only knew `0001`. It kept running until Render restarted it, which saving environment variables does.
- **Why no rollback:** every earlier deploy was the same code and would fail the same way. Deploying the Phase 2 code fixed it.
- **Prevention:** a separate Neon branch for development (`blocked-on-user.md`, U8). **Done 2026-12-12:** branch `dev`, used by `.env` (`../services/neon.md`).
