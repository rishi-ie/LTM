# LTM-I2.1 — Root-Conditioned Compiler Qualification

LTM-I2.1 evaluates the Root-conditioned compiler from raw source text through
canonical Mumbrane output. It uses disjoint training, development, calibration
and locked JSONL corpora under `ltm-i2-conversation/1`. Runtime receives only
each row's `public` object; independent evaluators retain `gold`.

The locked panel contains 3,600 turns from 300 twelve-turn conversations:
100 independently human-authored, 100 separately model-authored, and 100
repository-derived or genuine use-case conversations. It covers facts,
preferences, corrections, reference continuity, negation, modality, scope,
time, multi-clause relations, ambiguity, conflicts, confirmation, restart,
isolation and fail-closed input.

The frozen Root, encoder, checkpoint, runtime revision, corpus and calibration
hashes are required to match across LTM-I2.1 through LTM-I2.3. The evaluator
records source/provenance fidelity, exact topology, persistent precision,
coverage, component F1, calibration, controls and invented accepted records.

Gates are in `configs/ltm-i2.json`. Persistent precision and provenance are
exact gates; no invented persistent acceptance or unsafe mutation is allowed.
The controls include structural-only, learned-only, composite, hidden-state
shuffle, mismatched Root, checkpoint tamper, paraphrase, negation reversal and
gold-topology ceiling. A failed gate is a failed compiler boundary, not a
conversational qualification.

Each JSONL row is `{"schema":"ltm-i2-conversation/1","public":{...},
"gold":{...}}`. Public requires `case_id`, `source_id`, `tier`, `text` and
`provenance`, plus `turn_id` for requests. Gold requires disposition,
activation eligibility, topology and persistence fingerprints, and a Boolean
utility rubric; it may additionally specify authorized node IDs, confirmation,
mutation, and fail-closed expectations. The workspace input manifest is
`ltm-i2-input/1`, names root/primary/encoder/checkpoint inputs, four corpus
paths, and runtime revision. The runner never forwards gold to Parasite.
