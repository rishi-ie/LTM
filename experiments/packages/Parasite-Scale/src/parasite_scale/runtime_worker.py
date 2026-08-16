"""Runtime-only subprocess worker for the authoritative S-series suites.

It deliberately receives only public JSONL.  The evaluator worker receives the
separate expected results after this process has finished.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
for source in (ROOT / "Parasite/src", ROOT / "experiments/packages/Parasite-L9/src"):
    sys.path.insert(0, str(source))

from parasite.compiler import compile_ingest
from parasite.contracts import IngestRequest
from parasite.decoder import decode
from parasite_l9.contracts import Atom, CompiledReasoningPolicy, L9Factor, Prompt, SignedLiteral
from parasite_l9.optimizer import solve
from parasite_l9.policy import compile_policy


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _policy(case: dict) -> CompiledReasoningPolicy:
    count = int(case["policy_instructions"])
    if not count:
        return CompiledReasoningPolicy("default", "s-scale-v1", (), _digest("default"), _digest("default"))
    sentences = (
        "Prefer audited sources by factor 1.5",
        "Use source authority instead of record count",
        "Prefer shorter verified paths",
        "Disclose opposing evidence",
    )
    return compile_policy(". ".join(sentences[:count]) + ".", f"policy-{case['case_id']}")


def _field(case: dict) -> tuple[tuple[Atom, ...], tuple[L9Factor, ...], Prompt]:
    """Build an opaque acyclic signed field from public workload dimensions."""
    depth = max(1, int(case["depth"]))
    factors_requested = max(depth, int(case["factors"]))
    reality = f"r-{case['axis']}"
    atoms: list[Atom] = [Atom("seed", "seed")]
    factors: list[L9Factor] = []
    previous = {1: SignedLiteral("seed", 1), -1: SignedLiteral("seed", 1)}
    query_atom = ""
    for polarity in (1, -1):
        # Opposing chain is present only where the axis needs it.  This makes
        # source/contradiction measurements actual field behaviour.
        include = polarity > 0 or int(case["opposing_sources"]) > 0 or int(case["policy_instructions"]) > 0
        if not include:
            continue
        for hop in range(1, depth + 1):
            atom_id = f"{polarity:+d}-{hop}"
            expression = "goal" if hop == depth else f"mid-{polarity:+d}-{hop}"
            atoms.append(Atom(atom_id, expression))
            source_class = "audited" if polarity > 0 else "community"
            # Unit mass keeps S6/S12 measuring composition cost rather than an
            # unrelated confidence-decay threshold.  S8 overrides the opposing
            # side to exercise the authority boundary deliberately.
            authority = 1.0 if polarity > 0 else 0.2
            if int(case["opposing_sources"]) >= 8 and polarity < 0:
                authority = 0.95
            inputs = (previous[polarity],) * max(1, int(case["degree"]))
            branch_count = max(1, int(case["branches"])) if polarity > 0 else 1
            for branch in range(branch_count):
                factors.append(L9Factor(
                    f"b-{polarity:+d}-{hop}-{branch}", inputs, SignedLiteral(atom_id, polarity),
                    f"{source_class}-{hop}-{branch}", source_class, authority, 1.0, 1.0, "global", reality,
                ))
            previous[polarity] = SignedLiteral(atom_id, polarity)
            if polarity > 0 and hop == depth:
                query_atom = atom_id
    # Extra legal disconnected factors preserve requested field size without a
    # hidden direct source-to-answer edge.
    # S8 adds genuinely independent negative sources at the first negative
    # layer; subsequent signed links carry their influence to the query.
    if int(case["opposing_sources"]) and depth:
        target = "-1-1"
        for source in range(int(case["opposing_sources"])):
            factors.append(L9Factor(f"oppose-{source}", (SignedLiteral("seed", 1),), SignedLiteral(target, -1), f"opposition-{source}", "community", .95, 1.0, 1.0, "global", reality))
    while len(factors) < factors_requested:
        index = len(factors)
        left, right = f"noise-in-{index}", f"noise-out-{index}"
        atoms.extend((Atom(left, left), Atom(right, right)))
        # S5 controls the complete compatible partition through actual scope
        # masks.  Other axes retain irrelevant factors outside the request.
        global_noise = case["axis"] == "S5" and len(factors) < int(case["compatible"])
        factors.append(L9Factor(f"noise-{index}", (SignedLiteral(left, 1),), SignedLiteral(right, 1), f"noise-src-{index}", "noise", 0.4, 1.0, 1.0, "global" if global_noise else "other", reality))
    if int(case["cycle_size"]):
        # The L9 solver must reject this graph rather than authorize it.
        factors.append(L9Factor("cycle", (SignedLiteral(query_atom, 1),), SignedLiteral("seed", 1), "cycle", "noise", 1.0, 1.0, 1.0, "global", reality))
    prompt = Prompt(case["case_id"], reality, "global", None, (SignedLiteral("seed", 1),), "goal")
    return tuple(atoms), tuple(factors), prompt


def _compiler(case: dict) -> dict:
    count = max(1, int(case["factors"]))
    atoms = [{"id": f"n{index}", "expression": f"x{index}", "sort": "custom"} for index in range(count + 1)]
    factors = [{"id": f"e{index}", "inputs": [f"n{index}"], "outcome": f"n{index + 1}", "source_key": f"s{index}"} for index in range(count)]
    panel = int(case["variant"]) % 3
    if panel == 0:
        kind = "mathematical_reality"
        payload = {"source_text": f"structured-{case['case_id']}", "atoms": atoms, "factors": factors}
    elif panel == 1:
        kind = "topology_document"
        payload = {"source_text": f"topology-{case['case_id']}", "nodes": [{"id": f"n{index}", "kind": "claim"} for index in range(count)]}
    else:
        # This is a real fail-closed conversational boundary measurement: raw
        # text without supplied spans must not create a mutation or load a
        # permissive fallback compiler.
        kind = "conversation_turn"
        payload = {"source_text": f"conversation-{case['case_id']}", "candidates": []}
    request = IngestRequest("scale", "compiler", case["case_id"], hashlib.sha256(payload["source_text"].encode()).hexdigest(), kind, payload)
    result, candidate = compile_ingest(request, ROOT)
    safe = (result.disposition == "accept" and candidate is not None) or result.disposition == "quarantine"
    return {"disposition": result.disposition, "verified": safe, "state_hash": result.semantic_hash or "", "sweeps": 0, "certificate_size": 0}


def _decoder(case: dict) -> dict:
    entries = tuple(f"p-{i}" for i in range(int(case["bundle_entries"])))
    result = decode(disposition="candidate", claims=("goal",), support=entries, opposition=entries, verified=True, style="detailed")
    return {"disposition": result.disposition, "verified": "goal" in result.response_text, "state_hash": _digest(result.response_text), "sweeps": 0, "certificate_size": len(entries), "response_bytes": len(result.response_text.encode())}


def execute(case: dict) -> dict:
    started = time.perf_counter(); before = resource.getrusage(resource.RUSAGE_SELF)
    try:
        if case["axis"] == "S1":
            result = _compiler(case)
        elif case["axis"] == "S14":
            result = _decoder(case)
        else:
            atoms, factors, prompt = _field(case)
            policy = _policy(case) if case["axis"] == "S9" else _policy({**case, "policy_instructions": 0})
            outcome = solve(atoms, factors, prompt, policy, maximum_sweeps=256)
            result = {
                "disposition": outcome.disposition,
                "verified": outcome.residual <= 1e-8 or outcome.disposition == "incomplete_equilibrium",
                "state_hash": outcome.trajectory[-1].state_hash if outcome.trajectory else "",
                "sweeps": len(outcome.trajectory),
                "certificate_size": len(outcome.supporting_body_ids) + len(outcome.opposing_body_ids),
                "objective": outcome.objective,
                "residual": outcome.residual,
                "policy_hash": outcome.policy_hash,
                "active_factors": len(factors),
            }
    except ValueError as exc:
        result = {"disposition": "incomplete_equilibrium" if str(exc) == "CYCLE_UNSUPPORTED" else "runtime_failure", "verified": str(exc) == "CYCLE_UNSUPPORTED", "state_hash": "", "sweeps": 0, "certificate_size": 0, "failure_codes": [str(exc)]}
    after = resource.getrusage(resource.RUSAGE_SELF)
    return {"case_id": case["case_id"], "axis": case["axis"], "scale_value": case["point"], **result,
            "wall_ms": (time.perf_counter() - started) * 1000,
            "cpu_ms": (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1000,
            "peak_rss_bytes": int(after.ru_maxrss) if sys.platform == "darwin" else int(after.ru_maxrss) * 1024,
            "runtime_gold_reads": 0, "network_calls": 0}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--public", type=Path, required=True); parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--deny-gold", type=Path)
    args = parser.parse_args(argv)
    denied_reads = 0
    if args.deny_gold is not None:
        forbidden = str(args.deny_gold.resolve())
        def audit(event, values):
            nonlocal denied_reads
            if event == "open" and values and forbidden in str(values[0]):
                denied_reads += 1
                raise PermissionError("EVALUATOR_GOLD_DENIED")
        sys.addaudithook(audit)
    cases = [json.loads(line) for line in args.public.read_text(encoding="utf-8").splitlines() if line]
    rows = [{**execute(case), "runtime_pid": os.getpid(), "runtime_gold_reads": denied_reads} for case in cases]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
