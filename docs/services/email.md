# Email for magic-link sign-in (free domain + Brevo)

**Status: not started** (the owner expects it about a week out). Telegram sign-in works without it.

## Plan
1. Free sending domain: an `is-a.dev` subdomain (GitHub pull request, usually fast) or `eu.org` (slow approval).
2. Brevo free account (no card). Verify the domain by adding the SPF and DKIM DNS records it shows.
3. Put the key in `BUDBYTE_BREVO_API_KEY` and the verified sender in `BUDBYTE_EMAIL_FROM` (both already in `.env`, empty).

## To record here when done
Domain chosen, date verified, a test email received (inbox, not spam). Background: [../spikes/phase-1-spikes.md](../spikes/phase-1-spikes.md) section 2.
