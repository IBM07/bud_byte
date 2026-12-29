# Telegram login (web sign-in and account linking)

Decision and alternatives: [ADR 0005](../adr/0005-telegram-web-login.md). Endpoint details: `.scratch/phase-2-auth-gateway-chat/spec.md` (Auth API).

## Sign-in flow
1. The web calls `POST /auth/telegram/start`. The api makes a random code and a two-digit number, stores the code's hash in Redis (10 min), sets the `bb_login_flow` cookie, and returns the `https://telegram.me/<bot>?start=login_<code>` link (not `t.me`: some networks block that name) with the number.
2. The web shows the number, an "Open Telegram" button and an "Open the Telegram app" button (`tg://`, needs no web page), and polls `POST /auth/telegram/status` every 1.5 s, for at most 10 minutes.
3. The user opens Telegram and taps Start.
4. The bot (worker) asks which number the web page shows: three buttons and Cancel. Nothing is signed in yet.
5. The right number creates or finds the user and marks the code `done`. A wrong number or Cancel marks it `denied`; there is one try.
6. The next poll from the same browser creates the session, sets the `bb_session` cookie, deletes the code, and returns the user.

```mermaid
sequenceDiagram
    participant W as Web
    participant A as API
    participant R as Redis
    participant T as Telegram bot
    W->>A: POST /auth/telegram/start
    A->>R: hash(code), number, browser hash, 10 min
    A-->>W: code, number, deep link + flow cookie
    loop every 1.5 s
        W->>A: POST /auth/telegram/status
        A-->>W: pending
    end
    T->>A: /start login_code (via worker)
    T-->>T: "Which number is on the web page?"
    T->>A: button press (callback_query)
    A->>R: right number: done, user id
    W->>A: POST /auth/telegram/status (with flow cookie)
    A->>R: read, create session, delete code
    A-->>W: done + Set-Cookie
```

## Why the number and the cookie
- A link can be forwarded. Without the number, whoever pressed Start signed the *sender* into their account.
- Without the cookie, someone could finish a sign-in with their own account and make another browser collect it.
- The status check is a `POST` so the Origin check covers it and no link can trigger it.

## Linking flow
A signed-in user starts with `link: true`. The flow is identical, but the bot's question names the target account, and the right number links this Telegram identity to it. The web has no button for this yet.

## Failure cases
| Case | What the user sees |
|---|---|
| Code expired or already used | Bot: "That sign-in link expired. Tap the button on the web again." Web status `expired`: offer a new link |
| Wrong number or Cancel | Bot: cancelled. Web status `denied`: offer a new link |
| Polled from another browser | `expired`; the code is not consumed |
| Telegram account already belongs to another user (link mode) | Status `conflict`; the bot and the web explain it. Nothing is merged automatically |
| Render free was asleep | The first message can take about 30-60 s. The web keeps a patient waiting state and keeps polling instead of failing |
| Too many attempts | 429 from the rate limit; the web asks to wait a moment |
| Origin or cookie problem | 403; check `BUDBYTE_WEB_ORIGIN` matches the web URL |

## Operations
- `BUDBYTE_TELEGRAM_BOT_USERNAME` (no `@`) is set per environment and is **required in production**. Dev and production use different bots; see [../services/telegram.md](../services/telegram.md).
- Production also requires `BUDBYTE_SESSION_SECRET` and `BUDBYTE_ENCRYPTION_KEY`.
- Login-code and rate-limit keys carry the Redis prefix (`prod:` or `dev:`); see [../services/upstash.md](../services/upstash.md).

- The webhook must receive `callback_query` updates; `budbyte-set-webhook` asks for them.

## Testing locally
Run the api with `BUDBYTE_REDIS_KEY_PREFIX=dev:` and the dev bot token, then run `budbyte-dev-poll`. It deletes the dev bot's webhook and long-polls Telegram, feeding updates through the same code path as the webhook. It refuses to run in production or with the `prod:` prefix. Never point the dev bot's webhook at a local api (see upstash.md).
