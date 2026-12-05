# 5. Telegram web login

Date: 2026-11-29 · Status: accepted (implemented in Phase 2)

## Context
The web app must sign users in with Telegram and, with the same flow, link a Telegram account to an existing web session. It must work on localhost during development, on phones, and on the production domain, with no cost and no extra accounts.

## Options
| Criterion | (a) Bot deep link + polling | (b) Telegram Login Widget | (c) Telegram OAuth / OpenID-style login |
|---|---|---|---|
| How | Web shows a button to `t.me/<bot>?start=login_<code>`; the bot confirms; the web polls for the result | Telegram's JS widget returns signed user data; server checks the HMAC | Newer Telegram login based on OAuth/OpenID. **To verify, not relied on.** |
| Localhost | Works | No (needs a public domain set with BotFather `/setdomain`) | Unknown |
| Mobile UX | Good: opens the Telegram app, one tap on Start | Fair to poor: confirmation happens inside Telegram anyway | Unknown |
| Desktop UX | Good: opens Telegram Desktop, one extra tap | Best: one tap in a popup | Unknown |
| Security | Single-use hashed code, short TTL, rate limits; identity comes from Telegram itself | HMAC-verified payload; third-party JS/iframe on our page | Unknown |
| Setup | Bot username only (`BUDBYTE_TELEGRAM_BOT_USERNAME`) | `/setdomain` per domain and per bot; no localhost | Unknown |
| Account linking | Same flow, `mode=link` | Needs a second code path | Unknown |

## Decision
Use **(a) the bot deep link with web polling** (spec D2). The flow and operations are in [../auth/telegram-login.md](../auth/telegram-login.md).

**Production recommendation:** keep the deep link as the primary sign-in everywhere. Later, optionally add the Login Widget on the production domain as a one-tap desktop convenience. It would feed the same session system (same cookie, same user lookup by Telegram id), so it adds a button, not a second auth model. Option (c) is worth a look when we revisit, but nothing depends on it.

## Security properties
- The login code is 16 random bytes; only its SHA-256 is stored in Redis, single use, 10-minute TTL (`BUDBYTE_LOGIN_CODE_TTL_SECONDS`).
- Rate limits on starting a login and on polling, per IP.
- Session cookie `bb_session`: httpOnly, Secure (except development/test), SameSite=Lax. The database stores only an HMAC of the session token, keyed with `BUDBYTE_SESSION_SECRET`.
- Origin check on every state-changing request except the Telegram webhook and health probes.
- No silent account merges: linking a Telegram id that already belongs to another user is refused with an explicit conflict.

## Amendment 2026-12-05 (security review)
Deep-link login is open to forwarding: the recipient's tap signed in the sender. Added number matching in the bot, a cookie binding the result to the requesting browser, and `POST` for the status check. Details: [../auth/telegram-login.md](../auth/telegram-login.md).

## Consequences
- Sign-in needs the Telegram app, which is the product's main client anyway.
- On Render free the api may be asleep; the web shows a patient waiting state (see the flow doc).
- Dev and production use different bots, so each environment needs its own bot username setting.
