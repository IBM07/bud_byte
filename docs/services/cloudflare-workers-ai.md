# Cloudflare Workers AI (last-resort fallback)

**Status: waiting for owner** (task U5 in [../status/blocked-on-user.md](../status/blocked-on-user.md)).

Last step in the chains. Endpoint: `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1` (OpenAI-compatible, Bearer token).

## Sign up (free, no card)
1. Create a free account at dash.cloudflare.com (email verification). Skip adding a domain and any paid plan.
2. Copy your **Account ID** (dashboard sidebar or the Workers & Pages overview).
3. My Profile, API Tokens, Create Token, use the "Workers AI" template (read/run permission only). Copy the token once.
4. Put them in `.env` as `BUDBYTE_CLOUDFLARE_ACCOUNT_ID` and `BUDBYTE_CLOUDFLARE_API_TOKEN`.
5. **Flag:** Workers AI's free allowance is daily "neurons"; going over may need the paid plan. The free plan should not ask for a card, but this is not confirmed. Stop if asked.

## Free limits
A daily free allowance measured in neurons, reset daily. **Exact number not confirmed here; check the Workers AI pricing page.** The step errors when exhausted and the gateway moves on.

## Privacy
Cloudflare states it does not train on customer prompts for Workers AI (check their current terms before relying on it).

## How Claude verifies
Read-only `GET https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/models/search` (or `.../ai/v1/models`) with the token (HTTP 200). Token never printed.
