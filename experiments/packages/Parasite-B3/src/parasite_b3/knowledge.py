"""Declarative B3 prior catalogue and contamination-safe macro audit."""

from __future__ import annotations

from .contracts import MacroSchema, PrimitiveSchema, digest

# Active means executable today.  The larger design catalogue stays out of the
# manifest until each operation has a separately replayable implementation.
_GROUPS = {
    "geometry": ("identity", "crop", "rotate90", "rotate180", "rotate270", "reflect_horizontal", "reflect_vertical", "transpose"),
    "object": ("recolor", "fill_bbox", "outline_bbox", "hollow_bbox", "swap_foreground_background"),
}


def primitives() -> tuple[PrimitiveSchema, ...]:
    rows = []
    inverses = {"rotate": "rotate", "reflect": "reflect", "transpose": "transpose", "union": None, "difference": None}
    for group, names in _GROUPS.items():
        for name in names:
            payload = {"group": group, "name": name, "input": "Grid", "output": "Grid"}
            rows.append(PrimitiveSchema(name, "Grid", "Grid", ("observed_parameter",), 1, inverses.get(name), digest(payload)))
    return tuple(rows)


def audit_macro(raw: dict) -> MacroSchema:
    forbidden = {"task_id", "task_hash", "output_grid", "program_trace", "family"}
    if forbidden & raw.keys(): raise ValueError("MACRO_CONTAMINATION")
    operations = tuple(raw.get("operations", ()))
    valid = {item.name for item in primitives()}
    if not operations or len(operations) > 4 or any(item not in valid for item in operations): raise ValueError("MACRO_OPERATIONS_INVALID")
    signatures = tuple(sorted(set(raw.get("structural_signatures", ()))))
    if int(raw.get("support_count", 0)) < 5 or len(signatures) < 3: raise ValueError("MACRO_SUPPORT_INSUFFICIENT")
    return MacroSchema(operations, int(raw["support_count"]), signatures, digest({"operations": operations, "support": int(raw["support_count"]), "signatures": signatures}))


def distill_abstract_macros(candidates: list[dict]) -> tuple[MacroSchema, ...]:
    # ponytail: callers supply already abstracted development observations; raw task rows never enter this function.
    accepted = []
    for row in candidates:
        try: accepted.append(audit_macro(row))
        except ValueError: continue
    unique = {item.operations: item for item in accepted}
    return tuple(sorted(unique.values(), key=lambda item: item.macro_hash))[:512]


def manifest(macros: tuple[MacroSchema, ...] = ()) -> dict:
    primitive_rows = [{"name": item.name, "hash": item.semantic_hash} for item in primitives()]
    macro_rows = [{"operations": item.operations, "hash": item.macro_hash, "support": item.support_count} for item in macros]
    return {"primitive_count": len(primitive_rows), "macro_count": len(macro_rows), "task_specific_bodies": 0, "prior_field_hash": digest({"primitives": primitive_rows, "macros": macro_rows})}
