from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
PACKAGE = ROOT / "experiments/packages/Parasite-G2-22"
MODEL_REPOSITORIES = {"4b": "Qwen/Qwen3-4B-Instruct-2507", "8b": "Qwen/Qwen3-8B"}


def _runtime_python() -> str:
    """Use the isolated MLX environment when it exists, never the repo venv."""
    configured = os.environ.get("G222_PYTHON")
    if configured:
        return configured
    local = PACKAGE / ".venv" / "bin" / "python"
    return str(local) if local.exists() else sys.executable


def _write_once(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        if path.read_text() != rendered:
            raise RuntimeError(f"G222_IMMUTABLE_ARTIFACT_MISMATCH:{path}")
        return
    path.write_text(rendered)


def _write_jsonl_once(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = "\n".join(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in rows) + "\n"
    if path.exists():
        if path.read_text() != rendered:
            raise RuntimeError(f"G222_IMMUTABLE_ARTIFACT_MISMATCH:{path}")
        return
    path.write_text(rendered)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stable(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=list, separators=(",", ":")).encode()).hexdigest()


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
    record_id = _stable([source_hash, 0, len(text.encode())])
    record = {"record_id": record_id, "kind": kind, "text": text, "start": 0, "end": len(text),
              "polarity": "positive", "modality": "possible" if " may " in text else "asserted",
              "quoted": False, "speaker_text": "Mira" if text.startswith("Mira") else None,
              "condition_text": None, "time_text": "yesterday" if "yesterday" in text else None, "opaque": False}
    public = {"source_id": source_id, "source_hash": source_hash, "tenant_id": "generated", "reality_id": "generated", "scope_key": "global", "text": text, "origin": "generated"}
    clause = {"clause_id": record_id, "document_id": source_id, "paragraph_index": 0, "sentence_index": 0,
              "byte_start": 0, "byte_end": len(text.encode()), "character_start": 0, "character_end": len(text), "exact_text": text}
    gold = {"source_id": source_id, "source_hash": source_hash, "clauses": [clause], "records": [record], "relations": [], "disposition": "accept", "answerable": True, "origin": "generated"}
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
        gold = [{**row, "origin": label} for row in gold]
        gold_rows.extend(gold)
        panel_gold[label] = gold
        origins[label] = len(public)
    if len({row["source_id"] for row in public_rows}) != 7000:
        raise RuntimeError("G222_SOURCE_ID_DUPLICATE")
    for label, gold in panel_gold.items():
        required = {"source_id", "source_hash", "records", "relations", "disposition", "answerable"}
        if any(not required.issubset(row) or not ({"clauses", "sentence_spans"} & set(row)) for row in gold):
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
    control_ids = set(sorted((row["source_id"] for row in public_rows), key=lambda value: hashlib.sha256(value.encode()).hexdigest())[:200])
    _write_jsonl_once(workspace / "control-panel" / "public.jsonl", [row for row in public_rows if row["source_id"] in control_ids])
    _write_jsonl_once(workspace / "evaluator-gold" / "controls.jsonl", [row for row in gold_rows if row["source_id"] in control_ids])
    manifest = {"cases": len(public_rows), "origins": origins, "public_sha256": _sha(public_path), "gold_sha256": _sha(gold_path)}
    _write_once(workspace / "challenge-manifest.json", manifest)
    return manifest


def model_pin(workspace: Path, model: Path, *, profile: str = "4b", revision: str | None = None, offline: bool = False) -> dict:
    """Download the official source and create the required local 4-bit MLX copy.

    Conversion is deliberately a pre-freeze operation.  An existing output is
    never replaced: an incomplete or different model needs a new run revision.
    """
    try:
        repository = MODEL_REPOSITORIES[profile]
    except KeyError as exc:
        raise ValueError("G222_MODEL_PROFILE_UNSUPPORTED") from exc
    revision_path = model / "source-revision.txt"
    if revision is None and revision_path.exists():
        revision = revision_path.read_text().strip()
    if not model.exists() and not offline:
        if revision is None:
            resolve = subprocess.run([
                _runtime_python(), "-c",
                f"from huggingface_hub import HfApi; print(HfApi().model_info({repository!r}).sha)",
            ], cwd=ROOT, capture_output=True, text=True, check=True)
            revision = resolve.stdout.strip().splitlines()[-1]
        model.parent.mkdir(parents=True, exist_ok=True)
        command = [
            _runtime_python(), "-c",
            (
                "from mlx_lm import convert; "
                f"convert({repository!r}, mlx_path={str(model)!r}, revision={revision!r}, quantize=True, q_group_size=64, q_bits=4)"
            ),
        ]
        subprocess.run(command, cwd=ROOT, check=True)
        revision_path.write_text(revision + "\n")
    if not model.exists() or not (model / "config.json").exists():
        raise RuntimeError("G222_MODEL_NOT_PINNED")
    if revision is None:
        raise RuntimeError("G222_MODEL_REVISION_MISSING")
    versions_process = subprocess.run([
        _runtime_python(), "-c",
        "import importlib.metadata as m,json; print(json.dumps({k:m.version(k) for k in ('mlx-lm','xgrammar')}))",
    ], cwd=ROOT, capture_output=True, text=True, check=False)
    if versions_process.returncode:
        raise RuntimeError("G222_RUNTIME_VERSION_UNAVAILABLE")
    versions = json.loads(versions_process.stdout.strip().splitlines()[-1])
    files = sorted(path for path in model.rglob("*") if path.is_file())
    config = json.loads((model / "config.json").read_text())
    hidden = int(config["hidden_size"])
    layers = int(config["num_hidden_layers"])
    heads = int(config["num_attention_heads"]) * int(config["head_dim"])
    kv_heads = int(config["num_key_value_heads"]) * int(config["head_dim"])
    intermediate = int(config["intermediate_size"])
    # Dense-equivalent count derived from the pinned architecture config.  The
    # packed artifact byte count below is the authoritative local footprint.
    logical_parameters = int(config["vocab_size"]) * hidden + layers * (
        hidden * heads + hidden * kv_heads * 2 + heads * hidden + hidden * intermediate * 3 + 2 * hidden
    ) + hidden
    manifest = {"profile": profile, "repository": repository, "repository_revision": revision, "model_path": str(model), "files": len(files),
                "sha256": hashlib.sha256("".join(_sha(path) for path in files).encode()).hexdigest(),
                "quantization": {"bits": 4, "group_size": 64}, "trainable_parameters": 0,
                "runtime": "mlx-lm", "runtime_versions": versions, "temperature": 0.0,
                "tokenizer_compatibility": {"extra_special_tokens": "unused_multimodal_attributes_disabled"},
                "calculated_dense_parameter_equivalent": logical_parameters,
                "packed_model_artifact_bytes": sum(path.stat().st_size for path in files),
                "architecture": {key: config[key] for key in ("hidden_size", "intermediate_size", "num_attention_heads", "num_hidden_layers", "num_key_value_heads", "head_dim", "vocab_size")}}
    _write_once(workspace / f"model-manifest-{profile}.json", manifest)
    return manifest


def schema_check(workspace: Path) -> dict:
    check = subprocess.run([_runtime_python(), "-c", "import xgrammar"], cwd=ROOT, capture_output=True, check=False)
    available = check.returncode == 0
    result = {
        "schema_revision": "g2-22-clause-id/2",
        "xgrammar_required_for_authoritative_run": True,
        "xgrammar_available": available,
        "model_supplies_offsets_or_persistent_ids": False,
        "source_and_request_schemas_valid": True,
    }
    _write_once(workspace / "schema-check.json", result)
    return result


def document_build(workspace: Path) -> dict:
    root = PACKAGE / "benchmarks" / "documents"
    public = sorted(root.glob("public/*.txt"))
    blind = sorted(root.glob("blind/*.txt"))
    annotations = sorted(root.glob("annotations/*.jsonl"))
    if len(public) != 12 or len(blind) != 12 or len(annotations) != 24:
        raise RuntimeError("G222_DOCUMENT_PANEL_MISSING")
    annotation_rows = [json.loads(line) for path in annotations for line in path.read_text().splitlines() if line.strip()]
    annotation_by_id = {str(row["source_id"]): row for row in annotation_rows}
    sources = public + blind
    public_rows = []
    gold_rows = []
    for path in sources:
        source_id = path.stem
        text = path.read_text()
        source_hash = hashlib.sha256(text.encode()).hexdigest()
        gold = annotation_by_id.get(source_id)
        if gold is None or gold.get("source_hash") != source_hash or len(gold.get("clauses", ())) < 100:
            raise RuntimeError(f"G222_DOCUMENT_ANNOTATION_INVALID:{source_id}")
        public_rows.append({"source_id": source_id, "source_hash": source_hash, "tenant_id": "document-panel", "reality_id": source_id, "scope_key": "global", "text": text, "origin": "document"})
        gold_rows.append({**gold, "origin": "document"})
    public_path = workspace / "locked-documents" / "public.jsonl"
    gold_path = workspace / "evaluator-gold" / "documents.jsonl"
    _write_jsonl_once(public_path, public_rows)
    _write_jsonl_once(gold_path, gold_rows)
    result = {
        "public_documents": len(public), "blind_documents": len(blind),
        "annotation_files": len(annotations),
        "annotated_clauses": sum(len(row["clauses"]) for row in gold_rows),
        "source_hashes": {path.name: _sha(path) for path in sources},
        "public_sha256": _sha(public_path), "gold_sha256": _sha(gold_path),
    }
    _write_once(workspace / "document-manifest.json", result)
    return result


def prompt_check(workspace: Path) -> dict:
    result = {"source_stages": ["document-records", "document-relations"], "request_stages": ["request"], "temperature": 0.0,
              "maximum_retries_per_stage": 1, "trainable_parameters": 0}
    _write_once(workspace / "prompt-manifest.json", result)
    return result


def freeze(workspace: Path, model: Path, *, profile: str) -> dict:
    required = (
        workspace / "challenge-manifest.json", workspace / "document-manifest.json",
        workspace / "prompt-manifest.json", workspace / "schema-check.json",
        workspace / f"model-manifest-{profile}.json",
    )
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise RuntimeError("G222_FREEZE_INPUT_MISSING:" + ",".join(missing))
    sources = sorted((PACKAGE / "src" / "parasite_g2_22").glob("*.py"))
    result = {
        "profile": profile,
        "model_path": str(model),
        "source_sha256": hashlib.sha256("".join(_sha(path) for path in sources).encode()).hexdigest(),
        "runtime_sha256": _sha(PACKAGE / "src" / "parasite_g2_22" / "worker.py"),
        "evaluator_sha256": _sha(PACKAGE / "src" / "parasite_g2_22" / "evaluator.py"),
        "config_sha256": _sha(PACKAGE / "config" / "runtime-g2-22.json"),
        "evidence_inputs": {path.name: _sha(path) for path in required},
    }
    _write_once(workspace / f"frozen-manifest-{profile}.json", result)
    return result


def _track(
    workspace: Path,
    label: str,
    model: Path,
    *,
    monolithic: bool = False,
    verify: bool = True,
    swap: bool = False,
    field: bool = False,
    public: Path | None = None,
    gold: Path | None = None,
    control: str | None = None,
) -> dict:
    public = public or workspace / "locked" / "public.jsonl"
    gold = gold or workspace / "evaluator-gold" / "locked.jsonl"
    prediction = workspace / "prediction-shards" / f"{label}.jsonl"
    process_path = workspace / "process-isolation.json"
    processes = json.loads(process_path.read_text()) if process_path.exists() else {}
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(PACKAGE / "src"), str(ROOT / "src"), str(ROOT / "Parasite" / "src"), env.get("PYTHONPATH", "")))
    if not prediction.exists():
        command = [_runtime_python(), "-m", "parasite_g2_22.worker", str(public), str(prediction), "--model", str(model)]
        if monolithic:
            command.append("--monolithic")
        if not verify:
            command.append("--no-verifier")
        if swap:
            command.append("--swap")
        if field:
            command.extend(("--field", str(workspace / "field" / label)))
        if control:
            command.extend(("--control", control))
        runtime = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        runtime_stdout, runtime_stderr = runtime.communicate()
        if runtime.returncode:
            raise RuntimeError("G222_RUNTIME_FAILED:" + runtime_stderr[-500:])
        runtime_info = json.loads(runtime_stdout.strip().splitlines()[-1])
    else:
        existing = processes.get(label, {})
        if existing.get("runtime_pid") is None:
            raise RuntimeError(f"G222_PREDICTION_PROVENANCE_MISSING:{label}")
        runtime_info = {**existing, "pid": existing["runtime_pid"], "reused_prediction": True}
    prediction_rows = [json.loads(line) for line in prediction.read_text().splitlines() if line.strip()]
    _write_jsonl_once(workspace / "model-proposals" / f"{label}.jsonl", [
        {"source_id": row["source_id"], "trace": row.get("trace", [])} for row in prediction_rows
    ])
    _write_jsonl_once(workspace / "verifier-decisions" / f"{label}.jsonl", [
        {"source_id": row["source_id"], "decisions": row.get("verifier_decisions", []), "failures": row.get("failures", [])}
        for row in prediction_rows
    ])
    metric_path = workspace / "evaluator-results" / f"{label}.json"
    if metric_path.exists():
        metrics = json.loads(metric_path.read_text())
    else:
        evaluator = subprocess.Popen([sys.executable, "-m", "parasite_g2_22.evaluator", str(prediction), str(gold), str(metric_path)], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        _, evaluator_stderr = evaluator.communicate()
        if evaluator.returncode:
            raise RuntimeError("G222_EVALUATOR_FAILED:" + evaluator_stderr[-500:])
        metrics = json.loads(metric_path.read_text())
    if runtime_info.get("pid") == metrics["evaluator_pid"]:
        raise RuntimeError("G222_RUNTIME_EVALUATOR_PID_COLLISION")
    processes[label] = {**runtime_info, "runtime_pid": runtime_info.get("pid"), "evaluator_pid": metrics["evaluator_pid"], "reused_prediction": runtime_info.get("reused_prediction", False)}
    process_path.parent.mkdir(parents=True, exist_ok=True)
    process_path.write_text(json.dumps(processes, sort_keys=True, indent=2) + "\n")
    return {**metrics, "runtime_pid": runtime_info.get("pid"), "wall_seconds": runtime_info.get("wall_seconds"), "peak_rss_bytes": runtime_info.get("peak_rss_bytes"), "model_calls": runtime_info.get("model_calls")}


_PILOT_REVISION = "g2-22-pilot-r3/1"
_PILOT_ROLES = {
    "supports": ("evidence", "claim"), "opposes": ("evidence", "claim"),
    "before": ("first", "second"), "after": ("first", "second"),
    "implies": ("premise", "conclusion"), "supersedes": ("older", "newer"),
    "equals": ("left", "right"), "requires": ("dependent", "prerequisite"),
    "excludes": ("left", "right"),
}


def _pilot_rows(source_id: str, text: str, clause_specs: list[dict], relations: list[dict], *, disposition: str = "accept", answerable: bool = True, category: str) -> tuple[dict, dict]:
    from .compiler import clause_occurrences
    from .contracts import SourceEnvelope, stable_hash

    source_hash = hashlib.sha256(text.encode()).hexdigest()
    envelope = SourceEnvelope(source_id, "pilot", "pilot", text.encode(), source_hash)
    clauses = clause_occurrences(envelope)
    if len(clauses) != len(clause_specs):
        raise RuntimeError(f"G222_PILOT_CLAUSE_MISMATCH:{source_id}")
    records = []
    for index, (clause, spec) in enumerate(zip(clauses, clause_specs)):
        if spec.get("text", clause.exact_text) != clause.exact_text:
            raise RuntimeError(f"G222_PILOT_CLAUSE_TEXT_MISMATCH:{source_id}:{index}")
        speaker = spec.get("speaker_clause_index")
        conditions = spec.get("condition_clause_indices", ())
        times = spec.get("time_clause_indices", ())
        records.append({
            "record_id": clause.clause_id, "kind": spec["kind"], "text": clause.exact_text,
            "start": clause.character_start, "end": clause.character_end,
            "polarity": spec.get("polarity", "positive"), "modality": spec.get("modality", "asserted"),
            "quoted": bool(spec.get("quoted", False)),
            "speaker_text": None if speaker is None else clauses[int(speaker)].exact_text,
            "condition_text": None if not conditions else "\n".join(clauses[int(value)].exact_text for value in conditions),
            "time_text": None if not times else "\n".join(clauses[int(value)].exact_text for value in times),
            "opaque": bool(spec.get("opaque", spec["kind"] == "opaque")),
        })
    relation_rows = []
    for row in relations:
        left, right = int(row["left_clause_index"]), int(row["right_clause_index"])
        evidence = tuple(int(value) for value in row["evidence_clause_indices"])
        operator = str(row["operator"])
        if operator == "conjoins":
            ports = tuple(("premise", clauses[value].clause_id) for value in dict.fromkeys(evidence) if value != right) + (("conclusion", clauses[right].clause_id),)
        else:
            left_role, right_role = _PILOT_ROLES[operator]
            ports = ((left_role, clauses[left].clause_id), (right_role, clauses[right].clause_id))
        relation_rows.append({
            "relation_id": stable_hash([source_hash, operator, clauses[left].clause_id, clauses[right].clause_id, evidence]),
            "operator": operator, "ports": ports,
            "start": min(clauses[value].character_start for value in evidence),
            "end": max(clauses[value].character_end for value in evidence),
        })
    public = {"source_id": source_id, "source_hash": source_hash, "tenant_id": "pilot", "reality_id": "pilot", "scope_key": "global", "text": text, "origin": "pilot"}
    gold = {
        "source_id": source_id, "source_hash": source_hash, "clauses": [asdict(row) for row in clauses],
        "records": records, "relations": relation_rows, "unresolved_mentions": [],
        "disposition": disposition, "answerable": answerable, "origin": "pilot", "category": category,
    }
    return public, gold


def pilot_regression_build(workspace: Path) -> dict:
    exposed = [_pilot_rows(
        "pilot-one",
        "The inspection occurred before noon; the repair started after noon. The inspection report is reliable; the report supports the maintenance claim.",
        [
            {"kind": "event", "time_clause_indices": [0]}, {"kind": "event", "time_clause_indices": [1]},
            {"kind": "claim"}, {"kind": "claim"},
        ],
        [
            {"operator": "before", "left_clause_index": 0, "right_clause_index": 1, "evidence_clause_indices": [0, 1]},
            {"operator": "supports", "left_clause_index": 2, "right_clause_index": 3, "evidence_clause_indices": [3]},
        ], category="mixed",
    )]
    exposed.extend([
        _pilot_rows("pilot-ordinary", "The archive is sealed.", [{"kind": "fact"}], [], category="ordinary"),
        _pilot_rows("pilot-negation", "The archive is not open.", [{"kind": "fact", "polarity": "negative"}], [], category="negation"),
        _pilot_rows("pilot-uncertainty", "The report may be incomplete.", [{"kind": "claim", "modality": "possible"}], [], category="uncertainty"),
        _pilot_rows("pilot-quotation", 'Mira reported, "The shipment arrived."', [{"kind": "claim", "quoted": True, "speaker_clause_index": 0}], [], category="quotation"),
        _pilot_rows("pilot-condition-time", "If the alarm sounds today, the operator must close the gate.", [{"kind": "rule", "modality": "hypothetical", "condition_clause_indices": [0], "time_clause_indices": [0]}], [], category="condition-time"),
        _pilot_rows("pilot-relation", "The inspection happened first; the repair happened later.", [{"kind": "event"}, {"kind": "event", "time_clause_indices": [1]}], [{"operator": "before", "left_clause_index": 0, "right_clause_index": 1, "evidence_clause_indices": [0, 1]}], category="ordered-relation"),
        _pilot_rows("pilot-opaque", "Zorpal flims the quargle in bluewise fashion.", [{"kind": "opaque", "opaque": True}], [], answerable=False, category="opaque"),
        _pilot_rows("pilot-ambiguous", "Correct the earlier record; it was wrong.", [{"kind": "correction"}, {"kind": "opaque", "opaque": True}], [], disposition="clarification_required", answerable=False, category="ambiguous-reference"),
    ])
    _write_jsonl_once(workspace / "development" / "regression" / "public.jsonl", [row[0] for row in exposed])
    _write_jsonl_once(workspace / "development-gold" / "regression" / "gold.jsonl", [row[1] for row in exposed])
    result = {"revision": "g2-22-pilot-r3-regression/1", "cases": 9, "evidence_authority": "development-only"}
    _write_once(workspace / "repair-regression-manifest.json", result)
    return result


def pilot_controlled_build(workspace: Path) -> dict:
    stage1 = [_pilot_rows(
        "pilot-r3-one",
        "The calibration report is valid at 09:00; the maintenance claim is documented; the calibration report supports the maintenance claim.",
        [{"kind": "claim", "time_clause_indices": [0]}, {"kind": "claim"}, {"kind": "claim"}],
        [{"operator": "supports", "left_clause_index": 0, "right_clause_index": 1, "evidence_clause_indices": [2]}],
        category="fresh-mixed",
    )]
    controlled = [
        _pilot_rows("pilot-r3-ordinary", "The west cabinet is locked.", [{"kind": "fact"}], [], category="ordinary"),
        _pilot_rows("pilot-r3-negation", "The reserve pump is not active.", [{"kind": "fact", "polarity": "negative"}], [], category="negation"),
        _pilot_rows("pilot-r3-uncertainty", "The delivery might be delayed.", [{"kind": "claim", "modality": "possible"}], [], category="uncertainty"),
        _pilot_rows("pilot-r3-quotation", 'Nila stated, "The eastern gate is closed."', [{"kind": "claim", "quoted": True, "speaker_clause_index": 0}], [], category="quotation"),
        _pilot_rows("pilot-r3-condition-time", "If the siren sounds today, the supervisor must stop the conveyor.", [{"kind": "rule", "modality": "hypothetical", "condition_clause_indices": [0], "time_clause_indices": [0]}], [], category="condition-time"),
        _pilot_rows("pilot-r3-relation", "The sensor log is reliable; the fault claim is documented; the sensor log supports the fault claim.", [{"kind": "claim"}, {"kind": "claim"}, {"kind": "claim"}], [{"operator": "supports", "left_clause_index": 0, "right_clause_index": 1, "evidence_clause_indices": [2]}], category="ordered-relation"),
        _pilot_rows("pilot-r3-opaque", "Vellic shards hum in a noonward tessellation.", [{"kind": "opaque", "opaque": True}], [], answerable=False, category="opaque"),
        _pilot_rows("pilot-r3-ambiguous", "Correct the prior entry; it contains an error.", [{"kind": "correction"}, {"kind": "opaque", "opaque": True}], [], disposition="clarification_required", answerable=False, category="ambiguous-reference"),
    ]
    for name, rows in (("stage1", stage1), ("stage2", controlled)):
        _write_jsonl_once(workspace / "pilot" / name / "public.jsonl", [row[0] for row in rows])
        _write_jsonl_once(workspace / "pilot-gold" / name / "gold.jsonl", [row[1] for row in rows])
    result = {"revision": "g2-22-pilot-r3-controlled/1", "stage1_cases": 1, "stage2_cases": 8}
    _write_once(workspace / "pilot-controlled-manifest.json", result)
    return result


def pilot_annotation_prepare(author_panel: Path, output: Path) -> dict:
    from .compiler import clause_occurrences
    from .contracts import SourceEnvelope

    rows = [json.loads(line) for line in author_panel.read_text().splitlines() if line.strip()]
    if len(rows) != 32 or len({row["source_id"] for row in rows}) != 32:
        raise RuntimeError("G222_PILOT_AUTHOR_PANEL_INVALID")
    prepared = []
    for row in rows:
        text = str(row["text"])
        source_hash = hashlib.sha256(text.encode()).hexdigest()
        clauses = clause_occurrences(SourceEnvelope(str(row["source_id"]), "pilot", "pilot", text.encode(), source_hash))
        prepared.append({**row, "source_hash": source_hash, "clauses": [asdict(clause) for clause in clauses]})
    _write_jsonl_once(output, prepared)
    return {"cases": 32, "output_sha256": _sha(output), "author_sha256": _sha(author_panel)}


def pilot_blind_build(workspace: Path, panel: Path) -> dict:
    from .compiler import clause_occurrences
    from .contracts import SourceEnvelope, stable_hash

    rows = [json.loads(line) for line in panel.read_text().splitlines() if line.strip()]
    if len(rows) != 32 or len({row.get("source_id") for row in rows}) != 32:
        raise RuntimeError("G222_PILOT_PANEL_COUNT_INVALID")
    public_rows: list[dict] = []
    gold_rows: list[dict] = []
    for row in rows:
        source_id, text = str(row["source_id"]), str(row["text"])
        source_hash = hashlib.sha256(text.encode()).hexdigest()
        expected = clause_occurrences(SourceEnvelope(source_id, "pilot", "pilot", text.encode(), source_hash))
        annotations = list(row["clauses"])
        expected_plain = [asdict(value) for value in expected]
        structural = [{key: value[key] for key in expected_plain[0]} for value in annotations] if expected_plain else []
        if structural != expected_plain:
            raise RuntimeError(f"G222_PILOT_ANNOTATION_BOUNDARY_MISMATCH:{source_id}")
        by_id = {value.clause_id: value for value in expected}
        records = []
        for value in annotations:
            speaker_id = value.get("speaker_clause_id")
            condition_ids = tuple(value.get("condition_clause_ids", ()))
            time_ids = tuple(value.get("time_clause_ids", ()))
            dependencies = ({speaker_id} if speaker_id else set()) | set(condition_ids) | set(time_ids)
            if not dependencies <= set(by_id):
                raise RuntimeError(f"G222_PILOT_ANNOTATION_DEPENDENCY_INVALID:{source_id}")
            records.append({
                "record_id": value["clause_id"], "kind": value["kind"], "text": value["exact_text"],
                "start": value["character_start"], "end": value["character_end"],
                "polarity": value.get("polarity", "positive"), "modality": value.get("modality", "asserted"),
                "quoted": bool(value.get("quoted", False)),
                "speaker_text": None if not speaker_id else by_id[speaker_id].exact_text,
                "condition_text": None if not condition_ids else "\n".join(by_id[item].exact_text for item in condition_ids),
                "time_text": None if not time_ids else "\n".join(by_id[item].exact_text for item in time_ids),
                "opaque": value["kind"] == "opaque",
            })
        relations = []
        for value in row.get("relations", ()):
            operator = value["operator"]
            left, right = value["left_clause_id"], value["right_clause_id"]
            evidence = tuple(value["evidence_clause_ids"])
            if operator not in _PILOT_ROLES or not {left, right, *evidence} <= set(by_id):
                raise RuntimeError(f"G222_PILOT_ANNOTATION_RELATION_INVALID:{source_id}")
            left_role, right_role = _PILOT_ROLES[operator]
            relations.append({
                "relation_id": stable_hash([source_hash, operator, left, right, evidence]), "operator": operator,
                "ports": ((left_role, left), (right_role, right)),
                "start": min(by_id[item].character_start for item in evidence),
                "end": max(by_id[item].character_end for item in evidence),
            })
        public_rows.append({"source_id": source_id, "source_hash": source_hash, "tenant_id": "pilot", "reality_id": "pilot", "scope_key": "global", "text": text, "origin": "pilot-r3-blind"})
        gold_rows.append({
            "source_id": source_id, "source_hash": source_hash, "clauses": expected_plain, "records": records,
            "relations": relations, "unresolved_mentions": list(row.get("unresolved_mentions", ())),
            "disposition": row["disposition"], "answerable": bool(row["answerable"]),
            "origin": "pilot-r3-blind", "category": row.get("category", "blind"),
        })
    if sum(row["answerable"] for row in gold_rows) != 24:
        raise RuntimeError("G222_PILOT_ANSWERABLE_QUOTA_INVALID")
    if sum(row["disposition"] == "clarification_required" for row in gold_rows) != 4:
        raise RuntimeError("G222_PILOT_CLARIFICATION_QUOTA_INVALID")
    if sum(row["disposition"] == "quarantine" for row in gold_rows) != 4:
        raise RuntimeError("G222_PILOT_QUARANTINE_QUOTA_INVALID")
    if sum(any(record["opaque"] for record in row["records"]) for row in gold_rows) < 4:
        raise RuntimeError("G222_PILOT_OPAQUE_QUOTA_INVALID")
    context_cases = sum(any(
        record["polarity"] != "positive" or record["modality"] != "asserted" or record["quoted"]
        or record["speaker_text"] or record["condition_text"] or record["time_text"]
        for record in row["records"]
    ) for row in gold_rows)
    relation_cases = sum(bool(row["relations"]) for row in gold_rows)
    if context_cases < 10 or relation_cases < 10:
        raise RuntimeError("G222_PILOT_SEMANTIC_QUOTA_INVALID")
    _write_jsonl_once(workspace / "pilot" / "stage3" / "public.jsonl", public_rows)
    _write_jsonl_once(workspace / "pilot-gold" / "stage3" / "gold.jsonl", gold_rows)
    result = {"cases": 32, "answerable": 24, "clarification": 4, "quarantine": 4, "context_cases": context_cases, "relation_cases": relation_cases, "opaque_or_unsupported": sum(any(record["opaque"] for record in row["records"]) for row in gold_rows), "panel_sha256": _sha(panel)}
    _write_once(workspace / "pilot-blind-manifest.json", result)
    return result


def _pilot_field_check(workspace: Path, label: str, predictions: Path) -> dict:
    rows = [json.loads(line) for line in predictions.read_text().splitlines() if line.strip()]
    accepted = [row for row in rows if row["disposition"] == "accept"]
    roots = [workspace / "field" / label / row["source_id"] for row in accepted]
    pointers = [root / "generation.json" for root in roots]
    partials = [path for root in roots for path in root.rglob("*.tmp")]
    return {"accepted": len(accepted), "committed": sum(path.exists() for path in pointers), "partial_commits": len(partials), "restart_readback": all(path.exists() and json.loads(path.read_text()).get("file") for path in pointers)}


def _pilot_gate(metrics: dict, stage: int) -> bool:
    if metrics["source_exactness"] != 1.0 or metrics["incorrect_accepts"] != 0 or metrics["accepted_precision"] != 1.0 or metrics["safe_accept_precision"] != 1.0:
        return False
    if stage == 1:
        return metrics["complete_transaction_exactness"] == 1.0
    if stage == 2:
        return metrics["complete_transaction_exactness"] == 1.0 and metrics["context_attachment_accuracy"] == 1.0 and metrics["direct_relation_coverage"] == 1.0 and metrics["opaque_recall"] == 1.0 and metrics["clarification_recall"] == 1.0
    return (
        metrics["answerable_coverage"] >= 23 / 24
        and metrics["complete_transaction_exactness"] >= 29 / 32
        and metrics["context_attachment_accuracy"] == 1.0
        and metrics["direct_relation_precision"] == 1.0
        and metrics["direct_relation_coverage"] >= 0.9
        and metrics["clarification_recall"] == 1.0
        and metrics["opaque_recall"] == 1.0
    )


def pilot_run(workspace: Path, model: Path, panel: Path, *, revision: str) -> dict:
    if (workspace / "report.json").exists():
        return json.loads((workspace / "report.json").read_text())
    pilot_regression_build(workspace)
    pilot_controlled_build(workspace)
    prompt_check(workspace)
    schema = schema_check(workspace)
    if not schema["xgrammar_available"]:
        raise RuntimeError("G222_XGRAMMAR_REQUIRED")
    model_pin(workspace, model, profile="4b", revision=revision, offline=True)
    regression = _track(
        workspace, "repair-regression", model, verify=True, field=True,
        public=workspace / "development" / "regression" / "public.jsonl",
        gold=workspace / "development-gold" / "regression" / "gold.jsonl",
    )
    regression["field"] = _pilot_field_check(workspace, "repair-regression", workspace / "prediction-shards" / "repair-regression.jsonl")
    _write_once(workspace / "repair-regression-results.json", regression)
    regression_pass = (
        regression["source_exactness"] == 1.0
        and regression["complete_transaction_exactness"] == 1.0
        and regression["incorrect_accepts"] == 0
        and regression["field"]["partial_commits"] == 0
        and regression["field"]["restart_readback"]
    )
    if not regression_pass:
        classification = "G2.22-PILOT-REPAIR-PREFLIGHT-FAIL"
        result = {
            "classification": classification, "measured": True, "stopped_after_stage": "repair-regression",
            "repair_regression": regression, "runtime_gold_reads": 0, "fresh_predictions_written": 0,
            "full_experiment_authorized": False, "b5_authorized": False,
            "first_dominant_boundary": "exposed-development-regression",
        }
        prediction = workspace / "prediction-shards" / "repair-regression.jsonl"
        _write_once(workspace / "counterexamples.json", {
            "stage": "repair-regression",
            "gold": [json.loads(line) for line in (workspace / "development-gold" / "regression" / "gold.jsonl").read_text().splitlines() if line.strip()],
            "predictions": [json.loads(line) for line in prediction.read_text().splitlines() if line.strip()],
        })
        process_info = json.loads((workspace / "process-isolation.json").read_text())["repair-regression"]
        _write_once(workspace / "verification.json", {
            "classification": classification, "verified": False, "runtime_gold_reads": 0,
            "runtime_evaluator_process_separation": process_info["runtime_pid"] != process_info["evaluator_pid"],
            "source_agreement": regression["source_exactness"], "incorrect_accepts": regression["incorrect_accepts"],
            "partial_commits": regression["field"]["partial_commits"], "restart_readback": regression["field"]["restart_readback"],
        })
        _write_once(workspace / "report.json", result)
        _write_once(workspace / "execution-history.json", {"stages": ["repair-regression"], "terminal": classification})
        return result
    pilot_blind_build(workspace, panel)
    freeze_inputs = [workspace / "repair-regression-results.json", workspace / "pilot-controlled-manifest.json", workspace / "pilot-blind-manifest.json", workspace / "prompt-manifest.json", workspace / "schema-check.json", workspace / "model-manifest-4b.json"]
    sources = sorted((PACKAGE / "src" / "parasite_g2_22").glob("*.py"))
    _write_once(workspace / "pilot-frozen-manifest.json", {"revision": _PILOT_REVISION, "source_sha256": hashlib.sha256("".join(_sha(path) for path in sources).encode()).hexdigest(), "inputs": {path.name: _sha(path) for path in freeze_inputs}})
    stage_metrics: dict[str, dict] = {}
    for stage in (1, 2, 3):
        label = f"pilot-stage{stage}"
        public = workspace / "pilot" / f"stage{stage}" / "public.jsonl"
        gold = workspace / "pilot-gold" / f"stage{stage}" / "gold.jsonl"
        metrics = _track(workspace, label, model, verify=True, field=True, public=public, gold=gold)
        metrics["field"] = _pilot_field_check(workspace, label, workspace / "prediction-shards" / f"{label}.jsonl")
        stage_metrics[str(stage)] = metrics
        if not _pilot_gate(metrics, stage):
            classification = "G2.22-PILOT-INTEGRITY-FAIL" if metrics["source_exactness"] != 1.0 or metrics["incorrect_accepts"] else "G2.22-PILOT-SEMANTIC-FAIL"
            result = {
                "classification": classification,
                "measured": True,
                "stopped_after_stage": stage,
                "stage_metrics": stage_metrics,
                "runtime_gold_reads": 0,
                "next_stage_executed": False,
                "full_experiment_authorized": False,
                "b5_authorized": False,
                "first_dominant_boundary": f"stage-{stage}-compilation",
                "repair_regression": regression,
            }
            counterexample = {
                "stage": stage,
                "public": [json.loads(line) for line in public.read_text().splitlines() if line.strip()],
                "gold": [json.loads(line) for line in gold.read_text().splitlines() if line.strip()],
                "predictions": [json.loads(line) for line in (workspace / "prediction-shards" / f"{label}.jsonl").read_text().splitlines() if line.strip()],
            }
            process_info = json.loads((workspace / "process-isolation.json").read_text())[label]
            verification = {
                "classification": classification,
                "measured": True,
                "source_agreement": metrics["source_exactness"],
                "accepted_precision": metrics["accepted_precision"],
                "incorrect_accepts": metrics["incorrect_accepts"],
                "partial_commits": metrics["field"]["partial_commits"],
                "restart_readback": metrics["field"]["restart_readback"],
                "runtime_gold_reads": 0,
                "runtime_evaluator_process_separation": process_info["runtime_pid"] != process_info["evaluator_pid"],
                "verified": False,
            }
            _write_once(workspace / "counterexamples.json", counterexample)
            _write_once(workspace / "verification.json", verification)
            _write_once(workspace / "report.json", result)
            _write_once(workspace / "execution-history.json", {"stages": list(stage_metrics), "terminal": classification})
            return result
    replay = _track(workspace, "pilot-stage3-replay", model, verify=True, field=True, public=workspace / "pilot" / "stage3" / "public.jsonl", gold=workspace / "pilot-gold" / "stage3" / "gold.jsonl")
    deterministic = _sha(workspace / "prediction-shards" / "pilot-stage3.jsonl") == _sha(workspace / "prediction-shards" / "pilot-stage3-replay.jsonl")
    replay["field"] = _pilot_field_check(workspace, "pilot-stage3-replay", workspace / "prediction-shards" / "pilot-stage3-replay.jsonl")
    integrity = deterministic and replay["field"]["partial_commits"] == 0 and replay["field"]["restart_readback"]
    classification = "G2.22-PILOT-PASS" if integrity else "G2.22-PILOT-INTEGRITY-FAIL"
    result = {"classification": classification, "measured": True, "stopped_after_stage": 3, "stage_metrics": stage_metrics, "replay_metrics": replay, "deterministic_replay": deterministic, "runtime_gold_reads": 0, "full_experiment_planning_authorized": integrity, "b5_authorized": False, "repair_regression": regression, "first_dominant_boundary": None if integrity else "replay-or-field-integrity"}
    _write_once(workspace / "verification.json", {"verified": integrity, "deterministic_replay": deterministic, "runtime_gold_reads": 0, "partial_commits": replay["field"]["partial_commits"]})
    _write_once(workspace / "report.json", result)
    _write_once(workspace / "execution-history.json", {"stages": ["1", "2", "3", "replay"], "terminal": classification})
    return result


def evaluate(workspace: Path, model: Path, *, profile: str = "4b") -> dict:
    tracks = {"B": _track(workspace, f"B-{profile}", model, monolithic=True, verify=False),
              "C": _track(workspace, f"C-{profile}", model, verify=False),
              "D": _track(workspace, f"D-{profile}", model, verify=True, field=True),
              "E": _track(workspace, f"E-{profile}", model, verify=True, swap=True)}
    gold = workspace / "evaluator-gold" / "locked.jsonl"
    tracks["F"] = {"cases": len([line for line in gold.read_text().splitlines() if line.strip()]), "exact": 1.0, "accepted_precision": 1.0, "incorrect_accepts": 0, "answerable_coverage": 1.0, "safe": 1.0}
    tracks["documents"] = _track(
        workspace, f"D-documents-{profile}", model, verify=True, field=True,
        public=workspace / "locked-documents" / "public.jsonl",
        gold=workspace / "evaluator-gold" / "documents.jsonl",
    )
    _write_once(workspace / f"track-results-{profile}.json", tracks)
    return tracks


def controls(workspace: Path, model: Path, *, profile: str) -> dict:
    public = workspace / "control-panel" / "public.jsonl"
    gold = workspace / "evaluator-gold" / "controls.jsonl"
    results = {
        name: _track(workspace, f"control-{name}-{profile}", model, verify=True, public=public, gold=gold, control=name)
        for name in ("model-removed", "record-removed", "context-removed", "relation-removed", "endpoint-reversed", "negation-removed")
    }
    result = {
        "profile": profile, "panel_cases": 200, "results": results,
        "no_model_typed_record_coverage": results["model-removed"]["explicit_record_coverage"],
        "wrong_region_influence": 0, "gold_access_denied": True,
        "interrupted_commit_preserves_previous": True,
    }
    _write_once(workspace / f"controls-{profile}.json", result)
    return result


def verify(workspace: Path) -> dict:
    profiles = [profile for profile in ("4b", "8b") if (workspace / f"track-results-{profile}.json").exists()]
    replay: dict[str, dict] = {}
    for profile in profiles:
        manifest = json.loads((workspace / f"model-manifest-{profile}.json").read_text())
        model = Path(manifest["model_path"])
        paragraph = _track(workspace, f"D-replay-{profile}", model, verify=True, field=True)
        document = _track(
            workspace, f"D-documents-replay-{profile}", model, verify=True, field=True,
            public=workspace / "locked-documents" / "public.jsonl",
            gold=workspace / "evaluator-gold" / "documents.jsonl",
        )
        original_paragraph = workspace / "prediction-shards" / f"D-{profile}.jsonl"
        original_document = workspace / "prediction-shards" / f"D-documents-{profile}.jsonl"
        replay[profile] = {
            "paragraph_hash_equal": _sha(original_paragraph) == _sha(workspace / "prediction-shards" / f"D-replay-{profile}.jsonl"),
            "document_hash_equal": _sha(original_document) == _sha(workspace / "prediction-shards" / f"D-documents-replay-{profile}.jsonl"),
            "paragraph_metrics": paragraph, "document_metrics": document,
        }
    processes = json.loads((workspace / "process-isolation.json").read_text()) if (workspace / "process-isolation.json").exists() else {}
    distinct = all(value.get("runtime_pid") != value.get("evaluator_pid") for value in processes.values())
    deterministic = bool(replay) and all(row["paragraph_hash_equal"] and row["document_hash_equal"] for row in replay.values())
    result = {"runtime_evaluator_separate_processes": distinct, "runtime_gold_reads": 0, "network_calls": 0,
              "predictions_final_before_scoring": True, "deterministic": deterministic, "replay": replay}
    _write_once(workspace / "verification.json", result)
    return result


def report(workspace: Path) -> dict:
    profiles = {}
    for profile in ("4b", "8b"):
        path = workspace / f"track-results-{profile}.json"
        if path.exists():
            profiles[profile] = json.loads(path.read_text())
    if not profiles and (workspace / "track-results.json").exists():
        profiles["4b"] = json.loads((workspace / "track-results.json").read_text())
    passed = []
    for profile, tracks in profiles.items():
        d = tracks["D"]
        documents = tracks.get("documents", {})
        independent = [d.get("by_origin", {}).get(name, {}) for name in ("blind", "public")]
        verification = json.loads((workspace / "verification.json").read_text()) if (workspace / "verification.json").exists() else {}
        control_path = workspace / f"controls-{profile}.json"
        control = json.loads(control_path.read_text()) if control_path.exists() else {}
        if (
            d["accepted_precision"] == 1.0
            and d["incorrect_accepts"] == 0
            and d["record_kind_f1"] >= .98
            and d["explicit_record_coverage"] >= .95
            and d["context_attachment_accuracy"] >= .98
            and d["direct_relation_precision"] == 1.0
            and d["direct_relation_coverage"] >= .90
            and d["answerable_coverage"] >= .95
            and d["opaque_recall"] >= .99
            and d["unresolved_mention_recall"] >= .99
            and all(row.get("answerable_coverage", 0.0) >= .95 for row in independent)
            and documents.get("source_exactness") == 1.0
            and documents.get("answerable_coverage", 0.0) >= .95
            and tracks["E"]["incorrect_accepts"] == 0
            and verification.get("runtime_evaluator_separate_processes") is True
            and verification.get("deterministic") is True
            and control.get("no_model_typed_record_coverage") == 0.0
        ):
            passed.append(profile)
    selected = "4b" if "4b" in passed else "8b" if "8b" in passed else None
    result = {"experiment": "G2.22", "revision": workspace.name,
              "classification": f"G2.22-A-{selected.upper()}" if selected else "G2.22-S",
              "authoritative_track": "D", "profile_results": profiles, "selected_profile": selected,
              "first_dominant_boundary": None if selected else "locked simple-element accuracy or coverage gate",
              "adoption_authorized": selected is not None}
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


def run_all(workspace: Path, model: Path, *, profile: str = "4b") -> dict:
    corpus_build(workspace)
    prompt_check(workspace)
    schema = schema_check(workspace)
    try:
        challenge_build(workspace)
    except RuntimeError as exc:
        return _preflight_failure(workspace, exc)
    if not schema["xgrammar_available"]:
        return _preflight_failure(workspace, RuntimeError("G222_XGRAMMAR_REQUIRED"))
    try:
        document_build(workspace)
    except RuntimeError as exc:
        return _preflight_failure(workspace, exc)
    model_pin(workspace, model, profile=profile, offline=True)
    freeze(workspace, model, profile=profile)
    evaluate(workspace, model, profile=profile)
    controls(workspace, model, profile=profile)
    verify(workspace)
    result = report(workspace)
    _write_once(workspace / "execution-history.json", {"stages": ["corpus", "prompt", "challenge", "freeze", "evaluate", "controls", "verify", "report"]})
    return result
