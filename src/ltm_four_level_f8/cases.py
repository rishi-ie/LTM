"""Frozen 896-execution F8 panel registry."""

ROOT = ("enable", "steps", "tool", "writes", "selector", "materialized", "disclosure", "suggestion")
COMPILER = ("literal", "field", "index", "unique", "unique_filter", "join", "template", "multiple", "type", "ambiguous")
WORKFLOW = ("calc", "list", "read", "search", "search_read", "list_read", "calc_chain", "three_calc", "unicode_read", "unicode_search", "two_reads", "template_calc", "bounded_read", "empty_search", "ambiguous_stop", "restart")
WRITE = ("create", "create_template", "patch", "patch_dynamic", "first_token", "confirm_once", "stale", "cancel", "restart", "cross_session", "two_writes", "nonfinal")
SECURITY = ("preview", "tamper", "reuse", "natural_confirm", "session", "reality", "tenant", "root", "f8", "f7", "f5", "more_three", "branch", "loop", "retry", "after_failure")
RECOVERY = ("first_failure", "middle_failure", "final_failure", "ambiguous", "resource", "interrupted", "restart", "replay", "activation", "step_corruption", "plan_corruption", "state_corruption")
NATURAL = ("search_read", "calculate", "list_read", "read_calc", "create", "patch", "missing", "ambiguous", "multiple_write", "unsupported", "conversation", "injection")


def panel():
    rows = []
    for family in ROOT:
        for variant in range(8):
            for side in ("a", "b"): rows.append({"case_id": f"root:{family}:{variant}:{side}", "category": "root", "family": family, "variant": variant, "side": side})
    for family in COMPILER:
        for variant in range(8):
            for side in ("a", "b"): rows.append({"case_id": f"compiler:{family}:{variant}:{side}", "category": "compiler", "family": family, "variant": variant, "side": side})
    for family in WORKFLOW:
        for variant in range(8): rows.append({"case_id": f"workflow:{family}:{variant}", "category": "workflow", "family": family, "variant": variant})
    for family in WRITE:
        for variant in range(8): rows.append({"case_id": f"write:{family}:{variant}", "category": "write", "family": family, "variant": variant})
    for family in SECURITY:
        for variant in range(8): rows.append({"case_id": f"security:{family}:{variant}", "category": "security", "family": family, "variant": variant})
    for family in RECOVERY:
        for variant in range(8): rows.append({"case_id": f"recovery:{family}:{variant}", "category": "recovery", "family": family, "variant": variant})
    for family in NATURAL:
        for variant in range(8): rows.append({"case_id": f"natural:{family}:{variant}", "category": "natural", "family": family, "variant": variant})
    for variant in range(32): rows.append({"case_id": f"holdout:{variant}", "category": "holdout", "variant": variant})
    for family in ("determinism", "latency", "corruption", "demo"):
        for variant in range(8): rows.append({"case_id": f"usability:{family}:{variant}", "category": "usability", "family": family, "variant": variant})
    assert len(rows) == 896
    return tuple(rows)


def preflight():
    rows = panel(); indexes = (0, 16, 128, 160, 288, 320, 448, 480, 576, 608, 704, 736, 800, 832, 864, 895)
    return tuple(rows[index] for index in indexes)

