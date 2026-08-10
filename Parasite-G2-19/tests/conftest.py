from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "Parasite-G2-19" / "src"),
    str(ROOT / "Parasite" / "src"),
    str(ROOT / "src"),
]
