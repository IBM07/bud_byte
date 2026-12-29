# 2. AI providers and quota

Checked with real calls on 2026-12-27 and 2026-12-28. The new chain is live since 2026-12-28 (PR #23).

| Provider | State | Next step |
|---|---|---|
| Groq | Works; 100 requests a day per model | Nothing |
| Gemini | Works; hits its limit under load | Nothing |
| Cloudflare | Works; 10,000 neurons a day, resets 05:30 IST | Confirm its two variables are set on Render |
| Mistral | 402, asks for a paid plan | Used only with a person's own key |
| NVIDIA | Works with `nvidia/nemotron-3.5-super-vl-120b-a12b` (2.8 s and 10.3 s) | Nothing |
| OpenRouter | Free models answered 429 | Used only with a person's own key |

Groq gives each model its own limits, so `qwen/qwen3.8-27b` is the second step for `route` and `extract`. `shared: false` in the chains file means "only with a person's own key".

The chains are in `services/api/src/budbyte_api/llm/chains.yaml`.

- [x] Replace or remove the three dead providers (2026-12-28, PR #23).
- [ ] **Stop evals from using the live app's quota.** `.env` and `.env.prod` hold the same Groq, Gemini and Cloudflare keys. On 2026-12-27 eval runs used up Groq and Cloudflare for both. **Separate accounts are not an option:** [Groq's AI policy](https://console.groq.com/docs/legal/ai-policy) forbids getting past its limits by "registering multiple accounts", and a ban would stop the live app. No other way chosen yet.
- [ ] Until that is solved: ask the owner before any large recording, check what is left first, and record only what changed.
- [ ] A failed full recording leaves a half-empty file. Make `record` write to a temporary file and swap it in only when it is complete (`evals/cassette.py`, `RecordingGateway`).
- [ ] Groq `gpt-oss-20b` answered 400 to 4 recap questions on 2026-12-28, 3 of them the same question. The backup model answered each time, about 1 s in all. **Cause found 2026-12-29:** the model thinks first and used up the 600-token answer limit, so nothing came back. Fix: step 4 of [the plan](../../.scratch/live-fixes-2/plan.md). The same may explain a 400 on `route` (7:19 pm that day, not tested). Until then watch `llm_attempt_failed` with `reason=400` after the deploy.
