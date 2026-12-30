Status: done (live 2026-12-16; checked against the code 2026-12-30)
Type: feature
Blocked by: 08
Acceptance: e2e green in CI mode; screenshots light/dark phone/desktop

# 10 Web Memory, profile, Today card, chat forget actions on real API

Spec: [../spec.md](../spec.md). Copied from the approved plan; the spec wins on conflict.

### 4.15 Web (T10): `apps/web`
- Read `apps/web/AGENTS.md`, `docs/agents/ui.md` and `design-system/budbyte/MASTER.md` first. Use the impeccable skill for the touched screens (Operate register).
- **`lib/data/types.ts`:**
  - `Profile` gains `version: number`.
  - `Episode.apps` stays (send `[]`).
  - Add `ChatAction {type: "forget"; memoryId: string; label: string}` and `ChatMessage.actions?: ChatAction[]`.
- **`lib/data/index.ts`:**
  - `getMemoryData()`: `requireMe()`, then `Promise.all([apiGet("/memories?limit=500"), apiGet("/profile")])`, mapped from snake_case to the existing camelCase types (`mapMemory`, `mapProfile` in a new `lib/data/map.ts` with unit tests if the web has a unit runner; otherwise keep them tiny and covered by e2e). A null result → redirect to sign-in (same as `getChat`).
  - `getHome()`: the episode from `/episodes/latest` and `recentlyRemembered` from `/memories?limit=3`. Commitments and approvals stay preview.
  - `listMemories()` becomes real too.
- **`lib/data/actions.ts`:** make these real: `pinMemory` → `PATCH /api/memories/{id} {pinned}`; `editMemory` → `PATCH {content}`; `forgetMemory` → `DELETE`; `saveProfile(markdown, version)` → `PUT /api/profile` (409 → `{ok:false, error:"Your profile changed somewhere else. Reload to see the latest."}`); `decideProfileProposal(id, "accept"|"reject")` → `POST .../apply|dismiss` (409 stale → a friendly error). Add `addMemory(content, kind)` and `searchMemories(q)`. Follow the existing `setProviderKey` error-handling style.
- **`lib/preview.ts`:** remove `"/memory"` from `PREVIEW_ROUTES`. `/today` stays (commitments are still preview until Phase 4).
- **Memory screen:**
  - `profile-panel.tsx` passes `version` and updates it from the response.
  - `memory-list.tsx` keeps the instant client filter. When the query is ≥ 3 chars, also call `searchMemories` (debounced 300 ms, abort the previous request) and show a "Closest matches" group for results not already shown.
  - Empty states: no memories yet → "Tell BudByte something to remember, on Telegram or in Chat." An empty profile gets its own copy.
- **`today/where-was-i.tsx`:**
  - Replace the toast button with a link button "Continue in chat" → `/chat`.
  - Render the apps chips only when `apps.length > 0`.
  - Handle `summary === null` (show only the title + time).
  - Update the empty-state copy to the conversation-based wording: "Once you've chatted with BudByte for a bit, this shows where you left off."
- **Chat (`chat/chat-thread.tsx`, `lib/chat-stream.ts`):** read `actions` from history and from the SSE `done` event. Render them under the buddy bubble as small buttons ("Forget: {label}") plus "Keep". Forget calls `actions.forgetMemory`, then shows "Forgotten" inline (optimistic, rolls back on failure).
- **Mock API (`e2e/mock-api.mjs`):** add in-memory implementations of every new endpoint with seed data (reuse `lib/data/seed.ts` content where possible). Make the Origin check apply to the new mutations. Add a `__mock/state` hook to preset an episode or a proposal.
- **e2e:**
  - `memory.spec.ts`: list, pin, edit, forget, search by meaning, profile save, version conflict, proposal apply.
  - `today.spec.ts`: the card with a summary, without a summary, and the empty state.
  - `chat.spec.ts`: the forget action buttons.
  - Use `getByRole`/`getByLabel`/`getByTestId` locators and no sleeps. Run in CI mode: `CI=1 pnpm --filter @budbyte/web exec playwright test --workers=2`.
- **Visual check:** screenshot Memory, Today and Chat in light + dark at 390×844 and 1440×900. Check the console for errors.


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


## Comments
