# Services and accounts

One file per external service or setup step. Each says what we set up, the non-secret details (name, region, plan), how we checked it works, and what to do if it breaks. **No secrets here.** Keys live in `.env` (gitignored) and the Northflank/Vercel secret stores.

| Service | File | Used for | Status |
|---|---|---|---|
| Neon (Postgres + pgvector) | [neon.md](neon.md) | Database | **done, verified 2026-11-21** |
| Northflank (api, worker, crons, Redis) | [northflank.md](northflank.md) | Backend hosting and the Redis queue | not started |
| Vercel (web) | [vercel.md](vercel.md) | Web app hosting | not started |
| Groq | [groq.md](groq.md) | Main LLM, speech-to-text | key present in `.env`, not tested yet |
| Gemini | [gemini.md](gemini.md) | First LLM fallback | not started |
| Telegram bots | [telegram.md](telegram.md) | Chat, nudges, approvals, login | bots + secrets in `.env`; webhook waits on Northflank |
| Sentry and Langfuse | [observability.md](observability.md) | Errors and LLM traces | not started (optional) |
| Email (free domain + Brevo) | [email.md](email.md) | Magic-link sign-in | not started (about a week out) |

Same status is mirrored in [../status/blocked-on-user.md](../status/blocked-on-user.md). Claude updates both after each step.
