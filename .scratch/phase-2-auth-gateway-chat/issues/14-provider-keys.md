Status: open
Type: chore
Acceptance: each optional provider key verified with a read-only models call; chains.yaml model ids verified (no `# unverified` left for providers that have keys); the Render env var list handed to the owner

# Optional providers (owner keys)
- The owner adds the Langfuse, Mistral, OpenRouter, NVIDIA NIM and Cloudflare keys.
- Verify each key, pick models, and update chains.yaml, daily_limits and the service docs.
