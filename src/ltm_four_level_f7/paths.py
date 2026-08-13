"""Path confinement and deterministic filesystem manifests."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

from .contracts import digest, sha_bytes

PROTECTED_NAMES = frozenset({".git", ".ssh", ".aws", ".gnupg", "credentials", "credentials.json", "secrets", "model-cache", ".cache"})


def _protected(part: str) -> bool:
    lowered = part.casefold()
    return lowered in PROTECTED_NAMES or lowered == ".env" or lowered.startswith(".env.")


def confined(root: Path, relative: str, limits: dict, prefixes: list[str], *, create: bool = False) -> Path:
    if not isinstance(relative, str) or not relative or len(relative) > limits["maximum_path_codepoints"] or "\0" in relative or "\\" in relative:
        raise ValueError("PATH_INVALID")
    pure = PurePosixPath(relative)
    if pure.is_absolute() or any(part in {"", ".", ".."} for part in pure.parts if len(pure.parts) > 1) or any(_protected(part) for part in pure.parts):
        raise ValueError("PATH_FORBIDDEN")
    normalized = pure.as_posix()
    allowed = any(prefix == "." or normalized == prefix or normalized.startswith(prefix.rstrip("/") + "/") for prefix in prefixes)
    if not allowed:
        raise ValueError("PATH_PREFIX_FORBIDDEN")
    root = root.resolve(strict=True)
    cursor = root
    parts = list(pure.parts)
    for index, part in enumerate(parts):
        cursor = cursor / part
        if cursor.exists() or cursor.is_symlink():
            if cursor.is_symlink():
                raise ValueError("PATH_SYMLINK_FORBIDDEN")
            resolved = cursor.resolve(strict=True)
            if resolved != root and root not in resolved.parents:
                raise ValueError("PATH_ESCAPE")
            cursor = resolved
        elif not create or index != len(parts) - 1:
            raise ValueError("PATH_NOT_FOUND")
    if cursor != root and root not in cursor.parent.resolve(strict=True).parents and cursor.parent.resolve(strict=True) != root:
        raise ValueError("PATH_ESCAPE")
    return cursor


def file_manifest(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {"exists": False}
    stat = path.stat()
    if path.is_dir():
        rows = []
        for child in sorted(path.iterdir(), key=lambda item: item.name):
            if child.is_symlink():
                rows.append((child.name, "symlink", None))
            else:
                child_stat = child.stat(); rows.append((child.name, "dir" if child.is_dir() else "file", child_stat.st_size))
        return {"exists": True, "kind": "directory", "identity": [stat.st_dev, stat.st_ino], "entries_hash": digest(rows)}
    data = path.read_bytes()
    return {"exists": True, "kind": "file", "identity": [stat.st_dev, stat.st_ino], "size": len(data), "sha256": sha_bytes(data)}


def relative_name(root: Path, path: Path) -> str:
    return path.relative_to(root.resolve()).as_posix()
