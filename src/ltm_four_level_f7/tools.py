"""The closed six-tool deterministic implementation bank."""

from __future__ import annotations

import ast
from decimal import Decimal, Context, localcontext
import os
from pathlib import Path
from typing import Any

from .contracts import sha_bytes
from .paths import confined, file_manifest, relative_name


def _text(path: Path, limit: int) -> tuple[bytes, str]:
    data = path.read_bytes()
    if len(data) > limit:
        raise ValueError("FILE_LIMIT_EXCEEDED")
    try:
        return data, data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("UTF8_REQUIRED") from exc


def _decimal(expression: str, limits: dict) -> tuple[str, dict]:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("CALCULATION_INVALID") from exc
    nodes = list(ast.walk(tree))
    allowed = (ast.Expression, ast.Constant, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.UAdd, ast.USub, ast.Load)
    if len(nodes) > limits["maximum_calculation_nodes"] or any(not isinstance(node, allowed) for node in nodes):
        raise ValueError("CALCULATION_FORBIDDEN")
    context = Context(prec=limits["maximum_decimal_digits"])

    def evaluate(node):
        if isinstance(node, ast.Expression): return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool): return Decimal(str(node.value))
        if isinstance(node, ast.UnaryOp): return evaluate(node.operand) if isinstance(node.op, ast.UAdd) else -evaluate(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Add): return left + right
            if isinstance(node.op, ast.Sub): return left - right
            if isinstance(node.op, ast.Mult): return left * right
            if right == 0: raise ValueError("DIVISION_BY_ZERO")
            return left / right
        raise ValueError("CALCULATION_FORBIDDEN")

    with localcontext(context): value = evaluate(tree)
    if not value.is_finite(): raise ValueError("CALCULATION_NONFINITE")
    return format(value.normalize(), "f"), {"nodes": len(nodes), "precision": context.prec}


def preview(root: Path, tool: str, args: dict, limits: dict, prefixes: list[str]) -> dict:
    if tool == "calc.decimal":
        result, usage = _decimal(args["expression"], limits)
        return {"resolved_target": None, "input_manifest": {"expression": args["expression"]}, "expected_effect": {"result": result}, "resource_usage": usage}
    create = tool == "fs.create_text"
    path = confined(root, args["path"], limits, prefixes, create=create)
    manifest = file_manifest(path)
    if tool == "fs.list" and manifest.get("kind") != "directory": raise ValueError("DIRECTORY_REQUIRED")
    if tool in {"fs.read_text", "fs.patch_exact"} and manifest.get("kind") != "file": raise ValueError("FILE_REQUIRED")
    if tool == "fs.search_text" and manifest.get("kind") not in {"file", "directory"}: raise ValueError("SEARCH_TARGET_INVALID")
    effect: dict[str, Any] = {}
    if tool == "fs.create_text":
        if manifest["exists"]: raise ValueError("CREATE_TARGET_EXISTS")
        data = args["content"].encode()
        if len(data) > limits["maximum_write_bytes"]: raise ValueError("WRITE_LIMIT_EXCEEDED")
        effect = {"required_absence": True, "result_hash": sha_bytes(data), "bytes": len(data), "content": args["content"]}
    elif tool == "fs.patch_exact":
        data, text = _text(path, limits["maximum_write_bytes"]); count = text.count(args["old_text"])
        if count != 1: raise ValueError("PATCH_EXACTLY_ONE_REQUIRED")
        result = text.replace(args["old_text"], args["new_text"], 1); encoded = result.encode()
        if len(encoded) > limits["maximum_write_bytes"]: raise ValueError("WRITE_LIMIT_EXCEEDED")
        effect = {"old_occurrences": count, "result_hash": sha_bytes(encoded), "bytes": len(encoded), "old_text": args["old_text"], "new_text": args["new_text"]}
    return {"resolved_target": relative_name(root, path), "input_manifest": manifest, "expected_effect": effect, "resource_usage": {}}


def execute(root: Path, tool: str, args: dict, limits: dict, prefixes: list[str], pre: dict) -> dict:
    if tool == "calc.decimal":
        result, usage = _decimal(args["expression"], limits); return {"output": result, "resource_usage": usage, "file_hash_before": None, "file_hash_after": None}
    create = tool == "fs.create_text"; path = confined(root, args["path"], limits, prefixes, create=create)
    if file_manifest(path) != pre["input_manifest"]: raise ValueError("ACTION_STALE")
    before = pre["input_manifest"].get("sha256")
    if tool == "fs.list":
        rows = []
        for child in sorted(path.iterdir(), key=lambda item: item.name):
            if child.is_symlink(): continue
            rows.append({"name": child.name, "type": "directory" if child.is_dir() else "file", "size": child.stat().st_size})
            if len(rows) > limits["maximum_list_entries"]: raise ValueError("LIST_LIMIT_EXCEEDED")
        return {"output": rows, "resource_usage": {"entries": len(rows)}, "file_hash_before": None, "file_hash_after": None}
    if tool == "fs.read_text":
        maximum = int(args.get("maximum_bytes", limits["maximum_read_bytes"])); offset = int(args.get("offset", 0))
        if offset < 0 or maximum < 1 or maximum > limits["maximum_read_bytes"]: raise ValueError("READ_LIMIT_EXCEEDED")
        data, _ = _text(path, limits["maximum_read_bytes"]); chunk = data[offset:offset + maximum]
        try: output = chunk.decode("utf-8")
        except UnicodeDecodeError as exc: raise ValueError("UTF8_BOUNDARY_INVALID") from exc
        return {"output": output, "resource_usage": {"bytes": len(chunk)}, "file_hash_before": before, "file_hash_after": before}
    if tool == "fs.search_text":
        suffixes = tuple(args.get("suffixes", ())); query = args["query"]
        if not query or any(not isinstance(item, str) or not item.startswith(".") for item in suffixes): raise ValueError("SEARCH_ARGUMENT_INVALID")
        candidates = [path] if path.is_file() else [item for item in sorted(path.rglob("*")) if item.is_file() and not item.is_symlink()]
        matches = []; scanned = 0; files = 0
        for item in candidates:
            if any(part.startswith(".env") or part in {".git", ".cache"} for part in item.relative_to(root).parts): continue
            if suffixes and item.suffix not in suffixes: continue
            files += 1
            if files > limits["maximum_search_files"]: raise ValueError("SEARCH_FILE_LIMIT_EXCEEDED")
            data, text = _text(item, limits["maximum_search_bytes"]); scanned += len(data)
            if scanned > limits["maximum_search_bytes"]: raise ValueError("SEARCH_BYTE_LIMIT_EXCEEDED")
            for number, line in enumerate(text.splitlines(), 1):
                if query in line:
                    matches.append({"path": relative_name(root, item), "line": number, "text": line[:512]})
                    if len(matches) > limits["maximum_matches"]: raise ValueError("SEARCH_MATCH_LIMIT_EXCEEDED")
        return {"output": matches, "resource_usage": {"files": files, "bytes": scanned, "matches": len(matches)}, "file_hash_before": before, "file_hash_after": before}
    if tool == "fs.create_text": new_data = args["content"].encode()
    else:
        _, text = _text(path, limits["maximum_write_bytes"]); new_data = text.replace(args["old_text"], args["new_text"], 1).encode()
    if sha_bytes(new_data) != pre["expected_effect"]["result_hash"]: raise ValueError("PREVIEW_RESULT_MISMATCH")
    temporary = path.with_name(path.name + ".f7-stage")
    with temporary.open("xb") as stream:
        stream.write(new_data); stream.flush(); os.fsync(stream.fileno())
    temporary.replace(path)
    after = sha_bytes(path.read_bytes())
    return {"output": {"path": relative_name(root, path), "sha256": after, "bytes": len(new_data)}, "resource_usage": {"bytes": len(new_data)}, "file_hash_before": before, "file_hash_after": after}
