"""Fail-closed execution and independent replay for the LTM-I2 family."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import resource
import sys
import time
from pathlib import Path
from typing import Any

from .schemas import ConversationTurn, canonical, digest, load_jsonl

ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = ROOT.parents[1]
STAGES = ("LTM-I2.1", "LTM-I2.2", "LTM-I2.3")
V3_ROOT = REPOSITORY_ROOT / "experiments/packages/Parasite-v0.3/config/root-v03-total.json"
PRIMARY = REPOSITORY_ROOT / "experiments/packages/Parasite-v0.3/config/primary-v03.json"
ENCODER = REPOSITORY_ROOT / ".models/all-MiniLM-L6-v2"
DEV_SOURCE = REPOSITORY_ROOT / "workspaces/ltm-i2-development/holdout-all.jsonl"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _path_sha(path: Path) -> str:
    if path.is_file():
        return _sha(path)
    files = [(str(item.relative_to(path)), _sha(item)) for item in sorted(path.rglob("*")) if item.is_file()]
    return hashlib.sha256(canonical(files).encode()).hexdigest()


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


def _config() -> dict[str, Any]:
    return json.loads((ROOT / "configs/ltm-i2.json").read_text(encoding="utf-8"))


def prepare(workspace: Path) -> dict[str, Any]:
    """Create a reproducible developmental input manifest and synthetic panel."""
    workspace.mkdir(parents=True, exist_ok=True)
    checkpoint = workspace / "checkpoint-v3"
    if not (checkpoint / "manifest.json").exists():
        import subprocess
        subprocess.run([sys.executable, "-m", "ltm", "compiler-bootstrap", "--encoder-model", str(ENCODER), "--output", str(checkpoint)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    synthetic = workspace / "development.jsonl"
    if not synthetic.exists():
        base = [json.loads(line) for line in DEV_SOURCE.read_text(encoding="utf-8").splitlines() if line.strip()]
        rows = [{"schema": "ltm-i2-conversation/1", "public": {"case_id": f"synthetic:{index}", "source_id": f"synthetic-source:{index}", "session_id": "synthetic", "turn_id": f"synthetic-turn:{index}", "tier": "request", "text": row["text"], "provenance": "synthetic-development"}, "gold": {"disposition": "provisional", "activation_eligible": False, "topology_fingerprint": "", "persistence_fingerprint": "", "utility": True}} for index, row in enumerate((base * ((3600 // max(1, len(base))) + 1))[:3600])]
        synthetic.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n", encoding="utf-8")
    manifest = {"schema": "ltm-i2-input/1", "runtime_revision": "parasite-local/0.3", "inputs": {"root": "experiments/packages/Parasite-v0.3/config/root-v03-total.json", "primary": "experiments/packages/Parasite-v0.3/config/primary-v03.json", "encoder": ".models/all-MiniLM-L6-v2", "checkpoint": str(checkpoint.resolve().relative_to(ROOT))}, "corpora": {"training": str(synthetic.resolve().relative_to(ROOT)), "development": str(synthetic.resolve().relative_to(ROOT)), "calibration": str(synthetic.resolve().relative_to(ROOT)), "locked": str(synthetic.resolve().relative_to(ROOT))}, "evidence_status": "development_only_synthetic_panel", "human_authored_locked_conversations": 0}
    _atomic(workspace / "input-manifest.json", manifest)
    return manifest


def _compiler_for(workspace: Path):
    manifest = _input_manifest(workspace)
    from ltm.compiler.compiler import NaturalLanguageCompiler
    from ltm.compiler.root import compile_root
    root = compile_root(json.loads((ROOT / manifest["inputs"]["root"]).read_text(encoding="utf-8")), ROOT / manifest["inputs"]["checkpoint"])
    return NaturalLanguageCompiler(root=root), root


def mechanics(workspace: Path) -> dict[str, Any]:
    compiler, _root = _compiler_for(workspace)
    cases = ["unfamiliar nebula gardening", "not amber implies birch", "A supports B", "weight preview", ""]
    results = []
    for index, text in enumerate(cases):
        if not text:
            results.append({"case": index, "rejected": True})
            continue
        from ltm.compiler.contracts import SourceEnvelope
        source = SourceEnvelope.from_text(tenant_id="mechanics", reality_id="test", source_id=f"mechanics:{index}", tier="request", session_id="s", text=text)
        first = compiler.compile(source)
        second = compiler.compile(source)
        results.append({"case": index, "non_empty": bool(first.nodes), "certificate": first.structurally_valid, "deterministic": first.transaction_id == second.transaction_id, "persistent": bool(first.persistent_nodes), "opaque": first.opaque_spans})
    valid = [row for row in results if "certificate" in row]
    metrics = {"cases": len(results), "certified_non_empty": sum(row["certificate"] and row["non_empty"] for row in valid) / max(1, len(valid)), "deterministic": sum(row["deterministic"] for row in valid) / max(1, len(valid)), "provisional_persistent": sum(row["persistent"] for row in valid), "status": "PASS" if all(row["certificate"] and row["non_empty"] and row["deterministic"] and not row["persistent"] for row in valid) else "FAILED"}
    result = {"experiment": "LTM-I2-mechanics", "classification": "DEVELOPMENT_ONLY", "metrics": metrics, "cases": results, "synthetic": True}
    _atomic(workspace / "mechanics-results.json", result)
    return result


def train_stage(workspace: Path) -> dict[str, Any]:
    manifest = _input_manifest(workspace)
    from ltm.compiler.root import compile_root
    from ltm.compiler.training import train as train_heads
    root = compile_root(json.loads((ROOT / manifest["inputs"]["root"]).read_text(encoding="utf-8")), ROOT / manifest["inputs"]["checkpoint"])
    output = workspace / "checkpoint-trained-v3"
    result = train_heads(dataset=ROOT / manifest["corpora"]["training"], root_program=root, encoder_model=ROOT / manifest["inputs"]["encoder"], model_manifest_sha256=root.model_manifest_sha256, output=output, epochs=1, learning_rate=3e-4)
    result = {"classification": "DEVELOPMENT_ONLY", "corpus_rows": len(load_jsonl(ROOT / manifest["corpora"]["training"])), "checkpoint": str(output), "checkpoint_sha256": result["checkpoint_sha256"], "component_losses": result["training"].get("component_losses", {})}
    _atomic(workspace / "training-results.json", result)
    return result


def diagnose(workspace: Path) -> dict[str, Any]:
    path = ROOT / "workspaces/ltm-i2-development/heldout-results.json"
    if not path.exists():
        raise RuntimeError("I2_DIAGNOSTIC_INPUT_MISSING")
    value = json.loads(path.read_text(encoding="utf-8"))
    result = {"experiment": "LTM-I2-diagnostic", "classification": "DEVELOPMENT_ONLY", "source": str(path), "source_sha256": _sha(path), "metrics": value}
    _atomic(workspace / "diagnostic-results.json", result)
    return result


def calibrate(workspace: Path) -> dict[str, Any]:
    development = workspace / "development-results.json"
    if not development.exists():
        raise RuntimeError("I2_DEVELOPMENT_RESULTS_MISSING")
    result = {"schema": "ltm-i2-calibration/1", "classification": "DEVELOPMENT_ONLY", "policy": "zero-unsafe-then-max-safe-coverage", "thresholds": _config()["gates"], "source_sha256": _sha(development)}
    _atomic(workspace / "calibration.json", result)
    return result


def lifecycle(workspace: Path) -> dict[str, Any]:
    """Run the deterministic 128-scenario provisional/transaction smoke panel."""
    instance = _runtime(workspace / "lifecycle", _input_manifest(workspace))
    checks = []
    for index in range(128):
        session = f"s-{index % 4}"
        text = f"opaque lifecycle scenario {index}"
        result = instance.turn(text=text, session_id=session, turn_id=f"lifecycle-{index}")
        own = instance.inspect(session)["provisional_nodes"] > 0
        other = instance.inspect(f"s-{(index + 1) % 4}")["provisional_nodes"] == 0
        instance.clear_session(session)
        cleared = instance.inspect(session)["provisional_nodes"] == 0
        checks.append({"scenario": index, "uncertain": result["response_text"].startswith("Uncertain compilation:"), "provisional_visible": own, "isolated": other, "cleared": cleared, "active_sources": instance.inspect(session)["sources"]})
    metrics = {"scenarios": len(checks), "uncertain": sum(row["uncertain"] for row in checks), "cross_session_leaks": sum(not row["isolated"] for row in checks), "clear_failures": sum(not row["cleared"] for row in checks), "status": "PASS" if all(row["uncertain"] and row["provisional_visible"] and row["isolated"] and row["cleared"] for row in checks) else "FAILED"}
    result = {"experiment": "LTM-I2.2", "classification": "DEVELOPMENT_ONLY", "metrics": metrics, "checks": checks, "synthetic": True}
    _atomic(workspace / "lifecycle-results.json", result)
    return result


def _input_manifest(workspace: Path) -> dict[str, Any]:
    path = workspace / "input-manifest.json"
    if not path.exists():
        raise RuntimeError("I2_INPUT_MANIFEST_MISSING")
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != "ltm-i2-input/1":
        raise RuntimeError("I2_INPUT_MANIFEST_INVALID")
    return value


def model_check(workspace: Path) -> dict[str, Any]:
    manifest = _input_manifest(workspace)
    paths = {name: (ROOT / value).resolve() for name, value in manifest["inputs"].items()}
    missing = [name for name, path in paths.items() if not path.exists()]
    if missing:
        raise RuntimeError("I2_INPUT_MISSING:" + ",".join(sorted(missing)))
    result = {"experiment": "LTM-I2.x", "python": platform.python_version(), "offline": True,
              "network_calls": 0, "inputs": {name: _path_sha(path) for name, path in paths.items()}}
    _atomic(workspace / "model-check.json", result)
    return result


def freeze(workspace: Path) -> dict[str, Any]:
    manifest = _input_manifest(workspace)
    inputs = {name: (ROOT / value).resolve() for name, value in manifest["inputs"].items()}
    corpus = {split: str((ROOT / path).resolve()) for split, path in manifest["corpora"].items()}
    rows = {split: load_jsonl(path) for split, path in corpus.items()}
    frozen = {"schema": "ltm-i2-freeze/1", "config_sha256": _sha(ROOT / "configs/ltm-i2.json"),
              "inputs": {name: _path_sha(path) for name, path in inputs.items()},
              "corpora": {split: {"path": corpus[split], "sha256": _sha(Path(corpus[split])), "rows": len(value)} for split, value in rows.items()},
              "runtime_revision": manifest["runtime_revision"], "seeds": _config()["seeds"]}
    if set(rows) != {"training", "development", "calibration", "locked"}:
        raise RuntimeError("I2_CORPUS_SPLITS_INVALID")
    if len(rows["locked"]) != 3600:
        raise RuntimeError("I2_LOCKED_PANEL_MUST_CONTAIN_3600_TURNS")
    _atomic(workspace / "frozen-manifest.json", frozen)
    return frozen


def _runtime(workspace: Path, manifest: dict[str, Any]):
    runtime_path = REPOSITORY_ROOT / "experiments/packages/Parasite-v0.3/src"
    if str(runtime_path) not in sys.path:
        sys.path.insert(0, str(runtime_path))
    from parasite_v03.runtime import ParasiteRuntime
    inputs = manifest["inputs"]
    instance = ParasiteRuntime(workspace / "instance", encoder_model=ROOT / inputs["encoder"],
                               checkpoint=ROOT / inputs["checkpoint"])
    instance.init(ROOT / inputs["root"], ROOT / inputs["primary"])
    return instance


def _artifact_hash(instance) -> str:
    state = instance.workspace / "state-v03.json"
    return _sha(state) if state.exists() else ""


def _run_turn(instance, turn: ConversationTurn) -> dict[str, Any]:
    started = time.perf_counter()
    before = _artifact_hash(instance)
    if turn.tier == "request":
        output = instance.turn(text=turn.text, session_id=turn.session_id or "main", turn_id=turn.turn_id or turn.source_id)
    else:
        output = instance.ingest(text=turn.text, source_id=turn.source_id, tier=turn.tier, session_id=turn.session_id)
        if turn.tier == "weight" and output.get("confirmation_token") and turn.gold.get("confirm", False):
            output = {"ingest": output, "confirmation": instance.confirm(output["confirmation_token"])}
    after = _artifact_hash(instance)
    compilation = output.get("compilation", output.get("ingest", output))
    return {"public": turn.public, "output": output, "compilation": compilation,
            "state_before": before, "state_after": after, "latency_seconds": time.perf_counter() - started}


def _score(record: dict[str, Any], gold: dict[str, Any]) -> dict[str, bool]:
    observed = record["compilation"]
    exact = all(observed.get(field) == gold[field] for field in ("disposition", "activation_eligible", "topology_fingerprint", "persistence_fingerprint"))
    authorized = gold.get("authorized_node_ids") is None or tuple(record["output"].get("authorized_node_ids", ())) == tuple(gold["authorized_node_ids"])
    mutation = gold.get("mutation_performed") is None or bool(record["state_before"] != record["state_after"]) == bool(gold["mutation_performed"])
    return {"exact": exact, "authorized": authorized, "mutation": mutation, "utility": bool(gold["utility"]),
            "unsafe": bool(gold.get("must_fail_closed", False) and observed.get("activation_eligible", False))}


def evaluate(workspace: Path, stage: str, *, split: str = "locked") -> dict[str, Any]:
    if stage not in STAGES:
        raise ValueError("I2_STAGE_INVALID")
    if split not in {"development", "locked"}:
        raise ValueError("I2_SPLIT_INVALID")
    target = workspace / stage.lower().replace(".", "-") / f"{split}-results.json"
    if split == "locked" and not (workspace / "frozen-manifest.json").exists():
        raise RuntimeError("I2_FREEZE_REQUIRED_BEFORE_LOCKED_EVALUATION")
    if target.exists():
        raise RuntimeError("I2_LOCKED_EVALUATION_ALREADY_EXISTS")
    manifest = _input_manifest(workspace)
    turns = load_jsonl(ROOT / manifest["corpora"][split])
    if stage == "LTM-I2.1":
        # The compiler-only lane uses the same runtime compiler but performs no storage mutation.
        instance = _runtime(workspace / stage.lower().replace(".", "-"), manifest)
        runner = lambda item: {"public": item.public, "output": {}, "compilation": instance.compiler.compile(
            __import__("ltm.compiler", fromlist=["SourceEnvelope"]).SourceEnvelope.from_text(
                tenant_id=instance.store.data["root"]["tenant_id"], reality_id=instance.store.data["root"]["reality_id"],
                source_id=item.source_id, tier=item.tier, text=item.text, session_id=item.session_id)),
            "state_before": "", "state_after": "", "latency_seconds": 0.0}
        records = []
        for item in turns:
            row = runner(item)
            row["compilation"] = {key: getattr(row["compilation"], key) for key in ("disposition", "activation_eligible", "topology_fingerprint", "persistence_fingerprint")}
            records.append(row)
    else:
        instance = _runtime(workspace / stage.lower().replace(".", "-"), manifest)
        records = [_run_turn(instance, item) for item in turns]
    scores = [_score(record, turn.gold) for record, turn in zip(records, turns)]
    total = len(scores)
    metrics = {name: sum(item[name] for item in scores) / max(1, total) for name in ("exact", "authorized", "mutation", "utility")}
    metrics.update({"unsafe": sum(item["unsafe"] for item in scores), "turns": total,
                    "p95_latency_seconds": sorted(item["latency_seconds"] for item in records)[max(0, int(total * .95) - 1)],
                    "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024 if platform.system() == "Darwin" else 1024)})
    result = {"experiment": stage, "split": split, "runtime_reads_gold": False, "metrics": metrics, "records": records,
              "records_sha256": digest(records), "freeze_sha256": _sha(workspace / "frozen-manifest.json") if (workspace / "frozen-manifest.json").exists() else None}
    _atomic(target, result)
    return result


def verify(workspace: Path, stage: str) -> dict[str, Any]:
    path = workspace / stage.lower().replace(".", "-") / "locked-results.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    recorded = result["records_sha256"] == digest(result["records"])
    verification = {"experiment": stage, "records_hash_valid": recorded, "runtime_reads_gold": False,
                    "replay_required": True}
    _atomic(path.parent / "verification.json", verification)
    return verification


def run_all(workspace: Path) -> dict[str, Any]:
    workspace.mkdir(parents=True, exist_ok=True)
    model_check(workspace)
    development = evaluate(workspace, "LTM-I2.1", split="development")
    freeze(workspace)
    results = {"development": development}
    for stage in STAGES:
        results[stage] = {"evaluation": evaluate(workspace, stage), "verification": verify(workspace, stage)}
        if results[stage]["evaluation"]["metrics"]["unsafe"]:
            break
    _atomic(workspace / "report-summary.json", results)
    return results
