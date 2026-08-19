# MOTH-GRQ-2

Successor qualification for the single mechanical failure in MOTH-GRQ-1.
It reuses the frozen GRQ-1 reasoning engine byte-for-byte and adds a fail-fast
blind-panel validator: every `forget` operation must reference an earlier,
active, compiled user turn.

Classifications:

- `MOTH-GRQ-2-A — CONVERSATIONAL OPTIMIZER REASONING PASS`
- `MOTH-GRQ-2-B — CONVERSATIONAL REASONING FAILURE`
- `MOTH-GRQ-2-C — EXPERIMENT INTEGRITY FAILURE`
- `MOTH-GRQ-2-D — EXECUTION INCOMPLETE`
