# NVIDIA NIM (agent fallback)

**Status: waiting for owner** (task U4 in [../status/blocked-on-user.md](../status/blocked-on-user.md)).

Second step in the agent chain. Endpoint: `https://integrate.api.nvidia.com/v1` (OpenAI-compatible, Bearer key).

## Sign up (free, no card)
1. Go to build.nvidia.com and sign in with an NVIDIA developer account (free; email verification).
2. It may ask for a **phone number** to verify; that is not a card. **If anything asks for a card, stop and tell Claude** (not confirmed either way).
3. Open any model page, choose "Get API Key", generate a key (starts with `nvapi-`), copy it once.
4. Put it in `.env` as `BUDBYTE_NVIDIA_NIM_API_KEY`.

## Free limits
Hosted trial access with a request-per-minute cap and credits that may run out. **Exact numbers not confirmed here; check the build.nvidia.com account page.** If credits run out the step simply errors and the gateway moves on.

## Privacy
Trial endpoints are for evaluation; treat prompts as logged. Disclosed in `PRIVACY.md`.

## How Claude verifies
Read-only `GET https://integrate.api.nvidia.com/v1/models` with the key (HTTP 200). Key never printed.
