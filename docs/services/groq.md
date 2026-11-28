# Groq (main LLM and speech-to-text)

**Status: key in `.env` (`BUDBYTE_GROQ_API_KEY`), verified 2026-11-29** (models-list call returned HTTP 200; key not printed).

First provider in the route/extract and agent chains, and Whisper for voice notes (plan §5). Free tier, no card. Calls only ever go through `budbyte_api.llm.gateway` (ADR 0002).

## To record here when done
- Account email domain only (no secrets), plan (free), date the key was created.
- Test result: a models-list call using the key, run without printing it.
- Rate limits seen on the free tier (they change; check the console).

## Rules
- The key lives in `.env` and the Render service environment (via `.env.prod`). Never in code, logs or docs.
- If it leaks: console.groq.com, API Keys, delete and recreate.
