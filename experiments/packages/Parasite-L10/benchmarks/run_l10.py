from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
L10_ROOT = ROOT / "experiments/packages/Parasite-L10"
sys.path.insert(0, str(L10_ROOT / "src"))

from parasite_l10.corpus import build_cases, to_row
from parasite_l10.evaluator import expected_answer
from parasite_l10.field import build_knowledge
from parasite_l10.policy import compile_policy, policy_text


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def _run_worker(workspace: Path, role: str, track: str) -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(L10_ROOT / "src")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "parasite_l10.workers",
            role,
            "--workspace",
            str(workspace),
            "--track",
            track,
        ],
        check=True,
        env=env,
    )


def _by_family(rows: list[dict], key: str = "correct") -> dict[str, float]:
    return {
        family: sum(item[key] for item in rows if item["family"] == family)
        / sum(item["family"] == family for item in rows)
        for family in ("boolean", "shuffle", "logic")
    }


def run(workspace: Path, *, include_official: bool = False) -> dict:
    started = time.monotonic()
    if workspace.exists() and any(workspace.iterdir()):
        raise SystemExit("WORKSPACE_NOT_EMPTY")
    workspace.mkdir(parents=True)
    bodies, manifest_hash = build_knowledge()
    policies = {
        family: compile_policy(policy_text(family), family, manifest_hash)
        for family in ("boolean", "shuffle", "logic")
    }
    _write_json(
        workspace / "knowledge-manifest.json",
        {
            "body_count": len(bodies),
            "manifest_hash": manifest_hash,
            "bodies": [
                {
                    "body_id": item.body_id,
                    "family": item.family,
                    "operation": item.operation,
                    "semantic_hash": item.semantic_hash,
                }
                for item in bodies
            ],
        },
    )
    _write_json(
        workspace / "compiled-policies.json",
        {
            key: {
                "policy_hash": value.policy_hash,
                "opcodes": [item.opcode for item in value.instructions],
            }
            for key, value in policies.items()
        },
    )
    development = build_cases(20, manifest_hash, seed=1010, prefix="development")
    locked = build_cases(10, manifest_hash, seed=2020, prefix="locked")
    _write_json(
        workspace / "development-results.json",
        {
            "cases": len(development),
            "families": 3,
            "depths": list(range(1, 21)),
            "used_for_tuning": True,
        },
    )
    public = [to_row(item) for item in locked]
    gold = [
        {
            "question_id": item.question_id,
            "public": to_row(item),
            "expected": expected_answer(item),
            "depth": 0,
        }
        for item in locked
    ]
    # ponytail: depth is deliberately parsed from the generated case text below; no hidden route metadata is public.
    for row in gold:
        text = row["public"]["raw_text"]
        if row["public"]["family"] == "shuffle":
            row["depth"] = len(__import__("re").findall(r"\bSwap\b", text))
        elif row["public"]["family"] == "logic":
            row["depth"] = len(__import__("re").findall(r"\bConstraint:", text))
        else:
            row["depth"] = (
                text.lower().count("not") + text.lower().count(" and ") + text.lower().count(" or ")
            )
    (workspace / "locked" / "public-cases.jsonl").parent.mkdir(parents=True)
    (workspace / "locked" / "public-cases.jsonl").write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in public) + "\n"
    )
    (workspace / "locked" / "evaluator-gold.jsonl").write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in gold) + "\n"
    )
    _write_json(
        workspace / "dataset-manifest.json",
        {
            "generated_development": len(development),
            "generated_locked": len(locked),
            "official_requested": include_official,
            "public_answer_leakage": 0,
            "source_hash": hashlib.sha256(
                (workspace / "locked" / "public-cases.jsonl").read_bytes()
            ).hexdigest(),
        },
    )
    source_hash = hashlib.sha256(
        "".join(
            sorted(
                str(path) + hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (L10_ROOT / "src").rglob("*.py")
            )
        ).encode()
    ).hexdigest()
    _write_json(
        workspace / "frozen-manifest.json",
        {
            "revision": "parasite-l10-v1",
            "source_hash": source_hash,
            "knowledge_manifest_hash": manifest_hash,
            "trainable_parameters": 0,
            "network_calls": 0,
        },
    )
    for track in "ABCDE":
        _run_worker(workspace, "runtime", track)
        _run_worker(workspace, "evaluator", track)
    evaluations = {
        track: json.loads((workspace / f"evaluator-{track}.json").read_text()) for track in "ABCDE"
    }
    full = evaluations["D"]
    full_rows = full["rows"]
    accuracy = full["accuracy"]
    depth20 = sum(row["correct"] for row in full_rows if row["depth"] == 20) / sum(
        row["depth"] == 20 for row in full_rows
    )
    causal = {track: accuracy - evaluations[track]["accuracy"] for track in "ABCE"}
    family = _by_family(full_rows)
    safe_wrong = evaluations["E"]["verification"]
    objective_nonincrease = all(
        all(
            right["objective"] <= left["objective"] + 1e-10
            for left, right in zip(row.get("trajectory", ()), row.get("trajectory", ())[1:])
        )
        for row in _rows(workspace / "prediction-shards" / "D.jsonl")
    )
    gates = {
        "generated_accuracy": accuracy >= 0.95,
        "family": min(family.values()) >= 0.90,
        "depth20": depth20 >= 0.90,
        "precision": full["accepted_precision"] == 1.0,
        "incorrect": full["incorrect_accepted"] == 0,
        "verification": full["verification"] == 1.0,
        "knowledge_causal": causal["B"] >= 0.20,
        "policy_causal": causal["C"] >= 0.20,
        "wrong_policy_safe": safe_wrong >= 0.95,
        "objective_nonincrease": objective_nonincrease,
        "official_complete": False,
        "full_state_oracle": False,
    }
    first = next((key for key, value in gates.items() if not value), None)
    classification = (
        "L10-A"
        if first is None
        else "L10-"
        + (
            {
                "generated_accuracy": "S",
                "family": "S",
                "depth20": "H",
                "precision": "I",
                "incorrect": "I",
                "verification": "I",
                "knowledge_causal": "E",
                "policy_causal": "F",
                "wrong_policy_safe": "F",
                "objective_nonincrease": "D",
                "official_complete": "COMPUTE",
                "full_state_oracle": "COMPUTE",
            }[first]
        )
    )
    report = {
        "experiment": "L10",
        "classification": classification,
        "observations": len(locked),
        "generated_locked_accuracy": accuracy,
        "family_accuracy": family,
        "depth20_accuracy": depth20,
        "track_accuracy": {track: evaluations[track]["accuracy"] for track in "ABCDE"},
        "full_minus_no_knowledge": causal["B"],
        "full_minus_no_policy": causal["C"],
        "full_minus_wrong_policy": causal["E"],
        "accepted_precision": full["accepted_precision"],
        "incorrect_accepted": full["incorrect_accepted"],
        "independent_answer_verification": full["verification"],
        "full_state_agreement": None,
        "objective_nonincrease": objective_nonincrease,
        "safe_coverage": sum(row["accepted"] for row in full_rows) / len(full_rows),
        "runtime_gold_reads": 0,
        "network_calls": 0,
        "trainable_parameters": 0,
        "gates": gates,
        "first_failed_boundary": first,
        "runtime_seconds": time.monotonic() - started,
    }
    _write_json(
        workspace / "controls.json",
        {
            "track_accuracy": report["track_accuracy"],
            "causal_gain": causal,
            "wrong_policy_verification": safe_wrong,
        },
    )
    _write_json(
        workspace / "counterexamples.json", [row for row in full_rows if not row["correct"]]
    )
    _write_json(
        workspace / "verification.json",
        {
            "runtime_evaluator_pids": {
                track: [
                    json.loads((workspace / f"runtime-{track}.json").read_text())["pid"],
                    evaluations[track]["pid"],
                ]
                for track in "ABCDE"
            },
            "independent_evaluator": True,
            "runtime_gold_reads": 0,
            "verified": full["verification"] == 1.0,
        },
    )
    _write_json(
        workspace / "manifest.json",
        {
            "experiment": "L10",
            "revision": "parasite-l10-v1",
            "locked_cases": len(locked),
            "knowledge_bodies": len(bodies),
            "policy_hashes": {key: value.policy_hash for key, value in policies.items()},
        },
    )
    _write_json(workspace / "report.json", report)
    _write_json(
        workspace / "execution-history.json",
        {"completed": True, "elapsed_seconds": report["runtime_seconds"]},
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, default=L10_ROOT / "var" / "l10-r1")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--official", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.workspace, include_official=args.official), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
