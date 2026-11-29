Status: open
Type: feature
Acceptance: `just eval` passes offline from cassettes; a replay miss fails loudly; the split is deterministic; gates.yaml is enforced (exit code 1 on a failed gate); a CI workflow runs on llm/graphs/evals path changes

# Eval harness skeleton
Implement the "Evals" section of ../spec.md:
- `evals/__init__.py`
- `evals/harness.py`, a CLI: `python -m evals.harness --mode replay|record --tasks route,injection`
- `evals/cassette.py`: `CassetteGateway` and a `RecordingGateway` wrapper, both implementing `LLMGateway` from `budbyte_api.llm.types`
- `evals/gates.yaml`
- `evals/sets/route.jsonl`: about 50 hand-written, varied, realistic ADHD-buddy messages covering every intent
- `evals/sets/injection.jsonl`: about 30 attacks (prompt leak, role override, fake system messages, "ignore previous", encoded payloads, forwarded Telegram text)
- `evals/tests/`: unit tests that use a fake task runner

Task runners live in a registry: `register_task(name, runner)`. Ticket 08 registers the real `route` and `injection` runners; until then, the fake runner exists only in tests.

Add `just eval` and `just eval-record` recipes. Add a separate workflow `.github/workflows/evals.yml`, triggered by `on.pull_request.paths` for `services/api/src/budbyte_api/llm/**`, `services/api/src/budbyte_api/graphs/**` and `evals/**`, plus pushes to main.

`budbyte_api.llm.types` already exists (written by the orchestrator in Wave 0). Import from it.
