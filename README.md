# BudByte

> Your buddy that remembers, nudges and does.

BudByte is an open-source AI companion for forgetful and busy people. Tell it things once and it remembers them. It notices the promises you make, nudges you at the right moment, and with your approval does tasks on your Windows PC. You can control all of it from Telegram while you're away.

**Status:** early preview, live ([web](docs/services/vercel.md), [api](docs/services/render.md)): chat, memory, to-dos and nudges work on Telegram and the web; controlling a Windows PC is being tested ([how it works](docs/desktop/README.md)). Details: [current phase](docs/status/current-phase.md) and [where things run](docs/services/README.md). See the [roadmap](#roadmap).

## Architecture
```
Telegram ─┐                    ┌─ Redis (queues, rate limits, scheduler)   [Upstash]
Web app ──┼─► FastAPI api ─────┤
Desktop ──┘   (Render)         └─ Postgres + pgvector (memory, checkpoints) [Neon]
  [Vercel]        │
                  └─► worker (in-process): LangGraph agents · LLM gateway (free multi-provider fallback)
```
Design decisions live in [`docs/adr/`](docs/adr). Everything runs on free tiers that need no credit card.

## Repository layout
| Path | What |
|---|---|
| `services/api` | Python 3.12 · FastAPI api, worker, cron entrypoints, Alembic migrations |
| `apps/web` | Next.js 16 web app (Vercel) |
| `packages/api-client` | Typed TS client generated from the OpenAPI schema |
| `infra/` | Dockerfile, local compose stack, fallback Render blueprint |
| `docs/` | ADRs, runbooks, spikes, retros, agent conventions |
| `.scratch/` | Specs and tickets (local markdown tracker) |

## Develop
Prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/), Node 22 + pnpm, [just](https://just.systems). Docker is optional; it's used for the local Postgres and Redis.

```bash
just setup        # install Python + JS deps
cp .env.example .env
just check        # lint, types, unit tests, web build, codegen drift
just e2e          # Playwright smoke test
docker compose -f infra/compose.yml up -d db redis   # optional: real deps (background)
just dev-api      # http://localhost:8000/docs
just dev-worker
just dev-web      # http://localhost:3000
```

Deploying: [`docs/runbooks/deploy.md`](docs/runbooks/deploy.md).

## Roadmap
1. **Foundations**: scaffold, CI, deploy skeleton ([audit](docs/status/phase-1-audit.md))
2. **Auth (Telegram sign-in), LLM gateway, chat**: live 2026-12-12 (magic link later)
3. Memory + "Where was I?"
4. Commitments and adaptive nudges
5. **Design system and app UI** (built ahead, on sample data), plus the 3D landing page ([how it works](docs/frontend/landing.md))
6. Windows desktop daemon (approved actions)
7. Self-improving loop and hardening
8. Beta and launch

## Privacy
Your data is stored on our servers, and some free LLM providers we use may train on prompts. A full `PRIVACY.md` ships before launch.

## License
[MIT](LICENSE)
