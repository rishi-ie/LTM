from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from ltm_vnm0.compiler import DirectionalSlotCompiler, FrozenEncoder
from ltm_vnm0.dataset import build_cases, load_jsonl
from ltm_vnm0.runtime import _load_arrays, build_problem
from ltm_vnm0.schemas import VectorMumbrane


def test_vector_mumbrane_is_grounded_and_read_only() -> None:
    source = "From alpha, travel to beta."
    source_sha = hashlib.sha256(source.encode()).hexdigest()
    vector = np.arange(8, dtype=np.float32) + 1
    item = VectorMumbrane(
        "m", "s", source_sha, 0, len(source), vector,
        vector.reshape(1, -1), vector.reshape(1, -1), vector.reshape(1, -1),
        1.0, .9, hashlib.sha256(b"m").hexdigest(),
    )
    assert not item.content.flags.writeable
    assert abs(float(np.linalg.norm(item.inbound[0])) - 1.0) < 1e-6


def test_controlled_public_archive_has_no_hidden_path_and_builds_problem(tmp_path: Path) -> None:
    build_cases(tmp_path, "development", {"oracle": 2}, [8], 16, 42)
    root = tmp_path / "datasets/development"
    public = load_jsonl(root / "public/cases.jsonl")
    hidden = load_jsonl(root / "evaluator-gold/gold.jsonl")
    fields = {row["field_id"]: row for row in load_jsonl(root / "public/fields.jsonl")}
    assert all("intended_path" not in row and "depth" not in row for row in public)
    assert all("intended_path" in row for row in hidden)
    field = fields[public[0]["field_id"]]
    arrays = _load_arrays(root, field)
    problem = build_problem(public[0], arrays, {"prompt_weight": 2.0, "compatibility_weight": 1.0, "length_cost": .15})
    assert problem.compatibility.shape == (8, 8)


def test_runtime_module_has_no_hidden_archive_capability() -> None:
    source = (Path(__file__).resolve().parents[2] / "src/ltm_vnm0/runtime.py").read_text(encoding="utf-8")
    assert "evaluator-gold" not in source
    assert "intended_path" not in source
    assert "from .evaluator" not in source


def test_compiler_is_bounded_and_local_encoder_loads() -> None:
    model = DirectionalSlotCompiler(384, 8)
    assert sum(parameter.numel() for parameter in model.parameters()) < 2_000_000
    repository = Path(__file__).resolve().parents[4]
    encoder = FrozenEncoder(repository / ".models/all-MiniLM-L6-v2")
    hidden, mask = encoder.encode(["The channel beginning at amber falcon terminates at silver harbor."])
    content, inbound, outbound, confidence = model(hidden, mask)
    assert content.shape == (1, 384)
    assert inbound.shape == outbound.shape == (1, 8, 384)
    assert 0.0 <= float(confidence[0].detach()) <= 1.0
    json.dumps({"encoder_sha256": encoder.manifest_sha256})
