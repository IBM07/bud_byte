Status: open
Type: feature
Blocked by: 06, 07, 08
Acceptance: SSE endpoint test (token events, then done; error events for busy, quota and providers_down); history; the Telegram worker path replies via the graph with the typing action and a 4096-char split; per-user lock; dev-poll refuses the prod prefix; `just gen` refreshes the api-client

# Chat API + Telegram replies + dev-poll
Implement "Chat API" in ../spec.md.

Files:
- `chat/service.py`: turn lock + `run_turn` orchestration, shared by web and Telegram
- `routes/chat.py`
- `worker.py`: replace the pong reply with the chat service; /ping stays via commands
- `routes/telegram.py`: extract `ingest_update` so it can be reused
- `cli.py` and a `budbyte-dev-poll` script entry in pyproject
- `redis_keys.py`: add `turn_lock`
- `main.py`: build the gateway and graph at startup and put them on app.state
- run `just gen`
- tests
