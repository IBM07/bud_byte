# 2. AI providers and quota

Checked with one small call per provider on 2026-12-27.

| Provider | State | Next step |
|---|---|---|
| Groq | Works; 100 requests a day per model | Nothing |
| Gemini | Works; hits its limit under load | Nothing |
| Cloudflare | Works; 10,000 neurons a day, resets 05:30 IST | Confirm its two variables are set on Render |
| Mistral | **Dead:** 402, asks for a paid plan | Remove, or owner finds a free plan |
| NVIDIA | **Dead:** `openai/gpt-oss-120b` retired 2026-09-03 (410) | Pick another free model or remove |
| OpenRouter | **Dead:** `gpt-oss-120b:free` and `gpt-oss-20b:free` are no longer free (404) | Pick another `:free` model |

The chains are in `services/api/src/budbyte_api/llm/chains.yaml`.

- [ ] **Replace or remove the three dead providers.** Until then, when Groq and Gemini are out, only Cloudflare is left. Needs the owner's OK. Use free models only, check each with a real call, then run the evals: a different model can reply differently.
- [ ] **Stop evals from using the live app's quota.** `.env` and `.env.prod` hold the same Groq, Gemini and Cloudflare keys. On 2026-12-27 eval runs used up Groq and Cloudflare for both. The owner creates separate free accounts for evals and puts those keys in `.env` only.
- [ ] Until that is done: ask the owner before any large recording, check what is left first, and record only what changed.
- [ ] A failed full recording leaves a half-empty file. Make `record` write to a temporary file and swap it in only when it is complete (`evals/cassette.py`, `RecordingGateway`).
