from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from .attention import SharedAttention
from .compiler import compile_text


def main() -> None:
    public, output = map(Path, sys.argv[1:3]); track = sys.argv[3]
    # Performance runs exercise the semantic stages independently.  The
    # frozen model-check is the explicit one-forward integration measurement;
    # a later authoritative challenge run invokes this worker with --encoder.
    use_encoder = "--encoder" in sys.argv[4:]
    attention = SharedAttention(Path(__file__).resolve().parents[3]) if use_encoder else None
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        for line in public.read_text(encoding="utf-8").splitlines():
            row = json.loads(line); result = compile_text(row["case_id"], row["text"], track, attention, tuple(row.get("region", ("tenant", "reality", "", "global", None))))
            handle.write(json.dumps(asdict(result), sort_keys=True) + "\n")
if __name__ == "__main__": main()
