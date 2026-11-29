# Mistral (LLM fallback)

**Status: waiting for owner** (task U2 in [../status/blocked-on-user.md](../status/blocked-on-user.md)).

Mid-chain fallback for route/extract and agent tasks (spec chains; ADR 0002, [0004](../adr/0004-thin-llm-gateway.md)). Endpoint: `https://api.mistral.ai/v1` (OpenAI-compatible, Bearer key).

## Sign up (free, no card)
1. Go to console.mistral.ai and create an account (email or Google).
2. Choose the free **Experiment** plan when asked to pick a plan. It may ask for phone verification; that is normal. **If any step asks for a card, stop and tell Claude** (not confirmed either way).
3. In the console open API Keys, create a key, and copy it once.
4. Put it in `.env` as `BUDBYTE_MISTRAL_API_KEY` (and later in `.env.prod` / Render env). Never in chat, code or docs.

## Free limits
Rate-limited free tier with low requests per minute and a monthly token allowance. **Exact numbers not confirmed here; check the console limits page.** The gateway's `daily_limits` in `llm/chains.yaml` is where the number we plan around lives.

## Privacy
The free tier may use prompts to train models. Disclosed to users in `PRIVACY.md`.

## How Claude verifies
A read-only `GET https://api.mistral.ai/v1/models` with the key (HTTP 200), key never printed. Model ids in `chains.yaml` stay marked `# unverified` until this is done (ticket 14).
