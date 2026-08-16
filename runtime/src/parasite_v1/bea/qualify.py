"""Frozen provider-free qualification panel for the v19 vertical slice."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from ..contracts import SourceEnvelope
from .runtime import BEARuntime


def _row(**value):
    return json.dumps(value, separators=(",", ":"))


def run() -> dict[str, object]:
    workspace = Path(tempfile.mkdtemp(prefix="parasite-bea-v19-"))
    root = Path(__file__).parents[3] / "config" / "root-v19.json"
    runtime = BEARuntime.open(workspace)
    runtime.init(root)
    atom_rows = [
        _row(
            type="atom",
            id="seed",
            predicate="state",
            arguments=["seed", "ready"],
            sort="Prop",
            text="The seed is ready.",
        ),
        _row(
            type="atom",
            id="result",
            predicate="state",
            arguments=["result", "complete"],
            sort="Prop",
            text="The result is complete.",
        ),
        _row(
            type="atom",
            id="claim",
            predicate="safety",
            arguments=["system", "safe"],
            sort="Prop",
            text="The system is safe.",
        ),
        _row(
            type="atom",
            id="blue",
            predicate="color",
            arguments=["object", "blue"],
            sort="Prop",
            text="The object is blue.",
        ),
        _row(
            type="atom",
            id="green",
            predicate="color",
            arguments=["object", "green"],
            sort="Prop",
            text="The object is green.",
        ),
        _row(
            type="factor",
            id="seed-fact",
            operator="asserts",
            inputs=[],
            outcome={"atom": "seed", "polarity": 1},
            confidence=1.0,
            weight=1.0,
        ),
        _row(
            type="factor",
            id="safe-pos",
            operator="asserts",
            inputs=[],
            outcome={"atom": "claim", "polarity": 1},
            confidence=1.0,
            weight=1.0,
        ),
        _row(
            type="factor",
            id="blue-fact",
            operator="asserts",
            inputs=[],
            outcome={"atom": "blue", "polarity": 1},
            confidence=1.0,
            weight=1.0,
        ),
        _row(
            type="factor",
            id="green-fact",
            operator="asserts",
            inputs=[],
            outcome={"atom": "green", "polarity": 1},
            confidence=1.0,
            weight=1.0,
        ),
    ]
    rule_rows = [
        _row(
            type="factor",
            id="seed-result",
            operator="all_implies",
            inputs=[{"atom": "seed", "polarity": 1}],
            outcome={"atom": "result", "polarity": 1},
            confidence=1.0,
            weight=1.0,
        ),
        _row(
            type="factor",
            id="safe-neg",
            operator="asserts",
            inputs=[],
            outcome={"atom": "claim", "polarity": -1},
            confidence=1.0,
            weight=1.0,
        ),
    ]
    for source_id, rows in (("facts", atom_rows), ("rules", rule_rows)):
        source = SourceEnvelope.from_text(
            tenant_id="local",
            reality_id="standard",
            source_id=source_id,
            tier="primary",
            text="\n".join(rows),
            media_type="application/x-parasite-field-ndjson",
            authority=1.0,
        )
        runtime.ingest(source, idempotency_key=f"qualification:{source_id}")
    generation = runtime.store.active_generation_sha256

    def ask(case_id, predicate, arguments):
        program = runtime.prepare_request(
            {
                "schema": "parasite-request/1",
                "target": {"predicate": predicate, "arguments": arguments, "sort": "Prop"},
                "clamps": [],
                "scope_id": "global",
                "valid_at": None,
                "policy": [],
                "maximum_sweeps": 256,
            },
            request_id=case_id,
            session_id="qualification",
        )
        return runtime.ask_program(program)

    cases = (
        ("composition", ask("composition", "state", ["result", "complete"]), "answer"),
        ("tension", ask("tension", "safety", ["system", "safe"]), "tension"),
        ("alternatives", ask("alternatives", "color", ["object", "?answer"]), "alternatives"),
        ("unknown", ask("unknown", "absent", ["value"]), "unknown"),
    )
    exact = tuple(answer.canonical.disposition == expected for _, answer, expected in cases)
    replay = tuple(
        runtime.replay(answer.canonical.authorization_sha256)["verified"] for _, answer, _ in cases
    )
    agreement = tuple(answer.certificate.verified for _, answer, _ in cases)
    no_increases = tuple(
        all(
            b.objective <= a.objective + 1e-10
            for a, b in zip(answer.certificate.trajectory, answer.certificate.trajectory[1:])
        )
        for _, answer, _ in cases
    )
    immutable = runtime.store.active_generation_sha256 == generation
    accepted = tuple(
        ok
        for ok, (_case_id, answer, _expected) in zip(exact, cases, strict=True)
        if answer.canonical.disposition in {"answer", "tension", "alternatives"}
    )
    passed = all((*exact, *replay, *agreement, *no_increases, immutable))
    return {
        "revision": "parasite-v19-bea-qualification/1",
        "status": "passed" if passed else "failed",
        "cases": len(cases),
        "exactness": sum(exact) / len(exact),
        "accepted_precision": sum(accepted) / len(accepted),
        "incorrect_accepted": sum(not item for item in accepted),
        "optimizer_verifier_agreement": sum(agreement) / len(agreement),
        "provider_free_replay_agreement": sum(replay) / len(replay),
        "accepted_objective_increases": sum(not item for item in no_increases),
        "generation_immutable": immutable,
        "trainable_reasoning_parameters": 0,
        "field_mode": "literal_full_field",
        "case_dispositions": {
            case_id: answer.canonical.disposition for case_id, answer, _ in cases
        },
    }


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
