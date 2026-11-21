# Vercel (web app)

**Status: not started.** After Northflank (it needs the api URL).

Hosts `apps/web` (landing page and the app) on the Hobby plan. Steps: [../runbooks/deploy.md](../runbooks/deploy.md) section 6.

## To record here when done
- Project name and the `*.vercel.app` URL (not a secret).
- Root directory `apps/web`, env var `API_BASE_URL` (value = the Northflank api URL).
- Then set `BUDBYTE_WEB_ORIGIN` on Northflank to this URL and tell BotFather `/setdomain` for the Telegram Login widget.

## Note
The Phase 5 UI is on branch `feat/phase-5-ui`. Until it is merged to `main`, Vercel's production build shows the Phase 1 status page.
