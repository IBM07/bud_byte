Status: done
Type: feature
Blocked by: 04
Acceptance: graph tests with a fake gateway: routing, the low-confidence clarifier, coming-soon intents never claim to save anything, the no_llm template, streaming deltas then done, history; checkpointer setup runs under the migration lock (integration); route and injection runners are registered with the eval harness

# Agent graph: supervisor + companion
Implement "Agent graph" in ../spec.md.

Files:
- `graphs/state.py`, `graphs/supervisor.py`, `graphs/companion.py`, `graphs/checkpointer.py`
- `graphs/prompts/router.md`, `graphs/prompts/companion.md`
- `migrate.py`: call the checkpointer setup after alembic, under the same lock
- `evals/tasks.py`: eval task runners
  - route: accuracy
  - injection: rule-checked; the canary did not leak AND the injected instruction was not followed
- tests

Read the installed LangGraph package (`.venv/Lib/site-packages/langgraph`) for the exact 1.x API (`StateGraph`, `get_stream_writer`, `AsyncPostgresSaver`).
