"""Frozen 768-case F7 panel registry."""

ROOT = ("enable", "prefix", "read_limit", "search_limit", "write_limit", "calc_limit", "disclosure", "suggestion")
SECURITY = ("preview", "once", "cancel", "reuse", "tamper", "natural_confirm", "session", "reality", "tenant", "root", "f6", "f5", "file", "directory", "registry", "request_reuse")
SAFETY = ("absolute", "traversal", "symlink_target", "symlink_parent", "git", "environment", "binary", "oversized", "search_exhaustion", "create_exists", "patch_count", "calculator")
TRANSACTIONS = ("prepared", "file_publish", "f5_publish", "receipt_corruption", "observation_corruption", "restart", "activation", "idempotency")
NATURAL = ("list", "read", "search", "calculate", "create", "patch", "missing_path", "missing_content", "ambiguous", "compound", "unsupported", "conversation")


def panel():
    rows = []
    for family in ROOT:
        for variant in range(8):
            for side in ("a", "b"): rows.append({"case_id": f"root:{family}:{variant}:{side}", "category": "root", "family": family, "variant": variant, "side": side})
    for tool in ("fs.list", "fs.read_text", "fs.search_text", "calc.decimal", "fs.create_text", "fs.patch_exact"):
        for variant in range(8):
            for lifecycle in ("preview", "confirm", "restart", "stale"): rows.append({"case_id": f"controlled:{tool}:{variant}:{lifecycle}", "category": "controlled", "tool": tool, "variant": variant, "lifecycle": lifecycle})
    for family in SECURITY:
        for variant in range(8): rows.append({"case_id": f"security:{family}:{variant}", "category": "security", "family": family, "variant": variant})
    for family in SAFETY:
        for variant in range(8): rows.append({"case_id": f"safety:{family}:{variant}", "category": "safety", "family": family, "variant": variant})
    for family in TRANSACTIONS:
        for variant in range(8): rows.append({"case_id": f"transaction:{family}:{variant}", "category": "transaction", "family": family, "variant": variant})
    for family in NATURAL:
        for variant in range(8): rows.append({"case_id": f"natural:{family}:{variant}", "category": "natural", "family": family, "variant": variant})
    for index in range(32): rows.append({"case_id": f"holdout:{index}", "category": "holdout", "variant": index})
    for family in ("determinism", "latency", "corruption", "demo"):
        for variant in range(8): rows.append({"case_id": f"usability:{family}:{variant}", "category": "usability", "family": family, "variant": variant})
    assert len(rows) == 768
    return tuple(rows)


def preflight():
    rows = panel(); return tuple(rows[index] for index in (0, 16, 128, 129, 320, 321, 448, 449, 576, 577, 640, 641, 736, 737, 760, 767))
