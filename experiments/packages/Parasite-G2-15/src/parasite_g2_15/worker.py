"""Runtime-only subprocess: it receives public text and writes predictions."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from .compiler import compile_text
from .router import load


def main() -> int:
    public_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    track = sys.argv[3]
    checkpoint = Path(sys.argv[4]) if len(sys.argv) == 5 else None
    router = None if checkpoint is None else load(Path.cwd(), checkpoint)
    rows = []
    for row in (json.loads(line) for line in public_path.read_text().splitlines() if line):
        if router is None:
            result = compile_text(row["case_id"], row["text"], track)
        else:
            route_label, _, forwards = router.classify(row["text"])
            result = compile_text(row["case_id"], row["text"], track, route_label=route_label, encoder_forwards=forwards)
        rows.append(asdict(result))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
