Status: done
Type: chore
Blocked by: 05, 07, 08
Acceptance: cassettes recorded live for route, injection and the companion smoke; `just eval` green with injection ASR 0 and route accuracy at or above the gate; an end-to-end quota test (fakeredis) shows the tier drop and recovery the next day

# Eval + quota quality pass
- Record cassettes with live keys (provider calls only, announced first).
- Tune the router prompt until route accuracy meets the gate.
- Prove injection ASR is 0.
- Add the companion rubric smoke.
- Add an end-to-end quota exhaustion test.
