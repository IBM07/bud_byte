# Gemini (first LLM fallback)

**Status: key in `.env` (`BUDBYTE_GEMINI_API_KEY`), verified 2026-11-28** (models-list call returned HTTP 200; key not printed). The key uses Google's newer `AQ.` format.

Fallback after Groq for route/extract, plus audio fallback (plan §5); never for images (owner's rule 2026-12-31). Get the key at aistudio.google.com using the **free tier**; do not attach billing.

## How the gateway calls it (verified 2026-11-29)
- The OpenAI-compatible endpoint `https://generativelanguage.googleapis.com/v1beta/openai` needs **`Authorization: Bearer <key>`**. The `x-goog-api-key` header is for Google's native API only.
- `gemini-2.5-*` models are closed to new users. Use **`gemini-3.5-flash`** (agent, judge) and **`gemini-flash-lite-latest`** (route/extract). `gemini-flash-latest` timed out or returned 503 in live tests on 2026-11-29, so it is not in the chains.
- Replies can include `extra_content.google.thought_signature`; the gateway ignores it.

## Privacy
The free tier may train on prompts; disclosed in `PRIVACY.md`.

## To record here when done
- Date created, plan (free), test result (models-list call, key not printed).
