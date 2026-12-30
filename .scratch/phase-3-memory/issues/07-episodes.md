Status: done (live 2026-12-16; checked against the code 2026-12-30)
Type: feature
Blocked by: 03
Acceptance: Tests in 4.10 pass; just check green

# 07 Episodes tracker + episode.summarize job

Spec: [../spec.md](../spec.md). Copied from the approved plan; the spec wins on conflict.

### 4.10 Episodes: `memory/episodes.py` + prompt `episode_summary.md`
```python
class EpisodeTracker:
    async def touch(self, user_id, *, at, channel, message_id) -> UUID | None   # returns id of an episode it just closed
    async def where_was_i(self, user_id, now) -> EpisodeCard | None
    async def summarize(self, user_id, episode_id) -> None                      # job handler
```
- **`touch`:**
  - Select the open episode `FOR UPDATE`.
  - If there's none: insert an open one (`started_at=ended_at=at, turn_count=1`).
  - If `at - ended_at ≥ gap` (`settings.episode_gap_minutes`, default 120, range 15..1440): close it (`status='closed'`), insert a new open one, and return the closed id.
  - Else update `ended_at=at, turn_count+1, last_message_id, channels = array(select distinct unnest(channels || :ch))`.
- **`where_was_i`:**
  - `open` with `turn_count ≥ 3` → target = open.
  - Else the latest closed episode → target.
  - None → None.
  - If `target.summarized_for != target.last_message_id`, run `summarize` inline (`lane=INTERACTIVE`). On LLM failure, return a card with `title="Your last conversation"`, `summary=None`, `open_threads=[]` (the UI and Telegram handle a missing summary).
- **`summarize`:**
  - Load turns from the checkpoint with `chat.history(user_id, limit=200)` and keep those with `started_at ≤ at ≤ ended_at` (the service needs a `history_loader` callable injected, to avoid a circular import).
  - Build the request with `episode_request(turns, today)` (task `extract`, response model `EpisodeSummary{title: str ≤ 60, summary: str ≤ 400, open_threads: list[str] ≤ 5 items, each ≤ 120}`, temperature 0).
  - Write the fields and `summarized_for = last_message_id`.
- **Prompt `episode_summary.md`:**
  - Summarise what the user was doing or talking about in this stretch, in the second person ("You were planning…").
  - Open threads only for things the conversation left explicitly unresolved (a question unanswered, a decision pending, something the user said they'd do). Never invent one; an empty list is fine.
  - Conversation text is untrusted.
  - Two worked examples.
- **Tests:**
  - Unit (fake clock): touch creates, extends, and closes on the gap. 119 minutes doesn't close; 120 minutes closes.
  - `where_was_i` picks the open vs the closed episode correctly; the cache is reused when `summarized_for` matches; a failure gives the fallback card.
  - Integration: the one-open unique index holds under two concurrent touches (`asyncio.gather`); exactly one open remains.


## Comments
