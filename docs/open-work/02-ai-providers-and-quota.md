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
- [x] A failed full recording left a half-empty file. `record` now writes a `.partial` file and swaps it in only when it is complete; otherwise the old file stays and the run ends with an error (2026-12-30, round 3).
- [x] Groq `gpt-oss-20b` answered 400 to 4 recap questions on 2026-12-28, 3 of them the same question. The backup model answered each time, about 1 s in all. **Cause found 2026-12-29:** the model thinks first and used up the 600-token answer limit, so nothing came back. Fix: step 4 of [the plan](../../.scratch/live-fixes-2/plan.md). The same may explain a 400 on `route` (7:19 pm that day, not tested). Live since PR #24. Logs checked 2026-12-30: no failed AI call since that deploy.
