"""Small exact graph response layer; it never adds semantic claims."""

from __future__ import annotations

from ltm.compiler.contracts import CompilationResult


def answer(result: CompilationResult, nodes: tuple, relations: tuple, *, identity: str) -> dict:
    questions = [node for node in result.request_nodes if node.kind.value in {"question", "goal", "instruction"}]
    if not questions:
        persisted = len(result.persistent_nodes)
        text = f"Compiled {len(result.nodes)} Mumbranes and retained {persisted} session Mumbranes."
        return {"disposition": result.disposition, "response_text": text, "authorized_node_ids": (), "relation_ids": ()}
    request_ids = {node.node_id for node in result.request_nodes}
    linked = []
    for relation in result.request_relations:
        targets = [argument.node_id for argument in relation.arguments if argument.node_id not in request_ids]
        if targets:
            linked.extend(targets)
    node_map = {node.node_id: node for node in nodes}
    linked_nodes = [node_map[node_id] for node_id in linked if node_id in node_map]
    if not linked_nodes:
        return {
            "disposition": "clarification_required",
            "response_text": "The request topology compiled, but it did not resolve an exact target in the active Mumbrane field.",
            "authorized_node_ids": (),
            "relation_ids": (),
        }
    statements = [str(node.attr("text", node.node_id)) for node in linked_nodes]
    return {
        "disposition": "candidate",
        "response_text": f"{identity}: " + "; ".join(statements),
        "authorized_node_ids": tuple(node.node_id for node in linked_nodes),
        "relation_ids": tuple(relation.relation_id for relation in relations if any(argument.node_id in linked for argument in relation.arguments)),
    }

