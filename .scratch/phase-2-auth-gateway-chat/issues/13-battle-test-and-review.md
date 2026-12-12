Status: done
Type: chore
Blocked by: 09, 10, 11
Acceptance: live local run with the dev: prefix on the shared Upstash: Telegram (dev bot via dev-poll) and web chat; Groq key removed -> fallback; test user exhausted -> tier drop; Langfuse trace visible; /code-review and /security-review findings fixed

# Battle test + reviews (orchestrator)
- Run everything like production, with the dev: prefix. Tell the owner before each live call.
- Then reviews, commit, PR, and deploy after the owner confirms.

## Comments
- 2026-12-05: battle test by hand passed (sign-in, Telegram, shared thread, time zone, "today"). Code, security, standards and spec reviews run; findings fixed or listed in `docs/status/known-issues.md`. Open: hand test of number-matching sign-in; live checks "Groq key removed" and "test user exhausted" were run as tests and a 2026-11-29 live smoke, not repeated by hand.
- 2026-12-09: number-matching sign-in and wrong-number refusal passed by hand with the real dev bot. Found: the open web Chat page didn't show Telegram turns until a reload; fixed (polling, see decisions.md). Still to hand-test: chat refresh, account linking, settings keys, usage, sign out, mobile + dark.
- 2026-12-11: hand-tested and passed: chat refresh, settings keys (wrong, right, remove), time zone, sign out. Mobile + dark mode passed on a quick look; owner wants a second pass later. Account linking has no web button, so automated tests only. Found: the Settings usage panel stays stale after a key is removed until the page is reloaded (fixed the same day: the page re-reads its data after a key is saved or removed).
- 2026-12-12: merged (PR #12), deployed and tried by the owner in production. Closed. Not done by hand: Groq-key-removed fallback and exhausted-user tier drop (tests and the 2026-11-29 live smoke cover them); Langfuse trace (no keys, owner task U1).
- Acceptance revised at close: the "Langfuse trace visible" criterion moves to owner task U1 (`docs/status/blocked-on-user.md`) and is checked when the keys exist. Everything else in the acceptance line was met.
