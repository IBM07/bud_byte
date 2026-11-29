# Gemini (first LLM fallback)

**Status: key in `.env` (`BUDBYTE_GEMINI_API_KEY`), verified 2026-11-28** (models-list call returned HTTP 200; key not printed). The key uses Google's newer `AQ.` format.

Fallback after Groq for route/extract, plus vision and audio fallback (plan §5). Get the key at aistudio.google.com using the **free tier**; do not attach billing.

## How the gateway calls it (verified 2026-11-29)
- The OpenAI-compatible endpoint `https://generativelanguage.googleapis.com/v1beta/openai` needs **`Authorization: Bearer <key>`**. The `x-goog-api-key` header is for Google's native API only.
- `gemini-2.5-*` models are closed to new users. Use the aliases **`gemini-flash-latest`** (agent, vision, judge) and **`gemini-flash-lite-latest`** (route/extract).
- Replies can include `extra_content.google.thought_signature`; the gateway ignores it.

## Privacy
The free tier may train on prompts; disclosed in `PRIVACY.md`.

## To record here when done
- Date created, plan (free), test result (models-list call, key not printed).
