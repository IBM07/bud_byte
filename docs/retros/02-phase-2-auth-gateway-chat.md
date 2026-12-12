# Retro: Phase 2 (auth, LLM gateway, chat)

2026-12-12. Deploy record: `docs/status/deploy-log-2026-12-12.md`.

| What happened | Why | Fix |
|---|---|---|
| Production api stopped starting before the merge | Dev and prod share one Neon database, so a local boot migrated production | Separate Neon branch for dev: owner task U8, **done 2026-12-12** (PR #16, `docs/services/neon.md`). `CLAUDE.md` now says to check the loaded database host before every local boot |
| Two CI checks failed on the PR after everything passed locally | The PR was opened only at the end. Integration tests run only in CI, and CI used a newer Python | Python pinned in `.python-version`. For the next phase: push the branch and open a draft PR early so CI runs while building |
| CodeRabbit did not review PR #12 | It skips automatic reviews on repos under 10 stars | Noted in `CLAUDE.md`: trigger it by hand. Local reviews stay the gate |
| GitGuardian flagged an invented login code in a test | High-entropy test string | Use obviously fake values in new tests. No code change: the commit stays in history. Owner marks incident 43089855 false positive |
| Open web Chat did not show Telegram turns; usage panel stayed stale after a key change | No test or spec line covered a change made elsewhere on the page or on another client | Both fixed with browser tests. Specs for later phases should say how each screen learns about changes |
| The api can link accounts but the web has no button | The exit criteria did not list the screen | Listed in `known-issues.md` |

Not checked by hand in ticket 13: provider fallback with the Groq key removed and the tier drop for an exhausted user (both covered by tests and a 2026-11-29 live smoke), and a Langfuse trace (no keys yet).
