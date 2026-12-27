Status: done (2026-12-27)
Type: feature
Blocked by: 01, 05
Acceptance: parse_commitment eval >= 0.9; gap 6

# T6 Direct requests (parse_commitment node)

Spec: [../spec.md](../spec.md), section T6 and the amendments.

## Comments
- 2026-12-27: the to-do parser runs on the existing extraction chain; there is no separate `commitment` model chain.
- One message can hold several to-dos. A message that also holds other facts (`has_other_facts`) still goes through memory extraction, for memories only.
- To-do actions are never stored in the graph checkpoint. History looks them up by `source_message_id`, so a chip or button always shows the to-do as it is now.
- Committed together with T7: both change the same files.
