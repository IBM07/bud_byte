# 4. Thin in-house LLM gateway

Date: 2026-11-29 · Status: accepted (owner-approved; implemented in Phase 2). Replaces the "LiteLLM Router" part of [ADR 0002](0002-llm-gateway-and-providers.md); the rest of 0002 (chains, quota guard, ladder, BYOK) stands.

## Context
ADR 0002 planned to build the gateway on LiteLLM's Router. Since then:
- The backend runs on Render free (512 MB RAM), where every dependency counts.
- LiteLLM had a *reported* supply-chain compromise of its PyPI package in 2026. We could not fully confirm the details, but a gateway that sees every prompt and every provider key is the wrong place to take that risk.
- All six providers in the chain (Groq, Gemini, Mistral, OpenRouter, NVIDIA NIM, Cloudflare Workers AI) expose OpenAI-compatible chat endpoints (verified for Groq and Gemini on 2026-11-29; the rest are checked when the owner adds keys, ticket 14).
- Our needs are narrow: fallback, cooldown, quota, streaming, structured output.

## Options
| Option | For | Against |
|---|---|---|
| LiteLLM Router | Fallback and cooldown built in | Large dependency tree and RAM; reported 2026 supply-chain compromise; we still need our own quota guard |
| Provider SDKs | Official, typed | Six SDKs, six APIs, more RAM; each churns on its own |
| **Thin gateway: httpx over OpenAI-compatible HTTP** | One small dependency we already have; one code path; full control | We write and test fallback, cooldown and quota ourselves |

## Decision
Build `budbyte_api.llm.gateway` as a small in-house module that speaks the OpenAI-compatible chat API with httpx. No LiteLLM, no provider SDKs. Provider list, base URLs and model ids live in `llm/chains.yaml` (spec D1, D6). Everything else in ADR 0002 is unchanged.

## Consequences
- **We own the code and its tests:** fallback order, 429 cooldown, retry on invalid JSON, streaming, quota seams. These are covered by unit tests and replayed eval cassettes.
- **Small footprint:** httpx and pydantic only; fits Render free's 512 MB.
- **Smaller supply-chain surface** on the one module that handles prompts and keys.
- **Provider quirks are ours to handle** (e.g. Gemini needs `Authorization: Bearer` on its OpenAI-compatible endpoint; replies may carry extra fields we ignore).
- **A provider without an OpenAI-compatible endpoint** would need a small adapter. None of the current six does.
