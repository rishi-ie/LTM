"""Local credential loading for explicit live qualification commands."""

from __future__ import annotations

import os
from pathlib import Path


def load_local_environment() -> None:
    """Load only an unset MiniMax key from the repository-local ignored `.env` file."""
    if os.environ.get("MINIMAX_API_KEY"):
        return
    path = Path.cwd() / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        if line.startswith("MINIMAX_API_KEY="):
            value = line.partition("=")[2].strip()
            if value:
                os.environ["MINIMAX_API_KEY"] = value
            return
