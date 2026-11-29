# Services and accounts

One file per external service or setup step. Each says what we set up, the non-secret details (name, region, plan), how we checked it works, and what to do if it breaks. **No secrets here.** Keys live in `.env` (gitignored) `.env.prod` (gitignored, production values) and the Render/Vercel env settings.

| Service | File | Used for | Status |
|---|---|---|---|
| Neon (Postgres + pgvector) | [neon.md](neon.md) | Database | **done, verified 2026-11-21** |
| Upstash (Redis) | [upstash.md](upstash.md) | Job queue, dedupe, rate limits | **live**; shared by dev and production for now |
| Render | [render.md](render.md) | Backend hosting (api + in-process worker) | **live** (Sentry variable still to add) |
| Northflank | [northflank.md](northflank.md) | (was backend hosting) | **dropped**: requires a card |
| Vercel (web) | [vercel.md](vercel.md) | Web app hosting | **live** |
| Groq | [groq.md](groq.md) | Main LLM, speech-to-text | **key verified 2026-11-29** |
| Gemini | [gemini.md](gemini.md) | First LLM fallback | **key verified 2026-11-28** |
| Telegram bots | [telegram.md](telegram.md) | Chat, nudges, approvals, login | **live** (prod bot webhook on Render) |
| Sentry and Langfuse | [observability.md](observability.md) | Errors and LLM traces | not started (optional) |
| Email (free domain + Brevo) | [email.md](email.md) | Magic-link sign-in | not started (about a week out) |

Each row's details (URLs, IDs, dates, verification) live only in its file. [../status/blocked-on-user.md](../status/blocked-on-user.md) links here instead of repeating them.
