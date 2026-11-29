Status: open
Type: feature
Acceptance: respx tests: fallback on 429 (sets cooldown), 5xx, timeout, bad JSON (retry once, then the next step); missing key skips the provider; BYOK step goes first; streaming falls back only before the first delta; AllProvidersFailed lists every attempt; a simulated full Groq outage falls back to Gemini; secrets never appear in logs

# LLM gateway core
Implement the "Gateway" and "chains.yaml shape" sections of ../spec.md:
- `llm/types.py` ALREADY EXISTS (orchestrator wrote it from the spec, incl. no-op defaults). Use it; extend only additively
- `llm/providers.py`: one OpenAI-compatible httpx adapter, with Cloudflare base_url templating
- `llm/chains.yaml` and its loader, with validation
- `llm/gateway.py`: the `Gateway` class implementing `LLMGateway`, including `validate_key`
- `llm/tracing.py`: Langfuse wrapper, a no-op without keys. Use the installed langfuse>=5 API; read its source in .venv.

Rules:
- Use the verified model ids from the spec. Mark any others `# unverified`.
- Cooldowns go through `RedisKeys.cooldown`.
- Inject an `httpx.AsyncClient` and a clock so tests are deterministic.
- Structured output: send `response_format={"type":"json_object"}` plus the JSON schema in the system message, then validate with pydantic.

Files: `llm/*`, `tests/test_llm_*.py`. Do NOT touch settings.py: the fields already exist.
