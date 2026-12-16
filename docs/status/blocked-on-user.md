# Blocked on you

Things only you can do: accounts, keys, browser logins. Claude never types credentials. Each item says what it unblocks.

| # | Task | Unblocks | Where to put the value | Status |
|---|---|---|---|---|
| 1 | Neon account, pooled Postgres URL | Database | `.env` `BUDBYTE_DATABASE_URL` | **done**: [../services/neon.md](../services/neon.md) |
| 2 | Groq API key | LLM chat, Phase 2 | `.env` `BUDBYTE_GROQ_API_KEY` | **done**: [../services/groq.md](../services/groq.md) |
| 3 | Gemini key (Google AI Studio, free) | LLM fallback, Phase 2 | `.env` `BUDBYTE_GEMINI_API_KEY` | **done**: [../services/gemini.md](../services/gemini.md) |
| 4 | Redis | Job queue, worker | `.env` `BUDBYTE_REDIS_URL` | **done**: [../services/upstash.md](../services/upstash.md) |
| 5 | Telegram bot username + your admin id | Telegram control, allowlist | `.env` | **done**: [../services/telegram.md](../services/telegram.md) |
| 6 | Authorize the Context7 MCP | Library docs for Claude | `/mcp` | done 2026-11-18 (re-authorize if it asks again) |
| 7 | **Render account** (sign up with GitHub) | Live api (+ in-process worker); Telegram "pong"; closes Phase 1 | Render UI (Blueprint from `infra/render.yaml`) | **done**: [../services/render.md](../services/render.md) |
| 8 | **Vercel** | Live web app | Vercel project `budbyte` | **done**: [../services/vercel.md](../services/vercel.md) |
| 9 | Sentry account | Error tracking | `.env`, `.env.prod`, and `BUDBYTE_SENTRY_DSN` on Render | waiting (optional): [../services/observability.md](../services/observability.md) |
| 10 | Mistral / OpenRouter / NVIDIA NIM / Cloudflare keys | Extra LLM fallbacks | `.env` | see U2-U5 below |
| 11 | Free email domain + Brevo | Email magic-link login | `.env` | waiting (Telegram login works without it) |
| 12 | GitGuardian incident 40831949 | Tidy dashboard only | GitGuardian | optional: mark false positive (PR #1 is merged; nothing blocked) |

## Phase 2 owner tasks (U1-U7)
Each links to its step-by-step. None needs a card; if a signup asks for one, stop and tell Claude. The gateway skips a provider while its key is missing, so none of these blocks coding.

| # | Task | Where | Status |
|---|---|---|---|
| U1 | Langfuse project + keys (optional; tracing is off without them) | [../services/langfuse.md](../services/langfuse.md) | waiting |
| U2 | Mistral key | [../services/mistral.md](../services/mistral.md) | key in dev `.env`, but every call returns **402 Payment Required** (2026-12-16): owner checks la Plateforme billing/plan; no card |
| U3 | OpenRouter key (free models only) | [../services/openrouter.md](../services/openrouter.md) | dev `.env` done 2026-12-16 (free tier, verified); Render + `.env.prod` waiting |
| U4 | NVIDIA NIM key | [../services/nvidia-nim.md](../services/nvidia-nim.md) | waiting |
| U5 | Cloudflare account id + Workers AI token | [../services/cloudflare.md](../services/cloudflare.md) | dev `.env` done 2026-12-16; Render + `.env.prod` waiting |
| U6 | Sentry DSN (optional) | [../services/observability.md](../services/observability.md) | waiting |
| U7 | **At deploy:** Render env vars | [../services/render.md](../services/render.md) | **done** 2026-12-12 |
| U8 | Neon branch for development (`dev`, used by `.env`). Nothing left to do; the before-real-users follow-up is in [pending.md](pending.md) | [../services/neon.md](../services/neon.md) | **done** 2026-12-12 |

U7 is in place on Render. Keep `BUDBYTE_ENCRYPTION_KEY` unchanged: saved provider keys become unreadable without it.

Already done: GitHub repo `IBM07/bud_byte`, CodeRabbit installed, both Telegram bots created, dev bot token and webhook secrets in `.env`.

Step-by-step guide: `docs/runbooks/deploy.md`.

## .env.prod
Production values (gitignored). Which variables production has, and which are still to add: [../services/render.md](../services/render.md).

## .env check (2026-11-29)
Set and verified: database, Redis, Groq, Gemini, Telegram token + both secrets + bot username + admin id, worker idle wait, web origin, Langfuse host. Generated locally: session secret, encryption key.
Still empty: Sentry DSN, Langfuse keys, Mistral/OpenRouter/NVIDIA/Cloudflare keys, Brevo key, email sender, test DB/Redis URLs (CI provides its own).
