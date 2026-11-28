# Vercel (web app)

**Status: LIVE since 2026-11-29** at https://budbyte.vercel.app. `/status` shows "All systems go".

Hosts `apps/web` (landing page and the app) on the Hobby plan (free, non-commercial: move before monetising).

## What we set up (no secrets)
| Item | Value |
|---|---|
| Account | ibrahimaejaz@gmail.com (username `ibrahimaejaz-8485`), team "Ibrahim's projects" (`team_PjRe95BI6lOgk7r5QcBC4x5R`), Hobby |
| Project | `budbyte` (`prj_bEysAi8H2Cf9w0AljHRNWlTYNb8P`). The team also holds the owner's other projects: never touch them |
| Git | Linked to GitHub `IBM07/bud_byte`, production branch `main` (every push to `main` deploys; PR branches get previews) |
| Root directory | `apps/web` (pnpm workspace; `@budbyte/api-client` comes from `packages/`) |
| Framework / Node | Next.js / **22.x** (Vercel defaulted to 26.x; set to match CI) |
| Env vars | `API_BASE_URL=https://budbyte-api.onrender.com` (production, preview, development). Nothing secret. |
| URLs | **https://budbyte.vercel.app** (production), plus `budbyte-ibrahims-projects-f305c6c7.vercel.app` and `budbyte-git-main-...` |
| First deploy | `dpl_4xnNPUvaGCR8LAnYWgGjGWF5meDs`, commit `8d4d872`, built in ~1 min |

## How it talks to the api
Browser calls go to `/api/*` on the Vercel domain, and `next.config.ts` rewrites them to `API_BASE_URL`. Cookies stay first-party, and the browser never calls Render directly. Server components call `API_BASE_URL` directly.

## Verification (2026-11-29)
- `/`, `/status`, `/today` return 200; `/status` shows **"All systems go"**.
- `/api/healthz` and `/api/readyz` (through the rewrite) return 200 with database, redis and worker `ok`.

## How it was created (Vercel CLI, no dashboard)
The CLI (v61.1.0, already installed and logged in) was used through `vercel api`:
1. `POST /v11/projects` with name, `framework: nextjs`, `rootDirectory: apps/web`, `gitRepository {github, IBM07/bud_byte}`, and the env var.
2. `PATCH /v9/projects/<id>` with `nodeVersion: 22.x`.
3. `POST /v13/deployments` with `target: production` and `gitSource {github, repoId 1458466080, ref main}`.
Gotcha: in Git Bash, prefix with `MSYS_NO_PATHCONV=1`, or `/v2/...` paths get rewritten into Windows paths.

## Still open
- **Render `BUDBYTE_WEB_ORIGIN`** must be set to `https://budbyte.vercel.app` (owner does it in the Render dashboard; `.env.prod` already has it).
- **BotFather `/setdomain`** for @prod_budbyte_bot = `budbyte.vercel.app` (Telegram Login widget, Phase 2).
- **Deploy only after CI:** Vercel deploys every push to `main` immediately; it doesn't wait for GitHub checks. Since `main` only gets squash-merged PRs that already passed CI, the risk is small. If we want a hard gate, Vercel's "Deployment Checks" setting can wait for named GitHub checks.

## If something goes wrong
- Bad deploy: Vercel dashboard > budbyte > Deployments > previous one > **Promote** (or `vercel promote <url>`).
- `/status` says it can't reach the api: check https://budbyte-api.onrender.com/readyz (Render may be waking up: ~30-60 s) and that `API_BASE_URL` is right.
