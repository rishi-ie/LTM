# LTM-I2.2 — Transactional Parasite Integration

LTM-I2.2 drives the frozen LTM-I2.1 compiler through Parasite v0.3's Root
compiler, validation certificate, Weight preview/confirmation, Secondary
persistence, request overlay, FieldIR projection, restart, replay and Root
recompilation boundaries.

The deterministic 128-case lifecycle/fault panel includes stale confirmation,
duplicate source and turn IDs, commit interruption, certificate/checkpoint/
Root/source/topology tampering, session isolation, assistant self-contamination,
restart, replay, failed Root-update rollback and repeated activation.

Every case preserves source, ledger, certificate, emitted topology, receipt,
response authorization, latency and state hashes. A pass requires exact valid
commit preservation, zero partial or uncertified mutation, zero session leakage
or assistant-evidence promotion, and exact restart/replay/rollback verification.
