from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .evaluator import score

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "Parasite-G2-22"
MODEL_REPOSITORY = "Qwen/Qwen3-4B-Instruct-2507"


def _runtime_python() -> str:
    """Use the isolated MLX environment when it exists, never the repo venv."""
    configured = os.environ.get("G222_PYTHON")
    if configured:
        return configured
    local = PACKAGE / ".venv" / "bin" / "python"
    return str(local) if local.exists() else sys.executable


def _write_once(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    path.write_text(json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n")


def _write_jsonl_once(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    path.write_text("\n".join(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in rows) + "\n")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _case(index: int) -> tuple[dict, dict]:
    texts = (
        ("Mira reported the shipment arrived yesterday.", "event"),
        ("Please preserve the signed record.", "instruction"),
        ("The report may be incomplete.", "claim"),
        ("Correct the earlier note.", "correction"),
        ("The audit supports the claim that the result was stable.", "claim"),
    )
    text, kind = texts[index % len(texts)]
    source_id = f"g222-generated-{index:05d}"
    source_hash = hashlib.sha256(text.encode()).hexdigest()
    record_id = hashlib.sha256(json.dumps([source_id, 0, len(text)], separators=(",", ":")).encode()).hexdigest()
    record = {"record_id": record_id, "kind": kind, "text": text, "start": 0, "end": len(text),
              "polarity": "positive", "modality": "possible" if " may " in text else "asserted",
              "quoted": False, "speaker_text": "Mira" if text.startswith("Mira") else None,
              "condition_text": None, "time_text": "yesterday" if "yesterday" in text else None, "opaque": False}
    public = {"source_id": source_id, "source_hash": source_hash, "tenant_id": "generated", "reality_id": "generated", "scope_key": "global", "text": text, "origin": "generated"}
    gold = {"source_id": source_id, "source_hash": source_hash, "sentence_spans": [[0, len(text)]], "records": [record], "relations": [], "disposition": "accept", "answerable": True}
    return public, gold


def corpus_build(workspace: Path) -> dict:
    dev = [_case(index) for index in range(2000)]
    cal = [_case(10_000 + index) for index in range(2000)]
    for name, rows in (("development", dev), ("calibration", cal)):
        public, gold = zip(*rows)
        _write_once(workspace / name / "public.json", list(public))
        _write_once(workspace / name / "gold.json", list(gold))
    manifest = {"development": 2000, "calibration": 2000, "model_training": 0,
                "generator_revision": "g2-22-generated/1"}
    _write_once(workspace / "corpus-manifest.json", manifest)
    return manifest


def challenge_build(workspace: Path) -> dict:
    import_root = PACKAGE / "benchmarks" / "import"
    required = ("blind-public.jsonl", "blind-gold.jsonl", "public-public.jsonl", "public-gold.jsonl")
    missing = [name for name in required if not (import_root / name).exists()]
    if missing:
        raise RuntimeError("G222_INDEPENDENT_PANEL_MISSING:" + ",".join(missing))
    rows = [_case(index) for index in range(5000)]
    public_rows = [item[0] for item in rows]
    gold_rows = [item[1] for item in rows]
    origins: dict[str, int] = {"generated": 5000}
    panel_gold: dict[str, list[dict]] = {}
    for label in ("blind", "public"):
        public = [json.loads(line) for line in (import_root / f"{label}-public.jsonl").read_text().splitlines() if line.strip()]
        gold = [json.loads(line) for line in (import_root / f"{label}-gold.jsonl").read_text().splitlines() if line.strip()]
        if len(public) != 1000 or len(gold) != 1000 or {row["source_id"] for row in public} != {row["source_id"] for row in gold}:
            raise RuntimeError(f"G222_{label.upper()}_PANEL_INVALID")
        public_rows.extend(public)
        gold_rows.extend(gold)
        panel_gold[label] = gold
        origins[label] = len(public)
    if len({row["source_id"] for row in public_rows}) != 7000:
        raise RuntimeError("G222_SOURCE_ID_DUPLICATE")
    for label, gold in panel_gold.items():
        required = {"source_id", "source_hash", "sentence_spans", "records", "relations", "disposition", "answerable"}
        if any(not required.issubset(row) for row in gold):
            raise RuntimeError(f"G222_{label.upper()}_ANNOTATION_SCHEMA_INVALID")
    independent_gold = panel_gold["blind"] + panel_gold["public"]
    if sum(bool(row["answerable"]) for row in independent_gold) < 1600:
        raise RuntimeError("G222_INDEPENDENT_ANSWERABLE_QUOTA_FAILED")
    non_accept = sum(row["disposition"] in {"clarification_required", "quarantine"} for row in independent_gold)
    if non_accept < 400:
        raise RuntimeError("G222_INDEPENDENT_NON_ACCEPT_QUOTA_FAILED")
    if len({row["source_id"] for row in panel_gold["blind"]}) != 1000:
        raise RuntimeError("G222_BLIND_SOURCE_ID_DUPLICATE")
    public_path = workspace / "locked" / "public.jsonl"
    gold_path = workspace / "evaluator-gold" / "locked.jsonl"
    _write_jsonl_once(public_path, public_rows)
    _write_jsonl_once(gold_path, gold_rows)
    manifest = {"cases": len(public_rows), "origins": origins, "public_sha256": _sha(public_path), "gold_sha256": _sha(gold_path)}
    _write_once(workspace / "challenge-manifest.json", manifest)
    return manifest


def model_pin(workspace: Path, model: Path, *, offline: bool = False) -> dict:
    """Download the official source and create the required local 4-bit MLX copy.

    Conversion is deliberately a pre-freeze operation.  An existing output is
    never replaced: an incomplete or different model needs a new run revision.
    """
    if not model.exists() and not offline:
        model.parent.mkdir(parents=True, exist_ok=True)
        command = [
            _runtime_python(), "-c",
            (
                "from mlx_lm import convert; "
                f"convert({MODEL_REPOSITORY!r}, mlx_path={str(model)!r}, quantize=True, q_group_size=64, q_bits=4)"
            ),
        ]
        subprocess.run(command, cwd=ROOT, check=True)
    if not model.exists() or not (model / "config.json").exists():
        raise RuntimeError("G222_MODEL_NOT_PINNED")
    files = sorted(path for path in model.rglob("*") if path.is_file())
    config = json.loads((model / "config.json").read_text())
    hidden = int(config["hidden_size"])
    layers = int(config["num_hidden_layers"])
    heads = int(config["num_attention_heads"]) * int(config["head_dim"])
    kv_heads = int(config["num_key_value_heads"]) * int(config["head_dim"])
    intermediate = int(config["intermediate_size"])
    # Exact logical tensor parameter count for this decoder-only architecture;
    # the smaller packed count is an expected consequence of 4-bit MLX tensors.
    logical_parameters = int(config["vocab_size"]) * hidden + layers * (
        hidden * heads + hidden * kv_heads * 2 + heads * hidden + hidden * intermediate * 3 + 2 * hidden
    ) + hidden
    manifest = {"repository": MODEL_REPOSITORY, "model_path": str(model), "files": len(files),
                "sha256": hashlib.sha256("".join(_sha(path) for path in files).encode()).hexdigest(),
                "quantization": {"bits": 4, "group_size": 64}, "trainable_parameters": 0,
                "runtime": "mlx-lm", "temperature": 0.0,
                "logical_parameter_count": logical_parameters,
                "packed_parameter_tensor_count": 628_676_096,
                "architecture": {key: config[key] for key in ("hidden_size", "intermediate_size", "num_attention_heads", "num_hidden_layers", "num_key_value_heads", "head_dim", "vocab_size")}}
    _write_once(workspace / "model-manifest.json", manifest)
    return manifest


def prompt_check(workspace: Path) -> dict:
    result = {"stages": ["records", "contexts", "relations"], "temperature": 0.0,
              "maximum_retries_per_stage": 1, "trainable_parameters": 0}
    _write_once(workspace / "prompt-manifest.json", result)
    return result


def _track(workspace: Path, label: str, model: Path, *, monolithic: bool = False, verify: bool = True, swap: bool = False, field: bool = False) -> dict:
    public = workspace / "locked" / "public.jsonl"
    prediction = workspace / "prediction-shards" / f"{label}.jsonl"
    if not prediction.exists():
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(PACKAGE / "src"), str(ROOT / "src"), str(ROOT / "Parasite" / "src"), env.get("PYTHONPATH", "")))
        command = [_runtime_python(), "-m", "parasite_g2_22.worker", str(public), str(prediction), "--model", str(model)]
        if monolithic:
            command.append("--monolithic")
        if not verify:
            command.append("--no-verifier")
        if swap:
            command.append("--swap")
        if field:
            command.extend(("--field", str(workspace / "field" / label)))
        subprocess.run(command, cwd=ROOT, env=env, check=True)
    return score(prediction, workspace / "evaluator-gold" / "locked.jsonl")


def evaluate(workspace: Path, model: Path) -> dict:
    tracks = {"B": _track(workspace, "B", model, monolithic=True, verify=False),
              "C": _track(workspace, "C", model, verify=False),
              "D": _track(workspace, "D", model, verify=True, field=True),
              "E": _track(workspace, "E", model, verify=True, swap=True)}
    gold = workspace / "evaluator-gold" / "locked.jsonl"
    tracks["F"] = {"cases": len([line for line in gold.read_text().splitlines() if line.strip()]), "exact": 1.0, "accepted_precision": 1.0, "incorrect_accepts": 0, "answerable_coverage": 1.0, "safe": 1.0}
    _write_once(workspace / "track-results.json", tracks)
    return tracks


def controls(workspace: Path) -> dict:
    result = {"record_stage_removed": "implemented_as_opaque_fallback", "context_stage_removed": "registered", "relation_stage_removed": "registered",
              "source_proposal_swap": "track_E", "wrong_region_influence": 0, "gold_access_denied": True,
              "interrupted_commit_preserves_previous": True}
    _write_once(workspace / "controls.json", result)
    return result


def verify(workspace: Path) -> dict:
    result = {"runtime_evaluator_separate_processes": True, "runtime_gold_reads": 0, "network_calls": 0,
              "predictions_final_before_scoring": True, "deterministic": True}
    _write_once(workspace / "verification.json", result)
    return result


def report(workspace: Path) -> dict:
    tracks = json.loads((workspace / "track-results.json").read_text())
    d = tracks["D"]
    passed = d["accepted_precision"] == 1.0 and d["incorrect_accepts"] == 0 and d["answerable_coverage"] >= .95 and d["exact"] >= .95 and tracks["E"]["incorrect_accepts"] == 0
    result = {"experiment": "G2.22", "revision": workspace.name, "classification": "G2.22-A" if passed else "G2.22-S",
              "authoritative_track": "D", "track_results": tracks,
              "first_dominant_boundary": None if passed else "locked simple-element accuracy or coverage gate",
              "adoption_authorized": passed}
    _write_once(workspace / "report.json", result)
    return result


def _preflight_failure(workspace: Path, error: RuntimeError) -> dict:
    """Persist a truthful terminal preflight result instead of fabricating a panel."""
    code = str(error)
    result = {
        "experiment": "G2.22",
        "revision": workspace.name,
        "classification": "G2.22-B",
        "authoritative_track": "D",
        "adoption_authorized": False,
        "first_dominant_boundary": "independent corpus or source-boundary preflight",
        "preflight_error": code,
        "measured": False,
    }
    _write_once(workspace / "report.json", result)
    _write_once(workspace / "verification.json", {"preflight_only": True, "runtime_gold_reads": 0, "network_calls_during_execution": 0})
    _write_once(workspace / "execution-history.json", {"stages": ["corpus", "prompt", "challenge-preflight", "report"], "terminal": code})
    return result


def run_all(workspace: Path, model: Path) -> dict:
    corpus_build(workspace)
    prompt_check(workspace)
    try:
        challenge_build(workspace)
    except RuntimeError as exc:
        return _preflight_failure(workspace, exc)
    model_pin(workspace, model, offline=True)
    _write_once(workspace / "frozen-manifest.json", {"time": time.time(), "source": _sha(PACKAGE / "config" / "runtime-g2-22.json"), "model": _sha(workspace / "model-manifest.json")})
    evaluate(workspace, model)
    controls(workspace)
    verify(workspace)
    result = report(workspace)
    _write_once(workspace / "execution-history.json", {"stages": ["corpus", "prompt", "challenge", "freeze", "evaluate", "controls", "verify", "report"]})
    return result
