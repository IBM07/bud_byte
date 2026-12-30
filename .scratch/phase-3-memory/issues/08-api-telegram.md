Status: done (live 2026-12-16; checked against the code 2026-12-30)
Type: feature
Blocked by: 05, 06, 07
Acceptance: Route + Telegram tests pass; just gen clean; just check green

# 08 HTTP API, /where /profile /forget, inline buttons, just gen

Spec: [../spec.md](../spec.md). Copied from the approved plan; the spec wins on conflict.

### 4.12 HTTP API (T8): `routes/memory.py`, `routes/profile.py`, `routes/episodes.py`
- Register the routers where `routes/settings.py` is registered in `main.py`. Use the same patterns: `CurrentUser = Annotated[User, Depends(current_user)]`, `Db`, `check_rate` for mutations (limit 60/min/user; copy the `KEY_SAVE_LIMIT` usage pattern). The Origin check is global middleware already.
- Responses use snake_case pydantic models.

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/memories` | `limit` (1–500, default 200), `cursor`, `kind` | `{items: MemoryOut[], next_cursor: str \| null}` |
| GET | `/memories/search` | `q` (1–500 chars), `k` (1–20, default 10) | `MemoryOut[]` (adds `score`) |
| POST | `/memories` | `{content: 1..300, kind}` | `201 MemoryOut` (trust trusted, source web, salience 0.7; embed now, NULL on failure) |
| PATCH | `/memories/{id}` | `{content?, kind?, pinned?}` (at least one) | `MemoryOut`; 404 if not the user's |
| DELETE | `/memories/{id}` | | `204`; 404 if not the user's |
| GET | `/profile` | | `ProfileOut{markdown, version, updated_at, proposal: ProposalOut\|null, revisions: RevisionOut[]}` |
| PUT | `/profile` | `{markdown: ≤4000, version}` | `ProfileOut`; `409 {"error":"version_conflict"}` |
| POST | `/profile/proposals/{id}/apply` | | `ProfileOut`; `409 {"error":"stale_proposal"}` |
| POST | `/profile/proposals/{id}/dismiss` | | `204` |
| GET | `/episodes/latest` | | `EpisodeOut \| null` (`{id, title, summary, open_threads, started_at, ended_at, channels}`) |

- `MemoryOut = {id, kind, content, source, trust, strength, pinned, created_at, last_recalled_at}`. `GET /chat/messages` items gain `actions: [{type, memory_id, label}]` (empty list by default). The SSE `done` event gains `actions`. Find `_produce` in `routes/chat.py` and add it to the done payload model.
- **Tests (`test_memory_routes.py`, `test_profile_routes.py`, `test_episode_routes.py`):** 401 without a session; 403 on a bad Origin for mutations; cross-user access → 404 (create two users); validation 422s; pagination cursor round trip; 429 after the limit; `just gen` regenerates `packages/api-client`.


### 4.13 Telegram (T8): commands + buttons
- **`telegram/commands.py::handle_command`:**
  - `/where`: show the context card via `memory.episodes.where_was_i`.
  - `/profile`: show the profile markdown as plain text (or "Your profile is empty. Tell me about yourself and I'll suggest one."), plus a pending proposal with Apply/Dismiss buttons.
  - `/forget`: reply with "Tell me what to forget, e.g. 'forget my old address'."
  - `CommandContext` gains `memory: MemoryService | None`. The worker passes `chat.memory`.
- **Context card text** (plain text, no parse_mode), built in a pure function `telegram/cards.py::where_card(card, now, tz) -> str`:
  ```
  📍 Where you left off ({relative, e.g. "2 hours ago"})
  {title}

  {summary}

  Loose ends:
  • {thread}
  ```
  With no episode: "Nothing to pick up yet. Once we've talked for a bit, I'll keep track of where you left off." A missing summary omits that block.
- **Buttons:**
  - `telegram_reply.reply_to_message` returns the actions from `TurnDone` and attaches inline buttons to the **last** message part: one row per action `("Forget: {label}", "mem:f:{memory_id}")` plus `("Keep everything", "mem:k")`.
  - Profile buttons: `("Apply", "prof:a:{rev_id}")`, `("Dismiss", "prof:d:{rev_id}")`.
  - Callback data must be ≤ 64 bytes (a UUID is 36): assert in a test.
- **`handle_callback`:** dispatch by prefix: `login:` (existing), `mem:` and `prof:` → new `telegram/memory_buttons.py`.
  - Resolve the user from `from_id` with a lookup-only `repo.user_by_telegram(db, tg_id) -> User | None` (new). Never create a user here.
  - `mem:f:<id>` → `memory.forget(user_id, [id])` → edit the message to "Forgotten ✅" (0 rows → "That was already gone.").
  - `mem:k` → "Okay, I'll keep it."
  - `prof:a` → apply (Stale → "Your profile changed since I suggested this, so I dropped the suggestion.").
  - `prof:d` → dismiss.
  - All of these are scoped by user_id, so a forwarded button can't touch another user's data.
- **Tests:** card formatting (pure); each callback path, including another user's id → "already gone" with nothing deleted; the 64-byte assertion; command routing.


## Comments
