# Groq (main LLM and speech-to-text)

**Status: key in `.env` (`BUDBYTE_GROQ_API_KEY`), verified 2026-11-29** (models-list call returned HTTP 200; key not printed).

First provider in the route/extract and agent chains, and Whisper for voice notes (plan §5). Free tier, no card. Calls only ever go through `budbyte_api.llm.gateway` (ADR 0002, [0004](../adr/0004-thin-llm-gateway.md)). Endpoint: `https://api.groq.com/openai/v1` (Bearer).

## Models (verified 2026-11-29)
- Chat: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`. The Llama chat models are gone.
- Also listed: a prompt-guard model (`meta-llama/llama-prompt-guard-2-86m`) and Whisper speech-to-text models.
- Model ids live only in `llm/chains.yaml`; they churn.

## To record here when done
- Account email domain only (no secrets), plan (free), date the key was created.
- Rate limits seen on the free tier (they change; check the console).

## Rules
- The key lives in `.env` and the Render service environment (via `.env.prod`). Never in code, logs or docs.
- If it leaks: console.groq.com, API Keys, delete and recreate.
