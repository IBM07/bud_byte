Status: done
Type: feature
Acceptance: migration 0002 applies on a fresh Postgres (integration test); repo tests incl. IdentityConflict and race-safe get_or_create; a metadata test proves every per-user table has user_id ON DELETE CASCADE

# Data model + user-scoped repository
Implement the "Data model" section of ../spec.md:
- ORM models in `models.py`
- the hand-written migration `migrations/versions/0002_users_auth_llm.py` (upgrade + downgrade)
- `repo.py` functions exactly as listed in the spec
- `deps.py` `get_db` dependency (503 when there is no database)

Files: `models.py`, `repo.py`, `deps.py`, `migrations/versions/0002_*.py`, `db.py` (add `session_factory`), `tests/test_models.py`, `tests/test_repo.py`, `tests/test_integration.py` (append).

Column types are Postgres-specific, so don't test against SQLite.
- Repo logic tests are integration tests: they run against real Postgres in CI and skip locally when BUDBYTE_TEST_DATABASE_URL is unset.
- The metadata/cascade test is a pure unit test.
