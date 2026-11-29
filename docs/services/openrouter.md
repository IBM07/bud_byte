# OpenRouter (LLM fallback, free models only)

**Status: waiting for owner** (task U3 in [../status/blocked-on-user.md](../status/blocked-on-user.md)).

Late fallback across many models. We use **only models whose id ends in `:free`**. Endpoint: `https://openrouter.ai/api/v1` (OpenAI-compatible, Bearer key).

## Sign up (free, no card)
1. Go to openrouter.ai and sign in (Google or GitHub).
2. Open Keys, create a key, copy it once. **Do not add credits and do not add a card.**
3. Put it in `.env` as `BUDBYTE_OPENROUTER_API_KEY`.

## Free limits
`:free` models have low per-minute and per-day request caps, and the caps are reported to be much lower on accounts that never bought credits. **Exact numbers not confirmed here; check openrouter.ai/docs (limits).** Free model ids come and go, so the chain entries live only in `llm/chains.yaml`.

## Privacy
Free models are served by third parties and some log or train on prompts. Disclosed in `PRIVACY.md`.

## How Claude verifies
Read-only `GET https://openrouter.ai/api/v1/models` (lists models; filter to `:free`) and, with the key, `GET /key` or the models call returns 200. No chat call is needed. Key never printed.
