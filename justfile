# BudByte task runner. `just` lists recipes.
set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

default:
    @just --list

# Install all Python + JS dependencies
setup:
    uv sync --all-packages
    pnpm install

# Everything CI runs that doesn't need Docker or network services
check: lint typecheck test web-unit web-build gen-check

lint:
    uv run python -m tools.check_personal_emails
    uv run ruff check .
    uv run ruff format --check .
    pnpm lint

fmt:
    uv run ruff format .
    uv run ruff check . --fix

typecheck:
    uv run pyright
    pnpm typecheck

# Python unit tests (integration tests auto-skip without BUDBYTE_TEST_* env)
test:
    uv run pytest -q

# Python integration tests against real Postgres + Redis
test-integration:
    uv run pytest -q -m integration

# Web unit tests (pure TS modules, Node's built-in runner; no extra dependency)
web-unit:
    pnpm --filter @budbyte/web test:unit

# Web env (API_BASE_URL) comes from apps/web/.env.local, not the root .env (Next.js reads its app dir)
web-build:
    pnpm --filter @budbyte/web build

# Playwright smoke (builds the web app, uses a mock API)
e2e:
    pnpm --filter @budbyte/web test:e2e

# Regenerate the OpenAPI schema and the typed TS client
gen:
    uv run budbyte-openapi packages/api-client/openapi.json
    pnpm --filter @budbyte/api-client gen

# Fail if generated files are stale (used by CI)
gen-check: gen
    git diff --exit-code -- packages/api-client

# Run the API locally (needs Postgres + Redis, see infra/compose.yml)
dev-api:
    uv run budbyte-api

dev-worker:
    uv run budbyte-worker

# Receive the dev bot's updates by long-polling (no webhook); refuses prod
dev-poll:
    uv run budbyte-dev-poll

# Web dev server; API_BASE_URL from apps/web/.env.local (see web-build)
dev-web:
    pnpm --filter @budbyte/web dev

docker-build:
    docker build -f infra/Dockerfile -t budbyte-api .

# The Windows program in dist/BudByte (Windows only). CI also makes the installer.
pc-build:
    uv sync --all-packages --group build
    uv run pyinstaller services/daemon/installer/budbyte.spec --noconfirm --distpath dist --workpath build/pc

# Offline evals from recorded cassettes (no keys, no network)
eval:
    uv run python -m evals.harness --mode replay --tasks route,injection,companion,extract_memory,extract_commitment,parse_commitment,where_was_i,profile_propose,desktop

# Re-embed the recall bank and queries with the REAL Cloudflare model (uses quota; run on purpose)
eval-embed:
    uv run python -m evals.embed_sets

# Record real reranker scores for the ambient recall eval (real Cloudflare quota, tiny)
eval-rerank:
    uv run python -m evals.rerank_sets

# Re-record cassettes with LIVE provider calls (manual; needs provider keys)
eval-record:
    uv run python -m evals.harness --mode record --tasks route,injection,companion,extract_memory,extract_commitment,parse_commitment,where_was_i,profile_propose,desktop
    uv run python -m evals.harness --mode replay --tasks route,injection,companion,extract_memory,extract_commitment,parse_commitment,where_was_i,profile_propose,desktop --prune
