# Fix all open BudByte issues: one plan, one PR

## Context
PR #24 is live. The open problems are spread over several lists, and some of those lists are out of date. This plan fixes the real ones on one branch, corrects the lists, and closes Phases 3 and 4. No new features, no database migration, no prompt changes.

**AI questions:** 0 for evals (no recording is planned). About 10 normal messages for one hand test on this PC. If a fix turns out to need a recording, I stop and ask with a number.

---

# Part 1: the plan in simple words

## Phase 0. Start
- New branch `fix/live-issues-3` from `docs/live-check-round-2`, so your 2 unpushed commits go in the same PR.
- Write your live test results in the docs, also "asked after forgetting" and "Delete + Cancel".

## Phase 1. Live bugs
1. **Export and delete (32).** Code answers, not the AI. `/export`, "export my data" and "delete my account" get a clear answer: on the web "go to Settings, Your data", on Telegram "send /export" or "send /deleteaccount". Nothing is exported or deleted by the sentence itself. Other Telegram commands typed on the web get a pointer to the right page.
2. **Old lists (33).** Memory shows the new list when you come back to it. A search, an open edit and a forget waiting for Undo stay. **To-dos, Today, Profile and nudge settings copy their data the same way.** I prove the fault with a test first, then fix those that have it. Memory and To-dos also refresh when you return to the window.
3. **"Alright forget this" (34).** More filler words. And if the search finds nothing and the message ends in "this", "that" or "it", the buddy looks at what was just said. You still have to tap the button.

## Phase 2. Memory bugs
4. A corrected memory stays pinned.
5. The buddy reads the whole profile (4000 characters), also for to-dos.
6. Suggestions work for long profiles: more room for the answer, only when the profile is long.
7. A dismissed suggestion stays away, also when it is worded a little differently. A suggestion with something new still comes.
8. Editing the profile removes the old suggestion, so it can't fail any more.
9. Slow embeddings: wait 3 seconds, not 10, then skip them for 30 seconds. The buddy uses word search meanwhile.

## Phase 3. Reliability and evals
10. A full recording goes to a separate file and replaces the real one only when complete.
11. Sourcery findings: fix four, leave three (list below).
12. A shutdown in the middle of a Telegram message no longer records it twice.
13. A Telegram message sent during a web reply is tried again by itself, up to 3 times (about 90 seconds). Only then does the bot ask you to send it again.
14. Summaries and profile suggestions go through the reply guard. Links you wrote yourself stay.
15. Secret-scan false alarm: use an obviously fake value and ignore the one old finding.

## Phase 4. Web and landing
16. The board scrolls when you drag near the top or bottom edge.
17. Arrow keys work in the theme switch.
18. Browser tests wait until the page is ready.
19. Landing: the control bar no longer covers text with reduced motion on phones; sticky notes are not black in dark mode; the trust card fits on short landscape phones. The cause of the black notes is not known yet: I look for it first.

## Phase 5. Small real bugs from known-issues.md
20. Double-tapping Forget on Telegram can bring a used button back.
21. A forgotten card can flash in search results, or not come back after a failed delete.
22. A forwarded correction leaves the wrong old memory active.
23. A broken job is dropped without a clear log line; two API answers (409) are missing from the API docs.

## Phase 6. Test, review, close
- All checks and browser tests on this PC, then a hand test on the dev bot and local web.
- Code and security review of this branch, plus the skipped Phase 3 reviews. Real findings are fixed here.
- Check Phase 3 tickets 03 to 11 against the code and close them.
- Look for leftover test users in the dev database. **I ask before deleting.**
- Phase 3 and Phase 4 retros, docs, memory.

## Phase 7. Your three yeses
1. **I ask before I push** and open the PR. Then CI must be green (integration tests run only there).
2. **I ask before I merge**, because that puts it live.
3. After the deploy I check the logs and give you a short list of live tests.

## Already fixed, so I only correct the docs
- **Usage panel shows twice:** it is a hidden copy the page loader keeps for a moment, not something users see. The browser tests wait for it since PR #21.
- **Dead AI providers** (Mistral, NVIDIA): done in PR #23.
- **Groq 400 on "Where was I?"**: the answer limit was raised in PR #24. I check the logs once.
- `03-phase-3-leftovers.md` says item 1 waits for a deploy: it is live. `urgent.md` and `next-up.md` list finished things.

## What I leave out, and why
| Item | Why |
|---|---|
| "Remember" (31) and the extra AI call when nothing was saved | You parked it; same code |
| Rerank only reads the first 1000 characters | The model can't read more |
| `chains.yaml` must have a `rerank:` block | Good: a broken file should stop the start |
| `evals/rerank_sets.py` runs outside the limits | A tool started by hand, costs almost nothing |
| Today does not refresh on window focus | It could start an AI summary each time; coming back to the page does refresh it |
| Forget/Keep choice kept after reload, actions of a cut-off reply | Forget is already kept; Keep changes nothing |
| Search index speed, `usage_daily`, push instead of polling | No problem at this size; new work |
| Correction not found when no words match | Needs new eval rows and AI questions |
| Eval keyword matching, other test-only minors | Would change eval scoring; no user sees it |
| Quota error codes, Sentry option | Replies read fine; Sentry is off |
| Jagged 3D on phones, Alex cut off in chapter 5, tall cards | Speed trade-off or accepted by you |
| Lighthouse, axe, real-phone speed (ticket 14) | Checks, not bugs; you choose when |
| Devices page, link Telegram from the web | Phase 6 / email login |
| CodeRabbit limits, Vercel deploy gate, Windows and Docker notes | Not app bugs |

## Needs your decision (I only list them)
Separate production Redis. A dev database without production data. Evals sharing the live AI limit. Optional keys (Langfuse and others) and Sentry.

---

# Part 2: details for the build

Copy this plan to `.scratch/live-fixes-3/plan.md` first. I build it myself in this session (executing-plans), one commit per phase or smaller. Every bug: failing test, see it fail, fix, see it pass.

**Constraints:** no prompt file changes; eval request digests must not change (`evals/cassette.py` hashes messages, temperature, max_tokens), proven by a full replay; gates stay; never commit `new_feature_IBM_suggestion/` or `budbyte_pro - Copy.pdf` (stage files by name, never `git add -A`); check the database host is dev before every local api boot.

### Phase 1
- **32.** New `graphs/app_reply.py`: `app_reply(text: str, channel: str) -> str | None`. Slash commands: first word, web only. Plain words: the whole message must match (polite words and "how do I / can I / I want to" allowed), so "remind me to export my data" and "don't delete my account" do not match. The supervisor calls it before `classify`, only when trust is "trusted"; new `AgentState["direct"]`, reset every turn; `_after_supervisor` goes to companion; companion answers with the existing `by_code`. `TurnDone.todos_handled=True`, so ingest extracts nothing. The exact phrase "delete my account" on Telegram keeps its current path (`account_commands.confirms_delete`).
  Tests: `tests/test_app_reply.py` (matches and non-matches per channel), `test_graph.py` (no gateway call, history kept, next turn normal, forwarded text ignored), `test_chat_service.py` (skip_extract true).
- **33.** `memory-list.tsx`: when `initial` changes, take the new list, minus ids in `pending`, minus ids forgotten here (new `gone` ref, because a delete sent while leaving runs later on the server), plus edits still being saved, plus a card open for editing. `MemoryCard` sets `draft` from `m.content` when Edit opens. `use-todos.ts`: same idea with saves in flight and `removed`. `profile-panel.tsx`: take the new profile only in view mode with nothing in flight, else when the edit ends; keep the tab badge in step. `nudges-section.tsx`: take it when not dirty. Merge rules live in a pure `lib/fresh-list.ts` with unit tests. New `lib/use-focus-refresh.ts`: `router.refresh()` on focus or visible, at most every 30 s, Memory and To-dos only.
  Tests: e2e in `memory`, `todos`, `today`, `settings` specs: visit, leave by link, change through the mock, return. Plus search kept, edit kept, Undo kept, a forget sent while leaving does not reappear.
- **34.** `graphs/forget_reply.py`: more filler words (alright, right, hey, cool, well, hmm, oh, actually, great, thanks, buddy, sure, fine, maybe, wait, pls, anyway...); `ends_pointing(text) -> bool`: at most 6 words, last non-filler word is this/that/it/them/those/these/both. `graphs/memory.py`: `_forgettable` first; empty and `ends_pointing` then the open offer or `_just_mentioned`.
  Tests: `test_forget.py`: "alright forget this", "righty scrap that", and "forget my gym code" with no hit still asks.

### Phase 2
- **Pin:** in `_mark_superseded` (`memory/store.py`) copy `pinned` to the new row; this covers every supersede and merge path. Same place for item 22: an untrusted correction that hits a trusted row retires its untrusted original. Integration tests in `test_memory_integration.py`. There is no local Postgres, so I reproduce once on the dev database inside a transaction that is rolled back.
- **Profile length:** `PROFILE_CHARS` in `graphs/memory.py` and `graphs/commitments.py` becomes `MAX_MARKDOWN`. Test: a fact at character 3500 reaches the prompt.
- **max_tokens:** in `propose_request`, 900 up to 1000 characters, then rising to 3000 at 4000. Eval profiles are at most 88 characters, so digests stay.
- **Dismissed:** `drop_refused(current, after, refused) -> str` in `memory/profile.py`. It works per changed block (difflib) and puts a block back when all its changed lines were refused before. "Same" means at least 0.8 word overlap and no new number, date or name (reuse `adds_details`). `ProfileTx.refused(user_id, limit=20)` reads dismissed revisions that have `decided_at`. When the app itself drops a suggestion it leaves `decided_at` empty, so that does not count as a refusal and no migration is needed.
- **409:** `ProfileService.save` drops a pending suggestion when the text changed, in the same transaction; the panel calls `onProposalChange` after save and undo.
- **Embeddings:** `embed(texts, *, timeout)`: 3 s interactive, 10 s ingest. `_metered_failed` sets a 30 s cooldown on `Timeout` and `ConnectFailed`, for rerank too. Tests in `test_embeddings.py`, `test_llm_gateway.py`: the second call in a turn does not wait.

### Phase 3
- **Cassette:** `RecordingGateway(fresh=True)` writes `<task>.jsonl.partial`; `commit()` does `os.replace`. `_record` commits only when the run finished without errors in any row; otherwise the old file stays and the partial path is printed. Ignore `*.partial` in git. `prune` writes the same way.
- **Sourcery, fixed:** too many rerank texts raises `RerankUnavailable`; `touch_memories` returns the ids still there and `ambient` drops the others; `ChainConfig` refuses an embed or rerank provider other than cloudflare; both daily counters use one date.
- **Twice recorded:** `ChatService.turn(..., message_id=None)`; Telegram passes `uuid5(NAMESPACE_URL, f"tg:{update_id}").hex`. `run_turn`: if that id already has a reply, yield it without running the graph; the supervisor does not add a user turn that is already there. Test with `MemorySaver`, stopped after the supervisor and after the companion; to-dos are not doubled.
- **Busy:** in `reply_to_message`, re-raise `TurnBusy` while `_attempts + 1 < MAX_ATTEMPTS` (the worker already retries); the last try sends `BUSY`. Other users' messages run between tries. Known limit: two messages sent during one long web reply can swap order.
- **Guard:** `guard_text` gets `allow: frozenset[str]`. Episode title, summary and loose ends allow nothing. Profile draft and reason allow words from the current profile and the trusted memories.
- **gitleaks:** fake value in `test_logging.py`; add `0be82a7735f3ab035634c3b9f145091b18b05dc4:services/api/tests/test_logging.py:generic-api-key:25` to `.gitleaksignore`.

### Phase 4
Read `docs/agents/ui.md`, `apps/web/AGENTS.md` and `docs/frontend/landing.md` first.
- **Board:** edge scroll while dragging in `todo-board.tsx` (requestAnimationFrame, 80 px zones, stops on drop), and the card stays under the finger. e2e at 390 px: Upcoming to Today with Today off screen.
- **Theme:** move the arrow-key code of `filter-pills.tsx` to `lib/use-roving-radio.ts` and use it in `theme-toggle.tsx`.
- **Tests ready:** `ready(page)` in `e2e/fixtures.ts` waits for React to be attached; used by `goto` and `reload`; remove the retry loops it makes needless.
- **Landing:** bottom room in the stacked layout for `[data-chapter-bar]`; two-column trust card in the `side:` layout at 844x390; notes: compare both themes on the real GPU, find the cause (`props/clutter.ts`, `materials/world-material.ts`, `uniforms.ts`), then fix. Screenshots at 390, 844x390 and 1440, both themes.

### Phase 5
- Telegram double tap: keep the last edit per message, as `_todo_press` already does.
- Search flash and restore: part of the 33 rework, own tests.
- Worker: bad ids give `worker.bad_job_dropped`, no retry. Add the 409 responses, then `just gen`.

## Verification
1. `just check`.
2. `CI=1 pnpm --filter @budbyte/web exec playwright test --workers=2`.
3. Replay all eval tasks (no AI): every gate passes and there is no cassette miss. That proves no recording is needed.
4. Hand test on dev, after checking the database host: 32, 33, 34, pin and correct, edit profile with a suggestion waiting, Telegram during a web reply.
5. `/code-review`, `/security-review`; the same for the Phase 3 code (PR #19 and #20).
6. After your yes: push, PR, CI green with integration tests. After your second yes: merge, check `/readyz` and the logs, then your live tests.
