from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np

from moth.runtime import MothRuntime


class FakeEncoder:
    width = 16
    root_sha256 = "f" * 64

    def encode(self, text: str):
        matches = list(re.finditer(r"\w+|[^\w\s]", text, re.UNICODE))
        ids, tokens, offsets, rows = [], [], [], []
        for match in matches:
            token = match.group(0)
            raw = hashlib.sha256(token.casefold().encode()).digest()
            row = np.frombuffer(raw[: self.width], dtype=np.uint8).astype(np.float64) + 1.0
            row /= np.linalg.norm(row)
            ids.append(int.from_bytes(raw[:2], "big"))
            tokens.append(token)
            offsets.append(match.span())
            rows.append(row)
        owners = [(0, index, False) for index in range(len(ids))]
        return ids, tokens, offsets, np.asarray(rows, dtype="<f4"), owners


def build_runtime(tmp_path: Path) -> MothRuntime:
    repository = Path(__file__).resolve().parents[1]
    model = tmp_path / "model"
    model.mkdir(parents=True)
    (model / "config.json").write_text("{}", encoding="utf-8")
    workspace = tmp_path / "workspace"
    MothRuntime.initialize(
        workspace,
        repository / "config" / "moth-root-v1.json",
        model,
        repository.parent / "runtime" / "config" / "root-v19.json",
        sorted((repository / "config" / "dimensions").glob("*.json")),
    )
    return MothRuntime(workspace, FakeEncoder())


def compile_review(runtime: MothRuntime, text: str, source_id: str = "review") -> None:
    runtime.compile(
        source_id=source_id,
        text=text,
        tier="primary",
        scope_id="global",
        independent_source_key=source_id,
    )


def ask_review(runtime: MothRuntime, request_id: str = "q1"):
    return runtime.ask(
        session_id="main",
        request_id=request_id,
        question="Should we approve Change Aurora?",
        dimension_ids=["software-review-v1"],
        use_minimax=False,
    )
