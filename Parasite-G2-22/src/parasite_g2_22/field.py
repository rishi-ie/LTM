from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

from .contracts import ParagraphCompilation, ParagraphRequest
from .g1writer import materialize


class MumbraneField:
    """Experiment-only append-only field with pointer-swapped generations."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.pointer = root / "generation.json"

    def _read(self) -> dict:
        if not self.pointer.exists():
            return {"generation": 0, "transactions": []}
        pointer = json.loads(self.pointer.read_text())
        return json.loads((self.root / pointer["file"]).read_text()) if "file" in pointer else pointer

    def commit(self, request: ParagraphRequest, compilation: ParagraphCompilation) -> str:
        if compilation.disposition != "accept":
            raise ValueError("G222_NON_ACCEPTED_COMMIT")
        mumbrane, fieldir, archive = materialize(request, compilation)
        current = self._read()
        generation = int(current["generation"]) + 1
        record = {"request": asdict(request), "compilation": asdict(compilation),
                  "mumbrane_substrate_sha256": mumbrane.substrate_sha256,
                  "fieldir": repr(fieldir), "archive": repr(archive)}
        final = self.root / f"generation-{generation}.json"
        temporary = final.with_suffix(".tmp")
        temporary.write_text(json.dumps({"generation": generation, "transactions": current["transactions"] + [record]}, sort_keys=True, ensure_ascii=False))
        os.replace(temporary, final)
        pointer_tmp = self.pointer.with_suffix(".tmp")
        pointer_tmp.write_text(json.dumps({"generation": generation, "file": final.name}, sort_keys=True))
        os.replace(pointer_tmp, self.pointer)
        return compilation.transaction_hash

    def read(self) -> dict:
        return self._read()
