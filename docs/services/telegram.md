# Telegram bots

**Status: both bots created; dev token, both webhook secrets, `BUDBYTE_TELEGRAM_BOT_USERNAME=budbyte_dev_bot` and `BUDBYTE_ADMIN_TELEGRAM_ID` (the owner's personal id, not the bot's) are in `.env` (2026-11-28). Prod bot webhook set 2026-11-29** to https://budbyte-api.onrender.com (Render). The dev bot has no webhook.

Telegram is a first-class client: chat, nudges, approvals and remote desktop control all work from the phone.

## What exists
- A prod bot and a dev bot, created with @BotFather. Tokens and the two generated webhook secrets (`BUDBYTE_TELEGRAM_WEBHOOK_SECRET`, `BUDBYTE_TELEGRAM_PATH_SECRET`) are in `.env`.
- Set in `.env` (2026-11-28): `BUDBYTE_TELEGRAM_BOT_USERNAME=budbyte_dev_bot` and `BUDBYTE_ADMIN_TELEGRAM_ID`. `.env.prod` uses `prod_budbyte_bot`; its token is pasted there by the owner.

## To do
1. ~~Set the prod webhook~~ done 2026-11-29 (`uv run --env-file .env.prod budbyte-set-webhook https://budbyte-api.onrender.com`; prod token verified with `getMe` = prod_budbyte_bot). Pong **confirmed 2026-11-29 03:37 IST**: `/start` + 4 messages to @prod_budbyte_bot, 5 `pong 🏓 DB time: …` replies, each within seconds.
   While production is live, don't point the **dev** bot's webhook at a local api (shared Redis; see `upstash.md`).
2. After Vercel: BotFather `/setdomain` with the Vercel domain (Telegram Login widget).

## Rules
Only the allowlisted Telegram user can control the desktop. Rotate a token with BotFather `/revoke` if it ever leaks.
