"""Deterministic exact decoding over the recorded candidate universe."""

from __future__ import annotations

from collections import defaultdict

from .contracts import CandidateIR, DecodedTopology, RootIndex, digest


class _LimitReached(Exception):
    pass


class BoundedExactDecoder:
    revision = "bounded-exact/1"

    def decode(self, candidates: CandidateIR, root: RootIndex) -> DecodedTopology:
        # v3 treats confidence as an activation decision, not a candidate-existence gate.
        eligible = (lambda item: True) if root.revision == "root-attention/3" else (lambda item: item.score.passes)
        typed = {item.hypothesis_id: item for item in candidates.typed_spans if eligible(item)}
        edges = {item.hypothesis_id: item for item in candidates.edges if eligible(item)}
        identities = {item.hypothesis_id: item for item in candidates.identities if eligible(item)}
        roles = {item.hypothesis_id: item for item in candidates.roles if eligible(item)}

        variables = []
        for family, rows in (("typed", typed), ("edge", edges), ("role", roles), ("identity", identities)):
            for identity, item in rows.items():
                gain = item.score.calibrated - item.score.threshold
                if family == "edge":
                    gain -= root.scores.penalty("weak_relation") * (1 - item.score.calibrated)
                elif family == "identity":
                    gain -= root.scores.penalty("duplicate") * (1 - item.score.calibrated)
                variables.append((family, identity, gain))
        family_order = {"typed": 0, "edge": 1, "role": 2, "identity": 3}
        variables.sort(key=lambda item: (family_order[item[0]], -item[2], item[1]))
        suffix = [0.0] * (len(variables) + 1)
        for index in range(len(variables) - 1, -1, -1):
            suffix[index] = suffix[index + 1] + max(0.0, variables[index][2])

        selected: dict[str, set[str]] = {"typed": set(), "edge": set(), "role": set(), "identity": set()}
        best: tuple[float, tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]] | None = None
        visited = 0

        def type_by_span() -> dict[str, set[str]]:
            result: dict[str, set[str]] = defaultdict(set)
            for identity in selected["typed"]:
                item = typed[identity]
                result[item.span_id].add(item.type_name)
            return result

        def partial_valid(family: str, identity: str) -> bool:
            current_types = type_by_span()
            if family == "typed":
                item = typed[identity]
                existing = set(current_types[item.span_id])
                existing.discard(item.type_name)
                if existing:
                    return False
                for group in root.constraints.mutually_exclusive_types:
                    if item.type_name in group and existing.intersection(group):
                        return False
                return True
            if family == "edge":
                edge = edges[identity]
                operator = root.operator(edge.operator)
                left = current_types.get(edge.source_span_id, set())
                right = current_types.get(edge.target_span_id, set())
                if not any(root.is_type_compatible(name, operator.roles[0].allowed_types) for name in left) or not any(
                    root.is_type_compatible(name, operator.roles[1].allowed_types) for name in right
                ):
                    return False
                containment = [item for item in root.constraints.containment if item[0] == edge.operator]
                if containment and not any(child in left and parent in right
                                           for _operator, parent, child in containment):
                    return False
                for group in root.constraints.mutually_exclusive_operators:
                    if edge.operator not in group:
                        continue
                    endpoints = {edge.source_span_id, edge.target_span_id}
                    for selected_id in selected["edge"]:
                        if selected_id == identity:
                            continue
                        other = edges[selected_id]
                        if other.operator in group and endpoints == {other.source_span_id, other.target_span_id}:
                            return False
                return True
            if family == "role":
                role = roles[identity]
                if role.operator_hypothesis_id not in selected["edge"]:
                    return False
                operator = root.operator(edges[role.operator_hypothesis_id].operator)
                spec = next((item for item in operator.roles if item.name == role.role), None)
                return spec is not None and any(root.is_type_compatible(name, spec.allowed_types)
                                                for name in current_types.get(role.span_id, set()))
            item = identities[identity]
            left_types = current_types.get(item.left_span_id, set())
            right_types = current_types.get(item.right_span_id, set())
            return bool(left_types and right_types and all(a == b for a in left_types for b in right_types))

        def has_cycle(operator_name: str) -> bool:
            graph: dict[str, set[str]] = defaultdict(set)
            for identity in selected["edge"]:
                edge = edges[identity]
                if edge.operator == operator_name:
                    graph[edge.source_span_id].add(edge.target_span_id)
            visiting: set[str] = set()
            done: set[str] = set()
            def visit(node: str) -> bool:
                if node in visiting:
                    return True
                if node in done:
                    return False
                visiting.add(node)
                if any(visit(child) for child in graph[node]):
                    return True
                visiting.remove(node)
                done.add(node)
                return False
            return any(visit(node) for node in tuple(graph))

        def final_valid() -> bool:
            current_types = type_by_span()
            for operator in root.operators:
                if operator.acyclic and has_cycle(operator.name):
                    return False
            role_bindings: dict[tuple[str, str], set[str]] = defaultdict(set)
            for identity in selected["role"]:
                role = roles[identity]
                role_bindings[(role.operator_hypothesis_id, role.role)].add(role.span_id)
            signatures = set()
            for edge_id in selected["edge"]:
                edge = edges[edge_id]
                operator = root.operator(edge.operator)
                for spec in operator.roles:
                    count = len(role_bindings[(edge_id, spec.name)])
                    if not spec.minimum <= count <= spec.maximum:
                        return False
                signature = (edge.operator, tuple((spec.name, tuple(sorted(role_bindings[(edge_id, spec.name)])))
                                                   for spec in operator.roles))
                if signature in signatures:
                    return False
                signatures.add(signature)
            selected_operators: dict[str, set[str]] = defaultdict(set)
            for (edge_id, _role), span_ids in role_bindings.items():
                for span_id in span_ids:
                    selected_operators[span_id].add(edges[edge_id].operator)
            for type_name, operator_name in root.constraints.required_operators:
                for span_id, names in current_types.items():
                    if type_name in names and operator_name not in selected_operators[span_id]:
                        return False
            parents = {span_id: span_id for span_id in current_types}
            def find(value):
                while parents[value] != value:
                    parents[value] = parents[parents[value]]
                    value = parents[value]
                return value
            for identity in selected["identity"]:
                item = identities[identity]
                left, right = find(item.left_span_id), find(item.right_span_id)
                if left != right:
                    smaller, larger = sorted((left, right))
                    parents[larger] = smaller
            sizes: dict[str, int] = defaultdict(int)
            for span_id in parents:
                sizes[find(span_id)] += 1
            if any(size > root.limits.maximum_identity_group for size in sizes.values()):
                return False
            for edge_id in selected["edge"]:
                operator = root.operator(edges[edge_id].operator)
                bound_groups = []
                for spec in operator.roles:
                    groups = {find(span_id) for span_id in role_bindings[(edge_id, spec.name)]}
                    if not spec.minimum <= len(groups) <= spec.maximum:
                        return False
                    bound_groups.append(groups)
                if any(left.intersection(right) for index, left in enumerate(bound_groups)
                       for right in bound_groups[index + 1:]):
                    return False
            normalized = {item.hypothesis_id: item.grounding.normalized_text for item in candidates.spans}
            for type_spec in root.types:
                if "normalized_text" not in type_spec.unique_by:
                    continue
                seen = {}
                for span_id, names in current_types.items():
                    if type_spec.name not in names:
                        continue
                    key = normalized[span_id]
                    if key in seen and find(seen[key]) != find(span_id):
                        return False
                    seen[key] = span_id
            return True

        def visit(index: int, score: float) -> None:
            nonlocal visited, best
            visited += 1
            if visited > root.limits.maximum_decoder_states:
                raise _LimitReached
            if best is not None and score + suffix[index] < best[0]:
                return
            if index == len(variables):
                if not final_valid():
                    return
                candidate = (score, tuple(sorted(selected["typed"])), tuple(sorted(selected["edge"])),
                             tuple(sorted(selected["role"])), tuple(sorted(selected["identity"])))
                if best is None or candidate > best:
                    best = candidate
                return
            family, identity, gain = variables[index]
            selected[family].add(identity)
            if partial_valid(family, identity):
                visit(index + 1, score + gain)
            selected[family].remove(identity)
            visit(index + 1, score)

        complete = True
        try:
            visit(0, 0.0)
        except _LimitReached:
            complete = False
        if not complete:
            values = best or (0.0, (), (), (), ())
            return DecodedTopology(values[1], values[2], values[3], values[4], values[0], visited, False,
                                   ("DECODER_STATE_LIMIT_EXCEEDED",))
        values = best or (0.0, (), (), (), ())
        return DecodedTopology(values[1], values[2], values[3], values[4], values[0], visited, True,
                               () if best is not None else ("NO_ROOT_VALID_GRAPH",))

    @property
    def fingerprint(self) -> str:
        return digest((self.revision, "branch-and-bound", "canonical-ties"))
