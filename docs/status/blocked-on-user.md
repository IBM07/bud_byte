# Blocked on you

Things only you can do: accounts, keys, browser logins. Claude never types credentials. Each item says what it unblocks.

| # | Task | Unblocks | Where to put the value | Status |
|---|---|---|---|---|
| 1 | Mark GitGuardian incident as false positive | Green PR #1 | GitGuardian dashboard | waiting |
| 2 | Neon account, pooled Postgres URL | Live database, Phase 2 | `.env` `BUDBYTE_DATABASE_URL` + Northflank env | **done 2026-11-21** (verified, see docs/services/neon.md) |
| 3 | Northflank account, connect repo, Redis addon | Live api + worker, Telegram "pong" | Northflank UI | waiting (deferred) |
| 4 | Groq API key | LLM chat, Phase 2 | `.env` `BUDBYTE_GROQ_API_KEY` | waiting (deferred) |
| 5 | Google AI Studio (Gemini) key | LLM fallback, Phase 2 | `.env` `BUDBYTE_GEMINI_API_KEY` | waiting (deferred) |
| 6 | Mistral / OpenRouter / NVIDIA NIM / Cloudflare keys | Extra fallbacks (optional) | `.env` | optional |
| 7 | Vercel account, import `apps/web` | Live web app | Vercel UI | waiting (deferred) |
| 8 | Sentry + Langfuse accounts | Error tracking, LLM traces | `.env` | waiting (deferred) |
| 9 | Free email domain + Brevo | Email magic-link login | `.env` | ~1 week out (user, 2026-11-15) |
| 10 | Authorize the Context7 MCP (`/mcp`) | Up-to-date library docs for Claude | Claude Code `/mcp` | done 2026-11-18 |

Already done: GitHub repo `IBM07/bud_byte`, CodeRabbit installed, both Telegram bots created, dev bot token and webhook secrets in `.env`.

Step-by-step guide: `docs/runbooks/deploy.md`.

## .env check (2026-11-21)
Set: environment, log level, migrations flag, Telegram token + both secrets, web origin, Groq key, Langfuse host, API_BASE_URL. Generated locally (hidden): session secret, encryption key.
Still empty, waiting on you: DATABASE_URL, REDIS_URL, SENTRY_DSN, GEMINI key, optional provider keys, Langfuse keys, Telegram bot username, admin Telegram id, Brevo key, email sender, test DB/Redis URLs.
