Status: open
Type: feature
Blocked by: 03
Acceptance: deep-link login end to end in tests (start -> bot /start login_ -> status done sets the cookie -> /me); link flow and conflict; expired and already-used codes; logout revokes; the Origin middleware returns 403; rate limits; cookie flags per environment; the webhook job carries from_id, username and first_name

# Auth API (Telegram deep link)
Implement "Auth API" in ../spec.md.

Files:
- `auth/codes.py`, `auth/sessions.py`
- `auth/deps.py` (`current_user`, `optional_user`)
- `auth/origin.py` (middleware)
- `routes/auth.py`, including GET /me
- `telegram/commands.py` (`handle_command(ctx, job) -> bool`)
- `routes/telegram.py`: extend the job payload
- `worker.py`: call `handle_command` before the existing reply
- `main.py`: register the router and the middleware
- tests

Add any new key builders to `redis_keys.py`. Use the `repo.py` functions; no SQL in routes.
