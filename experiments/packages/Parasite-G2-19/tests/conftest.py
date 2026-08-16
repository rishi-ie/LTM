from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [
    str(ROOT / "experiments/packages/Parasite-G2-19" / "src"),
    str(ROOT / "Parasite" / "src"),
    str(ROOT / "src"),
]
