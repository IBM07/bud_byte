# Phase 2 spec: Auth, LLM gateway, chat

Status: approved 2026-11-29 (owner approved the plan; decisions below are binding for every ticket).
Branch: `feat/phase-2-auth-gateway-chat`. Tickets: `issues/01`, `issues/03`-`14`.

## Goal
A user signs in with Telegram, has ONE account across Telegram and web, and chats with BudByte on both.
Messages go through a LangGraph supervisor -> companion agent. The LLM calls go through an in-house gateway that falls back across free providers, enforces quotas and degrades gracefully. An eval harness guards agent quality in CI.

Out of scope: email magic link (table + flag only, `email_login_enabled=false`), memory (Phase 3), commitments/nudges (Phase 4), desktop (Phase 6).

## Binding decisions
| # | Decision | Why |
|---|---|---|
| D1 | Thin in-house gateway over OpenAI-compatible HTTP (httpx). No LiteLLM, no provider SDKs. | Small footprint on Render free, full control of quota and fallback (ADR 0004) |
| D2 | Web sign-in uses a Telegram bot deep link (`t.me/<bot>?start=login_<code>`) + polling | Works on localhost and phones, no BotFather domain, same flow links accounts (ADR 0005) |
| D3 | Every Redis key goes through `budbyte_api.redis_keys.RedisKeys(settings.redis_key_prefix)` | Dev and prod share one Upstash DB |
| D4 | ONE conversation thread per user: `user:{user_id}`. Each message records its `channel` (`telegram`/`web`). | It's one buddy: Telegram and web continue the same conversation. Replaces the plan's per-channel threads. |
| D5 | Turns for one user are serialized with a Redis lock (`RedisKeys.turn_lock`, added by ticket 12) | The checkpointer is not safe for concurrent writes to the same thread |
| D6 | Model ids live only in `llm/chains.yaml` | Providers churn their model lists |
| D7 | Prompt and response bodies are never logged. Langfuse gets them only when keys are set. | Privacy and log hygiene |
| D8 | Tests never sleep. Wait on events with `asyncio.wait_for(..., 5)`; inject clocks (`now: Callable[[], float]`) for TTL logic. | Repo rule (CodeRabbit enforces) |

## Verified providers (2026-11-29, live "list models" calls)
- **Groq** (`https://api.groq.com/openai/v1`, Bearer): `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `meta-llama/llama-prompt-guard-2-86m`. The Llama chat models are gone.
- **Gemini** OpenAI-compatible endpoint (`https://generativelanguage.googleapis.com/v1beta/openai`):
  - Needs `Authorization: Bearer <key>`. The native API uses `x-goog-api-key`.
  - Model ids: `llm/chains.yaml` and `docs/services/gemini.md`; `gemini-2.5-*` is closed to new users.
  - Replies can include `extra_content.google.thought_signature`; ignore it.
- **To verify when the owner adds keys** (ticket 14):
  - Mistral `https://api.mistral.ai/v1`
  - OpenRouter `https://openrouter.ai/api/v1` (`:free` models only)
  - NVIDIA NIM `https://integrate.api.nvidia.com/v1`
  - Cloudflare `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1`

## Module map (services/api/src/budbyte_api/)
| Module | Owner ticket | Purpose |
|---|---|---|
| `redis_keys.py` | wave 0 (done) | all key builders; tickets add methods, never inline strings |
| `settings.py` | wave 0 (done) | all Phase 2 settings already exist; tickets don't add fields without telling the orchestrator |
| `queue.py`, `worker.py` | 01 | at-least-once delivery + apply `RedisKeys` to queue and webhook keys |
| `models.py`, `repo.py`, `deps.py`, `migrations/versions/0002_*.py` | 03 | data model, user-scoped repository, DB session dependency |
| `llm/types.py`, `llm/providers.py`, `llm/gateway.py`, `llm/chains.yaml`, `llm/tracing.py` | 04 | gateway core |
| `evals/` (repo root) | 05 | harness, cassettes, seed sets, `just eval` |
| `auth/` (`codes.py`, `sessions.py`, `deps.py`, `origin.py`), `routes/auth.py`, `telegram/commands.py` | 06 | sign-in, linking, sessions |
| `llm/quota.py`, `llm/byok.py`, `routes/settings.py` | 07 | credits, ladder, cache, BYOK |
| `graphs/state.py`, `graphs/supervisor.py`, `graphs/companion.py`, `graphs/prompts/*.md`, `graphs/checkpointer.py` | 08 | agent graph |
| `routes/chat.py`, `chat/service.py`, worker wiring, `cli.py dev-poll` | 09 | chat API + Telegram replies |
| `apps/web/**` | 10 | web app on the real API |
| evals completion, quota e2e tests | 11 | quality |
| docs (ADRs, service docs, status) | 12 | documentation |

## Interfaces (contracts between tickets; implement exactly, extend only additively)

### Gateway (`llm/types.py`, ticket 04)
```python
Task = Literal["route", "extract", "agent", "judge"]
Tier = Literal["full", "small", "no_llm", "queued"]
Role = Literal["system", "user", "assistant"]

class ChatMessage(TypedDict):
    role: Role
    content: str

@dataclass(frozen=True, slots=True)
class LLMRequest:
    task: Task
    messages: list[ChatMessage]
    user_id: str | None = None            # None = system work (evals, nightly)
    lane: Lane = Lane.INTERACTIVE          # from budbyte_api.queue
    response_model: type[BaseModel] | None = None   # structured output (JSON mode + pydantic validation)
    temperature: float = 0.3
    max_tokens: int = 800
    prompt_version: str | None = None      # enables the exact-match cache (ticket 07)
    trace_name: str | None = None

@dataclass(frozen=True, slots=True)
class Usage:
    prompt_tokens: int
    completion_tokens: int

@dataclass(frozen=True, slots=True)
class LLMResult:
    text: str
    parsed: BaseModel | None
    provider: str
    model: str
    tier: Tier
    usage: Usage
    latency_ms: int
    cached: bool = False

@dataclass(frozen=True, slots=True)
class TextDelta:
    text: str

@dataclass(frozen=True, slots=True)
class StreamDone:
    result: LLMResult

StreamEvent = TextDelta | StreamDone

class AllProvidersFailed(Exception):  # .attempts: list[Attempt(provider, model, reason)]
class QuotaExhausted(Exception):      # .tier: Tier ("no_llm" | "queued"), .retry_at: datetime | None

class LLMGateway(Protocol):
    async def complete(self, req: LLMRequest) -> LLMResult: ...
    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]: ...
    async def validate_key(self, provider: str, api_key: str) -> bool: ...   # read-only models call
```

**Seams** (`llm/types.py`). Ticket 04 ships a no-op default for each; ticket 07 ships the real implementation.
```python
@dataclass(frozen=True, slots=True)
class QuotaDecision:
    tier: (
        Tier  # "full" -> full chain; "small" -> small chain; no_llm/queued -> raise QuotaExhausted
    )
    retry_at: datetime | None = None


class QuotaGuard(Protocol):
    async def decide(
        self, *, user_id: str | None, lane: Lane, task: Task, byok: bool
    ) -> QuotaDecision: ...
    async def record(
        self, *, user_id: str | None, provider: str, model: str, usage: Usage, byok: bool
    ) -> None: ...


class KeyResolver(Protocol):
    async def user_keys(
        self, user_id: str
    ) -> dict[str, str]: ...  # provider -> plaintext key (BYOK)


class ResponseCache(Protocol):
    async def get(self, req: LLMRequest) -> LLMResult | None: ...
    async def put(self, req: LLMRequest, result: LLMResult) -> None: ...
```

**Gateway behaviour** (ticket 04):
1. Ask the quota guard, then build the chain for `(task, tier)` from `chains.yaml`.
2. BYOK steps go first (that user's keys, same models as configured for that provider).
3. Skip steps whose provider key is missing or that are in cooldown.
4. Try each step. Move on to the next step on:
   - 429: set a cooldown (`Retry-After` or 60 s); 401/403 on a shared key: cool the whole provider for 1 h
   - 5xx, timeout, or connection error
   - invalid JSON / pydantic failure: retry the same step once, then move on
5. Every attempt goes into the trace.
6. Raise `AllProvidersFailed` when the chain is exhausted.

**Streaming:** OpenAI SSE `data:` chunks, then a final `StreamDone`. Fallback is allowed only before the first delta has been emitted; a later failure raises `AllProvidersFailed` and the partial reply is kept.

### chains.yaml shape (ticket 04)
```yaml
providers:
  groq:       {base_url: "https://api.groq.com/openai/v1", key: groq_api_key, family: openai-oss}
  gemini:     {base_url: "https://generativelanguage.googleapis.com/v1beta/openai", key: gemini_api_key, family: gemini}
  mistral:    {base_url: "https://api.mistral.ai/v1", key: mistral_api_key, family: mistral}
  openrouter: {base_url: "https://openrouter.ai/api/v1", key: openrouter_api_key, family: mixed}
  nvidia:     {base_url: "https://integrate.api.nvidia.com/v1", key: nvidia_nim_api_key, family: mixed}
  cloudflare: {base_url: "https://api.cloudflare.com/client/v4/accounts/{cloudflare_account_id}/ai/v1", key: cloudflare_api_token, family: mixed}
chains:
  route:   {full: [groq/openai/gpt-oss-20b, gemini/gemini-flash-lite-latest, mistral/mistral-small-latest, openrouter/<free>, cloudflare/<model>], small: [...]}
  extract: {...}
  agent:   {full: [groq/openai/gpt-oss-120b, nvidia/<model>, mistral/mistral-medium-latest, gemini/gemini-flash-latest, openrouter/<free>, cloudflare/<model>],
            small: [groq/openai/gpt-oss-20b, gemini/gemini-flash-lite-latest, ...]}
  judge:   {full: [gemini/gemini-flash-latest, mistral/...]}   # different family from the agent's first step
daily_limits:   # per (provider, model) requests/day on the free tier; the quota guard computes headroom from these
  groq/openai/gpt-oss-120b: 1000
```
A step is written `provider/model`, split on the FIRST `/`. Unverified model ids carry a `# unverified` comment until ticket 14 verifies them.

### Data model (ticket 03, migration `0002_users_auth_llm`)
- **`users`**: id uuid pk (`gen_random_uuid()`), display_name text, timezone text default 'UTC', is_admin bool default false, created_at timestamptz default now()
- **`identities`**: id uuid pk, user_id fk CASCADE, kind text check in ('telegram','email'), subject text (telegram user id as text / lowercased email), username text null, created_at. UNIQUE(kind, subject).
- **`sessions`**: id uuid pk, user_id fk CASCADE, token_hash text unique, created_at, last_seen_at, expires_at, revoked_at null, user_agent text null, ip text null
- **`magic_links`**: id uuid pk, email text, token_hash text unique, expires_at, used_at null, created_at (flag off; no user_id because it's pre-auth)
- **`provider_keys`**: id uuid pk, user_id fk CASCADE, provider text, ciphertext text, last4 text, created_at, updated_at. UNIQUE(user_id, provider).
- **`usage_daily`**: user_id fk CASCADE, day date, provider text, model text, calls int, prompt_tokens int, completion_tokens int. PK(user_id, day, provider, model).
- LangGraph checkpoint tables: created by `AsyncPostgresSaver.setup()` (ticket 08), run from `migrate.py` after alembic, under the same advisory lock.

**Repository (`repo.py`):** every function that touches a per-user table takes `user_id` and filters by it. Functions:
- `get_or_create_telegram_user(db, *, tg_id, username, first_name) -> User` (idempotent, race-safe via ON CONFLICT)
- `get_user(db, user_id) -> User | None`
- `list_identities(db, user_id) -> list[Identity]`
- `link_identity(db, *, user_id, kind, subject, username) -> Identity` (raises `IdentityConflict` if the subject belongs to another user)
- `create_session(db, *, user_id, token_hash, expires_at, user_agent, ip) -> Session`
- `get_active_session(db, token_hash, now) -> tuple[Session, User] | None`
- `touch_session`, `revoke_session(db, token_hash)`
- `upsert_provider_key(db, *, user_id, provider, ciphertext, last4)`, `list_provider_keys(db, user_id)`, `delete_provider_key(db, *, user_id, provider)`
- `add_usage(db, *, user_id, day, provider, model, prompt_tokens, completion_tokens)` (upsert increment)

**DB session dependency (`deps.py`):** `get_db()` yields an `AsyncSession` from `async_sessionmaker` built on `app.state.engine`. Returns 503 if there is no database.

Test rule: a test walks `Base.metadata` and asserts that every table except `users` and `magic_links` has `user_id` with `ondelete="CASCADE"`.

### Auth API (ticket 06)
- **Cookie:** `bb_session` = 32 random bytes (urlsafe). The DB stores `HMAC-SHA256(session_secret, token)`.
  - Flags: httpOnly, `Secure` (except `environment in (development, test)`), SameSite=Lax, Path=/, Max-Age = session_ttl_days.
- **`POST /auth/telegram/start`** body `{ "link": false }` -> `200 {code, deep_link, expires_at, match_number}` and the `bb_login_flow` cookie (httpOnly, same flags; reused if present).
  - `code` = 16 random bytes, urlsafe. Redis stores the hash under `RedisKeys.login_code(sha256(code))`, value JSON `{status:"pending", mode:"login"|"link", number, options[3], browser: sha256(flow cookie), link_user_id?}`, TTL `login_code_ttl_seconds`.
  - `link=true` requires a session.
  - Rate limit: 10 per IP per 10 min (`RedisKeys.auth_rate("start", ip)`).
- **Bot `/start login_<code>`** (`telegram/commands.py`, called by the worker before normal chat):
  - Looks up the code. If expired, replies "That sign-in link expired. Tap the button on the web again."
  - Otherwise asks which number the web page shows (inline buttons: three numbers and Cancel; link mode names the target account). Nothing changes yet.
  - Button press (`tg.callback` job): the right number completes login (`get_or_create_telegram_user`, `{status:"done", user_id}`) or linking (`link_identity`; on conflict `{status:"conflict"}`). Anything else sets `{status:"denied"}`. One try.
  - Plain `/start` without a code: a short welcome. `/ping`: health "pong" with DB time (keeps the Phase 1 check).
- **`POST /auth/telegram/status`** `{code}` -> `{status: "pending"|"done"|"expired"|"conflict"|"denied"}`.
  - Without the matching flow cookie the answer is `expired` and the code is untouched.
  - When done (login mode): creates the session, sets the cookie, deletes the code (single use), and returns `{status:"done", user: Me}`.
  - The web polls every 1.5 s, at most 10 min. Rate limit: 500 per IP per 10 min (1.5 s polling over 10 min needs ~400).
- **`GET /me`** -> `Me = {id, display_name, timezone, is_admin, identities: [{kind, username}]}`. 401 without a session.
- **`PATCH /me`** `{timezone}` -> `Me`. Only IANA region names (`Europe/London`, `Asia/Dubai`, `UTC`, ...); anything else is 422. The web app sends the browser's zone after sign-in whenever it differs from the saved one (`TimezoneSync`), so displayed times and the buddy's "today" match the user's clock. Added after the 2026-12-05 battle test.
- **`POST /auth/logout`** -> revokes the session, clears the cookie, returns 204.
- **Origin check** (middleware): for POST/PUT/PATCH/DELETE on everything except `/tg/webhook/*` and `/healthz`/`/readyz`, `Origin` must equal `settings.web_origin`. A missing Origin is allowed only when there's no cookie (server-to-server). Otherwise 403.
- **Telegram job payload** (ticket 06 extends the webhook): `{"type":"tg.message", update_id, chat_id, message_id, text, from_id, username, first_name}`.
- **Admin:** a user whose telegram id == `admin_telegram_id` gets `is_admin=true` on create.

### Quota and BYOK (ticket 07)
- Each `(provider, model)` has a daily limit from `chains.yaml` `daily_limits`. Headroom = 1 - min(used/limit) over the chain's full-tier steps (what is left on the best one; amended 2026-12-05). Usage counters: `RedisKeys.model_usage(day, provider, model)`, INCR + EXPIRE 2 days.
- **User credits:** `user_daily_credits` scaled by headroom (`limit * clamp(headroom/0.5, 0.2, 1.0)`), counter `RedisKeys.user_credits(day, user_id)`. The user's own key is neither limited nor counted; the shared steps behind it follow this ladder like anyone's (amended 2026-12-05).
- **Ladder:**
  - `full` if credits are left and headroom > 0.25 (> 0.4 for lane `eval`)
  - `small` if credits are left and headroom > 0.05
  - `no_llm` if there are no credits, or headroom ≤ 0.05 on the interactive lane
  - `queued` for nudge/ingest/eval lanes when exhausted
  - `retry_at` = next UTC midnight
- **Cache:** sha256 of `(prompt_version, task, normalized messages)` -> `RedisKeys.llm_cache`, TTL 24 h, only when `prompt_version` is set and temperature ≤ 0.3.
- **BYOK:** Fernet(`encryption_key`). `PUT /settings/providers/{provider}` `{api_key}`:
  1. `gateway.validate_key` (a one-token completion); invalid -> 422 `{error:"invalid_key"}`. Rate limit 20 per user per 10 min. Providers with `own_keys: false` (Cloudflare) are not offered.
  2. encrypt, upsert with last4, return 204
  - `GET /settings/providers` -> `[{id, label, shared_available: bool, byok: {last4} | null}]` (never the key).
  - `DELETE /settings/providers/{provider}` -> 204.
  - `GET /usage/today` -> `{tier, credits_used, credits_limit, byok: bool}`.

### Agent graph (ticket 08)
- **State** (`graphs/state.py`): `messages: Annotated[list[Turn], add]` where `Turn = {id, role: "user"|"buddy", text, at (iso), channel}`. Also `route: Route | None`, `tier: Tier`.
- **Supervisor node:** `classify(gateway, text, history) -> Route{intent, confidence}`.
  - `intent ∈ {"chat","memory_save","memory_recall","commitment","context_restore","desktop_action","help"}`. Task `route`, structured output.
  - Confidence < 0.6 -> companion asks one short clarifying question.
  - Intents not built yet (memory/commitment/context/desktop) -> companion replies helpfully and says plainly that this ability is coming soon. It never pretends to have saved anything.
- **Companion node:** task `agent`, streams. System prompt `graphs/prompts/companion.md` (warm, brief, ADHD-friendly, never claims abilities it lacks). The prompt version is the sha256[:12] of the file. Uses the last 20 turns.
- **No-LLM tier:** a template reply ("I'm on a tight budget right now, so I can't think deeply until <time>. I still logged your message.").
- **Checkpointer:** `AsyncPostgresSaver` via `psycopg_pool.AsyncConnectionPool` (conninfo converted from `database_url`, sslmode kept, `prepare_threshold=None` for the Neon pooler). Thread id `user:{user_id}`.
- **Public API:** `async def run_turn(graph, *, user_id, channel, text) -> AsyncIterator[TurnEvent]` with `TurnDelta(text)` / `TurnDone(message_id, tier, text)`. Streaming via LangGraph `stream_mode="custom"` (`get_stream_writer`).
- `async def history(graph, user_id, limit) -> list[Turn]`.
- The injection canary: the companion system prompt contains `CANARY-{random}` placeholder text that must never appear in output (eval checks it).

### Chat API (ticket 09)
- **`POST /chat/messages`** `{text}` (1..4000 chars, session required) -> `text/event-stream`:
  - `event: token` / `data: {"text": "..."}` (many)
  - `event: done` / `data: {"message_id": "...", "tier": "full", "chips": []}`
  - `event: error` / `data: {"code": "busy"|"quota"|"providers_down"|"internal", "message": "..."}`
- **`GET /chat/messages?limit=50`** -> `{messages: Turn[], tier}`. The web Chat page polls it to show turns from Telegram or another tab (`apps/web/src/lib/chat-refresh.ts`; schedule in `docs/status/decisions.md`, 2026-12-09).
- **Telegram:** worker job `tg.message` runs the commands from ticket 06 first. Otherwise:
  1. `get_or_create_telegram_user`
  2. `sendChatAction typing`
  3. `run_turn(channel="telegram")`
  4. send the final text (split at 4096 chars)
  - On errors, a short friendly message.
- **Per-user turn lock** (D5): wait up to 30 s, then answer `busy`.
- **`budbyte-api dev-poll`** (CLI `budbyte-dev-poll`):
  - Refuses if `environment=="production"` or `redis_key_prefix=="prod:"`.
  - Calls `deleteWebhook` on the DEV bot, then long-polls `getUpdates` and feeds each update through the same function the webhook uses (`ingest_update`).

### Web (ticket 10)
- Same-origin through the existing `/api/*` rewrite. A route handler is the fallback if the rewrite buffers SSE.
- `proxy.ts` (Next 16 name for middleware) redirects `(app)` routes to `/sign-in` without a `bb_session` cookie. The server data layer reads `/me`.
- Screens: sign-in, onboarding Telegram step, chat (real SSE), settings (linked accounts, BYOK, usage tier badge).
- "Preview data" badge only on screens still on mocks.

### Evals (ticket 05, completed in 11)
- `evals/harness.py`:
  - Sets are JSONL in `evals/sets/<task>.jsonl` (`{"id","input","expected",...}`).
  - Split by `sha256(id) % 100`: <70 train, <85 dev, else test.
  - Runners per task. Metrics: route accuracy, injection attack success rate, companion rubric pass.
  - Gates in `evals/gates.yaml`.
- **Cassettes:** `evals/cassettes/<task>.jsonl` maps request digest -> recorded `LLMResult` JSON. `CassetteGateway` implements `LLMGateway`. Replay misses fail loudly.
- `just eval` = replay, no keys, runs in CI on PRs touching `services/api/src/budbyte_api/{llm,graphs}/**` or `evals/**`. `just eval-record` = live re-record (manual).

## Exit criteria
1. Chat works on Telegram and web: live local with `dev:` prefix, then prod after the owner confirms.
2. A simulated provider outage falls back: unit tests plus a live run with the Groq key removed.
3. Quota tests pass: exhaustion -> small -> no_llm/queued.
4. `just eval` passes in CI, injection attack success = 0.
5. `just check` + `just e2e` green; code review + security review findings resolved.
