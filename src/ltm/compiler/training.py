"""Topology-first corpus generation and training for the universal head bank."""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from topology_g1.registry import REGISTRY

from .contracts import SourceEnvelope
from .model import MiniLMEncoder, RootAttentionModel, semantic_names


def generate_synthetic(destination: str | Path, *, examples_per_relation: int = 32, seed: int = 9300) -> dict:
    """Write exact text/span/topology pairs generated from the closed G1 bank."""
    random.seed(seed)
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for relation_name, spec in sorted(REGISTRY.items()):
        left_kind = spec.roles[0].allowed_kinds[0].value
        right_kind = spec.roles[1].allowed_kinds[0].value
        for index in range(examples_per_relation):
            left = f"{left_kind}-{relation_name}-{index}-a"
            right = f"{right_kind}-{relation_name}-{index}-b"
            templates = (
                f"{left} {relation_name.replace('_', ' ')} {right}.",
                f"The {left} relation is {relation_name.replace('_', ' ')} the {right}.",
                f"Regarding {left}, it {relation_name.replace('_', ' ')} {right}.",
            )
            text = templates[index % len(templates)]
            left_start = text.index(left)
            right_start = text.index(right)
            nodes = [
                {"kind": left_kind, "start": left_start, "end": left_start + len(left)},
                {"kind": right_kind, "start": right_start, "end": right_start + len(right)},
            ]
            if len(spec.roles) == 3:
                scope = "in this scenario"
                text = f"{scope}, {text}"
                shift = len(scope) + 2
                for node in nodes:
                    node["start"] += shift
                    node["end"] += shift
                nodes.append({"kind": spec.roles[2].allowed_kinds[0].value, "start": 0, "end": len(scope)})
            relation_rows = [{"type": relation_name, "source": 0, "target": 1}]
            if relation_name == "conjoins":
                extra = f"{left_kind}-{relation_name}-{index}-extra"
                text = f"{left} and {extra} jointly imply {right}."
                left_start = text.index(left)
                extra_start = text.index(extra)
                right_start = text.index(right)
                nodes = [
                    {"kind": left_kind, "start": left_start, "end": left_start + len(left)},
                    {"kind": left_kind, "start": extra_start, "end": extra_start + len(extra)},
                    {"kind": right_kind, "start": right_start, "end": right_start + len(right)},
                ]
                relation_rows = [
                    {"type": relation_name, "source": 0, "target": 2},
                    {"type": relation_name, "source": 1, "target": 2},
                ]
            rows.append(
                {
                    "source_id": f"synthetic:{relation_name}:{index}",
                    "text": text,
                    "nodes": nodes,
                    "relations": relation_rows,
                    "contexts": [],
                }
            )
    context_examples = {
        "polarity": ("Not amber is active.", "claim", 4, 19, "negative"),
        "modality": ("Amber may be active.", "claim", 0, 19, "present"),
        "quotation": ('Alice said "amber is active".', "claim", 12, 27, "present"),
        "scope": ("If amber is active, birch follows.", "scope", 0, 18, "present"),
        "time": ("Tomorrow amber activates.", "event", 0, 25, "present"),
        "identity": ("Alice is the operator.", "entity", 0, 5, "present"),
        "persistence": ("Remember that amber is active.", "instruction", 0, 30, "present"),
    }
    for axis, (text, kind, start, end, label) in context_examples.items():
        for index in range(examples_per_relation):
            rows.append({"source_id": f"synthetic:context:{axis}:{index}", "text": text, "nodes": [{"kind": kind, "start": start, "end": min(end, len(text))}], "relations": [], "contexts": [{"node": 0, "axis": axis, "label": label}]})
    for index in range(examples_per_relation):
        text = f"Entity Alice-{index} observed value-{index}; entity Alice-{index} returned."
        first = text.index(f"Alice-{index}")
        second = text.rindex(f"Alice-{index}")
        value = text.index(f"value-{index}")
        rows.append({"source_id": f"synthetic:identity:{index}", "text": text,
                     "nodes": [{"kind": "entity", "start": first, "end": first + len(f"Alice-{index}")},
                               {"kind": "value", "start": value, "end": value + len(f"value-{index}")},
                               {"kind": "entity", "start": second, "end": second + len(f"Alice-{index}")}],
                     "relations": [], "contexts": [], "identities": [[0, 2]]})
    path.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n", encoding="utf-8")
    return {"rows": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "seed": seed}


def _token_index(offsets: tuple[tuple[int, int], ...], position: int, *, end: bool = False) -> int:
    for index, (start, stop) in enumerate(offsets):
        if (start < position <= stop) if end else (start <= position < stop):
            return index
    raise ValueError("TRAINING_SPAN_ALIGNMENT_FAILED")


def train(
    *,
    dataset: str | Path,
    root_program,
    encoder_model: str | Path,
    model_manifest_sha256: str,
    output: str | Path,
    epochs: int = 3,
    learning_rate: float = 3e-4,
    device: str = "cpu",
) -> dict:
    import torch

    random.seed(9300)
    torch.manual_seed(9300)
    encoder = MiniLMEncoder(encoder_model, model_manifest_sha256)
    heads = RootAttentionModel(encoder.dimension, device=device)
    with torch.no_grad():
        for name, vector in root_program.semantic_vectors:
            heads.module.semantic.weight[heads.name_index[name]].copy_(torch.tensor(vector, dtype=torch.float32, device=device))
    heads.module.semantic.weight.requires_grad_(False)
    heads.train()
    optimizer = torch.optim.AdamW(heads.module.parameters(), lr=learning_rate)
    rows = [json.loads(line) for line in Path(dataset).read_text(encoding="utf-8").splitlines() if line.strip()]
    last_loss = 0.0
    component_loss = {"span": 0.0, "relation": 0.0, "role": 0.0, "identity": 0.0, "context": 0.0}
    for _epoch in range(epochs):
        random.shuffle(rows)
        for index, row in enumerate(rows):
            envelope = SourceEnvelope.from_text(
                tenant_id="training",
                reality_id="training",
                source_id=row["source_id"],
                tier="weight",
                text=row["text"],
            )
            encoding = encoder.encode(envelope, root_program)
            vectors = encoding.vectors.to(device)
            losses = []
            gold_nodes = []
            for node in row["nodes"]:
                start = _token_index(encoding.offsets, int(node["start"]))
                end = _token_index(encoding.offsets, int(node["end"]), end=True)
                gold_nodes.append((start, end, node["kind"]))
            by_kind = {kind: {(start, end) for start, end, value in gold_nodes if value == kind} for kind in root_program.node_kinds}
            for kind in root_program.node_kinds:
                logits = heads.pair_logits(vectors, heads._root_vector(root_program, f"node:{kind}"))
                target = torch.zeros_like(logits)
                for start, end in by_kind[kind]:
                    target[start, end] = 1.0
                span_loss = torch.nn.functional.binary_cross_entropy_with_logits(logits, target, pos_weight=torch.tensor(25.0, device=device))
                losses.append(span_loss)
                component_loss["span"] = float(span_loss.detach().cpu().item())
                for start, end in by_kind[kind]:
                    shuffled = heads.pair_logits(vectors.flip(0), heads._root_vector(root_program, f"node:{kind}"))
                    shuffled_start = len(vectors) - 1 - end
                    shuffled_end = len(vectors) - 1 - start
                    margin_loss = torch.relu(torch.tensor(0.20, device=device) - logits[start, end] + shuffled[shuffled_start, shuffled_end])
                    losses.append(margin_loss)
            span_vectors = torch.stack([heads._span_vector(vectors, start, end, heads.pair_logits(vectors, heads._root_vector(root_program, f"node:{kind}"))) for start, end, kind in gold_nodes])
            for relation_type in root_program.relation_types:
                root_vector = heads._root_vector(root_program, f"relation:{relation_type}")
                logits = torch.stack([heads.relation_logit(span_vectors[left], span_vectors[right], root_vector, vectors,
                                                           gold_nodes[left][:2], gold_nodes[right][:2])
                                      for left in range(len(span_vectors)) for right in range(len(span_vectors))]).reshape(len(span_vectors), len(span_vectors))
                target = torch.zeros_like(logits)
                for relation in row["relations"]:
                    if relation["type"] == relation_type:
                        target[int(relation["source"]), int(relation["target"])] = 1.0
                relation_loss = torch.nn.functional.binary_cross_entropy_with_logits(logits, target, pos_weight=torch.tensor(10.0, device=device))
                losses.append(relation_loss)
                component_loss["relation"] = float(relation_loss.detach().cpu().item())
                spec = REGISTRY[relation_type]
                relation_rows = [item for item in row["relations"] if item["type"] == relation_type]
                for role_index, role in enumerate(spec.roles):
                    role_root = heads._root_vector(root_program, f"role:{relation_type}:{role.name}")
                    role_logits = heads.module.role(span_vectors, role_root.expand(len(span_vectors), -1)).squeeze(-1)
                    role_target = torch.zeros_like(role_logits)
                    if role_index < 2:
                        field = "source" if role_index == 0 else "target"
                        for relation in relation_rows:
                            role_target[int(relation[field])] = 1.0
                    else:
                        allowed = {kind.value for kind in role.allowed_kinds}
                        for node_index, (_start, _end, kind) in enumerate(gold_nodes):
                            if kind in allowed:
                                role_target[node_index] = 1.0
                    role_loss = torch.nn.functional.binary_cross_entropy_with_logits(
                        role_logits, role_target, pos_weight=torch.tensor(10.0, device=device))
                    losses.append(role_loss)
                    component_loss["role"] = float(role_loss.detach().cpu().item())
            identity_pairs = [(left, right) for left in range(len(span_vectors)) for right in range(left + 1, len(span_vectors))]
            if identity_pairs:
                identity_logits = torch.stack([
                    (heads.module.identity(span_vectors[left], span_vectors[right]) +
                     heads.module.identity(span_vectors[right], span_vectors[left])).squeeze() / 2
                    for left, right in identity_pairs
                ])
                identity_gold = {tuple(sorted(pair)) for pair in row.get("identities", ())}
                identity_target = torch.tensor([1.0 if pair in identity_gold else 0.0 for pair in identity_pairs], device=device)
                identity_loss = torch.nn.functional.binary_cross_entropy_with_logits(
                    identity_logits, identity_target, pos_weight=torch.tensor(10.0, device=device))
                losses.append(identity_loss)
                component_loss["identity"] = float(identity_loss.detach().cpu().item())
            for context in row.get("contexts", ()):
                start, end, _kind = gold_nodes[int(context["node"])]
                vector = heads._span_vector(vectors, start, end, heads.pair_logits(vectors, heads._root_vector(root_program, f"node:{_kind}")))
                root_vector = heads._root_vector(root_program, f"context:{context['axis']}")
                logits = heads.module.context(torch.cat((vector, root_vector)))
                if context["axis"] == "polarity":
                    target = {"negative": 0, "positive": 1, "unknown": 2}[context["label"]]
                else:
                    target = {"present": 0, "absent": 1, "unknown": 2}[context["label"]]
                context_loss = torch.nn.functional.cross_entropy(logits.unsqueeze(0), torch.tensor([target], device=device))
                losses.append(context_loss)
                component_loss["context"] = float(context_loss.detach().cpu().item())
            loss = torch.stack(losses).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(heads.module.parameters(), 1.0)
            optimizer.step()
            last_loss = float(loss.detach().cpu().item())
    training_manifest = {
        "dataset_sha256": hashlib.sha256(Path(dataset).read_bytes()).hexdigest(),
        "rows": len(rows),
        "epochs": epochs,
        "learning_rate": learning_rate,
        "final_loss": last_loss,
        "component_losses": component_loss,
        "semantic_names": semantic_names(),
    }
    return heads.export(output, encoder.model_manifest_sha256, training_manifest)
