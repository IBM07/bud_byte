# Telegram bots

**Status: both bots created; dev token, both webhook secrets, `BUDBYTE_TELEGRAM_BOT_USERNAME=budbyte_dev_bot` and `BUDBYTE_ADMIN_TELEGRAM_ID` (the owner's personal id, not the bot's) are in `.env` (2026-11-28). Webhook not set yet** (needs the deployed api URL).

Telegram is a first-class client: chat, nudges, approvals and remote desktop control all work from the phone.

## What exists
- A prod bot and a dev bot, created with @BotFather. Tokens and the two generated webhook secrets (`BUDBYTE_TELEGRAM_WEBHOOK_SECRET`, `BUDBYTE_TELEGRAM_PATH_SECRET`) are in `.env`.
- Set in `.env` (2026-11-28): `BUDBYTE_TELEGRAM_BOT_USERNAME=budbyte_dev_bot` and `BUDBYTE_ADMIN_TELEGRAM_ID`. `.env.prod` uses `prod_budbyte_bot`; its token is pasted there by the owner.

## To do
1. After the api is live on Render: run `budbyte-set-webhook <api-url>` with `.env.prod` (see the runbook, section 4). Expected reply when you message the bot: `pong 🏓 DB time: …`.
2. After Vercel: BotFather `/setdomain` with the Vercel domain (Telegram Login widget).

## Rules
Only the allowlisted Telegram user can control the desktop. Rotate a token with BotFather `/revoke` if it ever leaks.
