# Pending (started, not finished)

| Item | State | Next step |
|---|---|---|
| Phase 1 live deploy | **Render + Vercel live** 2026-11-29 | Pong confirmed; `/status` all systems go. Left: auto-deploy proof. Checklist in [phase-1-audit.md](phase-1-audit.md) |
| Render env vars | 2 still to add | `BUDBYTE_WEB_ORIGIN` = `https://budbyte.vercel.app` (now); `BUDBYTE_SENTRY_DSN` (after Sentry). Steps in [../services/render.md](../services/render.md) |
| Separate production Redis | Shared with dev for now | New Upstash account + database before real users ([../services/upstash.md](../services/upstash.md)) |
| Phase 5 ticket 14 (quality pass) | Open | User picks timing: now or Phase 8 |
