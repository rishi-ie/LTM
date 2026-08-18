# ODQ-1 — Optimization-Defined Dimensions Qualification

## Objective

Test whether optimization can compile controlled natural-language facts and rules into frozen
semantic coordinates whose runtime topology is recovered without a request-time relation model.
ODQ-1 isolates the semantic bridge that SBQ-1 failed; the already-qualified v19 BEA solver,
verifier, authorization, hashing, and replay evidence is inherited rather than reimplemented.

The substantive claim is bounded to a controlled grammar containing positive and negative facts,
conjunction, universally quantified one-step rules, two-hop forward chaining, distractors, and
unknown answers. It is not a claim about unrestricted English or unseen predicates.

## Tech Stack and Commands

Python 3.11, NumPy, and the already-installed CPU PyTorch runtime. No new dependency or network
access is permitted.

```bash
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
.venv/bin/python -m pytest experiments/packages/Parasite-SVF-BEA-0.1/tests/test_odq.py -q

PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
.venv/bin/python -m parasite_svf odq-qualify \
  --artifact-dir experiments/packages/Parasite-SVF-BEA-0.1/var/odq-1-r1
```

## Project Structure

- `src/parasite_svf/odq.py`: data generation, optimization, frozen compiler, runtime, verifier,
  and one-shot qualification.
- `tests/test_odq.py`: minimal compiler, topology, determinism, and corruption checks.
- `var/odq-1-r1/`: immutable first-run artifacts.
- `experiments/reports/prototype/odq-1/`: permanent specification and result report.

## Runtime Contract and Code Style

Optimization learns a token-to-coordinate compiler. A compiled sentence is typed as facts or a
rule with antecedent and consequent atoms. Runtime relation laws are fixed and contain no learned
relation classifier:

```python
if object_atoms <= closure(subject_atoms, field_rules):
    relation = "entails"
elif object_atoms & negate(subject_atoms):
    relation = "contradicts"
else:
    relation = "unrelated"
```

Artifacts are frozen dataclasses, serialized canonically, and content-hashed. Names use existing
snake_case style. The implementation stays in one module unless a second module is necessary for
independent verification.

## Testing Strategy

Unit tests cover parsing, optimized-coordinate compilation, polarity, direction, forward chaining,
unknown behavior, deterministic replay, and weight-hash rejection. Qualification uses 3,200
training, 800 calibration, and 400 source-disjoint final cases balanced across the six registered
categories. Final tuples are disjoint from training/calibration. Causal controls cover reversal,
negation, premise removal, contradiction replacement, paraphrase, and order invariance.

## Boundaries

- Always: deterministic CPU execution, sealed hashes, exact tuple-disjointness, one untouched final
  run, independent coordinate reconstruction, zero network calls, and preservation of SBQ-1/v19.
- Ask first: new dependencies, edits to runtime v19, or broadening beyond the controlled grammar.
- Never: use SBQ-1's failed relation head, inspect final labels after freezing and then tune, claim
  unrestricted language understanding, or mutate persistent fields during runtime.

## Success Criteria

Every gate must equal `1.00`, and incorrect accepted answers must equal `0`:

- coordinate compiler calibration precision and coverage;
- coordinate reconstruction and frozen-weight verification;
- direction and polarity accuracy;
- direct, transitive, and unknown accuracy;
- causal-control agreement;
- deterministic order invariance and provider-free replay;
- zero runtime-v19 changes and zero network calls.

The single result is `ODQ-1-A — OPTIMIZATION-DEFINED DIMENSIONS PASS`, `ODQ-1-B — DIMENSIONAL
SEMANTICS FAILURE`, `ODQ-1-C — EXPERIMENT INTEGRITY FAILURE`, or `ODQ-1-D — EXECUTION INCOMPLETE`.

## Tasks

- [x] Implement deterministic datasets and tuple-disjointness checks.
- [x] Train and seal the semantic-coordinate compiler.
- [x] Implement fixed typed-coordinate runtime laws and independent reconstruction.
- [x] Add minimal tests and CLI.
- [x] Execute the untouched run and publish the permanent report and ledger entry.

## Open Questions

None inside the registered boundary. A later independently authored panel is required before using
ODQ-1 as evidence for language outside this controlled grammar.
