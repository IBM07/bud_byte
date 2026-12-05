Status: open
Type: chore
Blocked by: 09, 10, 11
Acceptance: live local run with the dev: prefix on the shared Upstash: Telegram (dev bot via dev-poll) and web chat; Groq key removed -> fallback; test user exhausted -> tier drop; Langfuse trace visible; /code-review and /security-review findings fixed

# Battle test + reviews (orchestrator)
- Run everything like production, with the dev: prefix. Tell the owner before each live call.
- Then reviews, commit, PR, and deploy after the owner confirms.

## Comments
- 2026-12-05: battle test by hand passed (sign-in, Telegram, shared thread, time zone, "today"). Code, security, standards and spec reviews run; findings fixed or listed in `docs/status/known-issues.md`. Open: hand test of number-matching sign-in; live checks "Groq key removed" and "test user exhausted" were run as tests and a 2026-11-29 live smoke, not repeated by hand.
