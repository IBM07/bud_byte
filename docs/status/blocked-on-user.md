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
| 9 | Sentry + Langfuse accounts | Error tracking, LLM traces | `.env`, `.env.prod`, and `BUDBYTE_SENTRY_DSN` on Render | waiting (optional; Langfuse useful in Phase 2) |
| 10 | Mistral / OpenRouter / NVIDIA NIM / Cloudflare keys | Extra LLM fallbacks | `.env` | optional |
| 11 | Free email domain + Brevo | Email magic-link login | `.env` | waiting (Telegram login works without it) |
| 12 | GitGuardian incident 40831949 | Tidy dashboard only | GitGuardian | optional: mark false positive (PR #1 is merged; nothing blocked) |

Already done: GitHub repo `IBM07/bud_byte`, CodeRabbit installed, both Telegram bots created, dev bot token and webhook secrets in `.env`.

Step-by-step guide: `docs/runbooks/deploy.md`.

## .env.prod
Production values (gitignored). Which variables production has, and which are still to add: [../services/render.md](../services/render.md).

## .env check (2026-11-29)
Set and verified: database, Redis, Groq, Gemini, Telegram token + both secrets + bot username + admin id, worker idle wait, web origin, Langfuse host. Generated locally: session secret, encryption key.
Still empty: Sentry DSN, Langfuse keys, optional provider keys, Brevo key, email sender, test DB/Redis URLs (CI provides its own).
