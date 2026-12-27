Status: done (2026-12-27)
Type: feature
Blocked by: 05
Acceptance: command tests

# T8 /todos, /nudges, /timezone, undo and time buttons

Spec: [../spec.md](../spec.md), section T8 and the amendments.

## Comments
- 2026-12-27: `/todos`, `/nudges` and `/timezone` built. The `todo:` buttons had already moved to T5.
- The settings route, the first time-zone save and the commands share `nudges/changes.py`, so all of them move the due index the same way.
- The owner still has to paste the new list into BotFather (`docs/services/telegram.md`).
