from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

from .contracts import ParagraphCompilation, ParagraphRequest


class PropositionField:
    """Small append-only experiment field with atomic generation pointers."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.pointer = self.root / "generation.json"

    def _read(self) -> dict:
        if not self.pointer.exists():
            return {"generation": 0, "transactions": []}
        return json.loads(self.pointer.read_text())

    def commit(self, request: ParagraphRequest, compilation: ParagraphCompilation) -> str:
        if compilation.disposition != "accept":
            raise ValueError("only accepted compilations may be committed")
        current = self._read()
        generation = current["generation"] + 1
        record = {"request": asdict(request), "compilation": asdict(compilation)}
        temporary = self.root / f"generation-{generation}.tmp"
        final = self.root / f"generation-{generation}.json"
        payload = json.dumps({"generation": generation, "transactions": current["transactions"] + [record]}, sort_keys=True, ensure_ascii=False)
        temporary.write_text(payload)
        os.replace(temporary, final)
        pointer_tmp = self.root / "generation.pointer.tmp"
        pointer_tmp.write_text(json.dumps({"generation": generation, "file": final.name}, sort_keys=True))
        os.replace(pointer_tmp, self.pointer)
        return compilation.transaction_hash

    def read(self) -> dict:
        pointer = self._read()
        if "file" in pointer:
            return json.loads((self.root / pointer["file"]).read_text())
        return pointer
