# Telegram login (web sign-in and account linking)

Decision and alternatives: [ADR 0005](../adr/0005-telegram-web-login.md). Endpoint details: `.scratch/phase-2-auth-gateway-chat/spec.md` (Auth API).

## Sign-in flow
1. The web calls `POST /auth/telegram/start`. The api makes a random code, stores its hash in Redis (10 min), and returns the `t.me/<bot>?start=login_<code>` link.
2. The web shows "Open Telegram" and polls `GET /auth/telegram/status?code=...` every 1.5 s, for at most 10 minutes.
3. The user taps the link; Telegram opens the bot with `/start login_<code>` and the user taps Start.
4. The bot (worker) finds the code, creates or finds the user from the Telegram id, marks the code `done`, and replies "Signed in on the web".
5. The next poll sees `done`, creates the session, sets the `bb_session` cookie, deletes the code, and returns the user. The web redirects into the app.

```mermaid
sequenceDiagram
    participant W as Web
    participant A as API
    participant R as Redis
    participant T as Telegram bot
    W->>A: POST /auth/telegram/start
    A->>R: store hash(code), pending, 10 min
    A-->>W: code, deep link
    loop every 1.5 s
        W->>A: GET /auth/telegram/status
        A-->>W: pending
    end
    Note over T: user taps the link, then Start
    T->>A: /start login_code (via worker)
    A->>R: mark done, user id
    T-->>T: reply "Signed in on the web"
    W->>A: GET /auth/telegram/status
    A->>R: read, create session, delete code
    A-->>W: done + Set-Cookie
```

## Linking flow
A signed-in user starts with `link: true`. The bot flow is identical, but the code carries the current user's id and the bot links the Telegram identity to that user instead of creating one. Same code, same polling, no second mechanism.

## Failure cases
| Case | What the user sees |
|---|---|
| Code expired or already used | Bot: "That sign-in link expired. Tap the button on the web again." Web status `expired`: offer a new button |
| Telegram account already belongs to another user (link mode) | Status `conflict`; the bot and the web explain it. Nothing is merged automatically |
| Render free was asleep | The first message can take about 30-60 s. The web keeps a patient waiting state ("Waking BudByte up, this can take up to a minute") and keeps polling instead of failing |
| Too many attempts | 429 from the rate limit; the web asks to wait a moment |
| Origin or cookie problem | 403; check `BUDBYTE_WEB_ORIGIN` matches the web URL |

## Operations
- `BUDBYTE_TELEGRAM_BOT_USERNAME` (no `@`) is set per environment and is **required in production**. Dev uses the dev bot (`budbyte_dev_bot`), production the prod bot; see [../services/telegram.md](../services/telegram.md).
- Production also requires `BUDBYTE_SESSION_SECRET` and `BUDBYTE_ENCRYPTION_KEY`.
- Login-code and rate-limit keys carry the Redis prefix (`prod:` or `dev:`); see [../services/upstash.md](../services/upstash.md).

## Testing locally
Run the api with `BUDBYTE_REDIS_KEY_PREFIX=dev:` and the dev bot token, then run `budbyte-dev-poll`. It deletes the dev bot's webhook and long-polls Telegram, feeding updates through the same code path as the webhook. It refuses to run in production or with the `prod:` prefix. Never point the dev bot's webhook at a local api (see upstash.md).
