# Next up

In order.

1. **Phase 2: Auth, LLM gateway, chat** (on the user's "start Phase 2"). Brainstorm, spec, tickets in `.scratch/phase-2-auth-gateway-chat/` (carry-overs 01 at-least-once queue and 02 in-process worker flag are already there), then TDD.
2. **Phase 1 live half**: Render done 2026-11-29 (api live, webhook set). Pong confirmed. Vercel live (`/status` all systems go). Left: set `BUDBYTE_WEB_ORIGIN` (and later `BUDBYTE_SENTRY_DSN`) on Render, and prove CI-gated auto-deploy.
3. **Phase 5 ticket 14** quality pass (if the user wants it before Phase 8).

Then Phases 3 (memory) and 4 (commitments and nudges), one at a time.
