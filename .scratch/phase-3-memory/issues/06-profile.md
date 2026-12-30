Status: done (live 2026-12-16; checked against the code 2026-12-30)
Type: feature
Blocked by: 03
Acceptance: Tests in 4.11 pass; just check green

# 06 Profile service + profile.propose job

Spec: [../spec.md](../spec.md). Copied from the approved plan; the spec wins on conflict.

### 4.11 Profile: `memory/profile.py` + prompt `profile_propose.md`
```python
class ProfileService:
    async def get(self, user_id) -> ProfileView   # markdown, version, updated_at, proposal|None, revisions (last 10)
    async def save(self, user_id, markdown, expected_version) -> ProfileView   # raises VersionConflict
    async def propose(self, user_id) -> None      # job "profile.propose"
    async def apply(self, user_id, revision_id) -> ProfileView    # raises StaleProposal, NotFound
    async def dismiss(self, user_id, revision_id) -> None
```
- **`save`:** `UPDATE profiles SET markdown, version=version+1 WHERE user_id AND version=:expected` (upsert when no row and expected=0). Insert a revision `author=you, status=applied, before, after`. Markdown max 4000 chars.
- **`propose`:**
  - Inputs: the current markdown + up to 30 **trusted** active memories with `salience ≥ 0.6`, newest first.
  - LLM (task `extract`, lane INGEST, response `ProfileDraft{changed: bool, markdown: str ≤ 2000, reason: str ≤ 200}`).
  - If `changed` and the normalized markdown differs: mark the existing `proposed` revision `dismissed`, then insert a new `proposed` revision (`before` = current markdown, `after`, `reason`, author `budbyte`).
- **`apply`:** if `revision.before != current markdown` → `StaleProposal` (mark it dismissed). Else write the profile (version+1), revision → applied, `decided_at=now`.
- **Prompt `profile_propose.md`:**
  - Keep the user's own wording and structure.
  - Add or adjust only what the memories clearly support.
  - Sections: `## About`, `## People`, `## Preferences`, `## Routines`.
  - Under 2000 chars. Never include anything from untrusted sources (we don't pass them anyway).
  - `changed=false` if nothing new.
- **Tests:** a version conflict; apply when stale; only one proposal at a time; propose with no change creates nothing; the untrusted filter is in the query (an integration test inserts an untrusted high-salience memory and asserts it isn't sent to the scripted gateway).


## Comments
