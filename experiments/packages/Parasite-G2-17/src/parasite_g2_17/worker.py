from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from .attention import SharedAttention
from .compiler import compile_text


def main() -> None:
    public, output, track = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    attention = SharedAttention(Path(__file__).resolve().parents[5]) if "--encoder" in sys.argv[4:] else None
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        for line in public.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            handle.write(json.dumps(asdict(compile_text(row["case_id"], row["text"], track, attention)), sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
