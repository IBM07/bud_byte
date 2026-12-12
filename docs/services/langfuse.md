# Langfuse (LLM traces)

**Status: waiting for owner** (task U1 in [../status/blocked-on-user.md](../status/blocked-on-user.md)). Optional: with no keys, tracing is simply off.

Shows each LLM call, which provider answered, latency and token counts. The gateway sends traces only when keys are set; prompt and response bodies are sent only then (spec D7) and never logged locally. Sentry (errors) is covered in [observability.md](observability.md).

## Sign up (free, no card)
1. Go to cloud.langfuse.com and sign up (Hobby plan, free). **If a step asks for a card, stop and tell Claude.**
2. Create an organization and a project named `budbyte`. Pick the region closest to Render (US).
3. Project settings, API Keys, create a key pair. Copy the public key (`pk-lf-...`) and secret key (`sk-lf-...`) once.
4. Put them in `.env` as `BUDBYTE_LANGFUSE_PUBLIC_KEY` and `BUDBYTE_LANGFUSE_SECRET_KEY`. `BUDBYTE_LANGFUSE_HOST` defaults to `https://cloud.langfuse.com`; use the US host if your project is in the US region.

## Free limits
The Hobby plan has a monthly event allowance and limited data retention. **Exact numbers not confirmed here; check langfuse.com/pricing.**

## Privacy
Traces hold prompts and replies, i.e. user messages, on a third-party service. Disclosed in `PRIVACY.md`. Use separate projects (or keys) for dev and prod.

## How Claude verifies
Read-only `GET {host}/api/public/projects` with basic auth (public key as user, secret as password) returns 200. Keys never printed.
