# Gemini (first LLM fallback)

**Status: key in `.env` (`BUDBYTE_GEMINI_API_KEY`), verified 2026-11-28** (models-list call returned HTTP 200; key not printed). The key uses Google's newer `AQ.` format; the gateway must send it as the `x-goog-api-key` header.

Fallback after Groq for route/extract, plus vision and audio fallback (plan §5). Get the key at aistudio.google.com using the **free tier**; do not attach billing.

## To record here when done
- Date created, plan (free), test result (models-list call, key not printed).
- Models we use (flash-lite for route/extract, flash for agent/vision).
