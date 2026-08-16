"""Learned evidence backend with explicit span, edge, role, and identity heads."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from .contracts import (
    EdgeHypothesis,
    IdentityHypothesis,
    RoleHypothesis,
    RootIndex,
    ScoreBreakdown,
    SourceEnvelope,
    SourceGrounding,
    SourceSegment,
    SpanHypothesis,
    TokenEncoding,
    TypedSpanHypothesis,
    digest,
)


def semantic_names() -> tuple[str, ...]:
    from topology_g1.registry import REGISTRY
    from topology_g1.schemas import NodeKind
    contexts = ("polarity", "modality", "quotation", "scope", "time", "identity", "persistence")
    return tuple([f"node:{item.value}" for item in sorted(NodeKind, key=lambda value: value.value)] +
                 [f"relation:{name}" for name in sorted(REGISTRY)] +
                 [f"role:{name}:{role.name}" for name, spec in sorted(REGISTRY.items()) for role in spec.roles] +
                 [f"context:{name}" for name in contexts])


class MiniLMEncoder:
    def __init__(self, model_path: str | Path, model_manifest_sha256: str):
        import torch
        from transformers import AutoModel, AutoTokenizer

        from topology_g211.encoder import assert_model_hashes

        self.torch = torch
        self.path = Path(model_path)
        verified = assert_model_hashes(self.path)
        actual = hashlib.sha256(json.dumps(verified, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if model_manifest_sha256 not in {"", "from-model", actual}:
            raise ValueError("ENCODER_MODEL_MANIFEST_MISMATCH")
        self.tokenizer = AutoTokenizer.from_pretrained(self.path, local_files_only=True)
        self.model = AutoModel.from_pretrained(self.path, local_files_only=True)
        self.model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)
        self.model_manifest_sha256 = actual
        self.dimension = int(self.model.config.hidden_size)

    def encode(self, envelope: SourceEnvelope, root: RootIndex) -> TokenEncoding:
        tokens = self.tokenizer(envelope.text, add_special_tokens=False, return_offsets_mapping=True, truncation=False)
        token_ids = tuple(int(value) for value in tokens["input_ids"])
        offsets = tuple((int(left), int(right)) for left, right in tokens["offset_mapping"])
        if len(token_ids) > root.limits.maximum_source_wordpieces:
            raise ValueError("SOURCE_WORDPIECE_LIMIT_EXCEEDED")
        if not token_ids:
            raise ValueError("SOURCE_EMPTY")
        vectors = self.torch.zeros((len(token_ids), self.dimension), dtype=self.torch.float32)
        counts = self.torch.zeros((len(token_ids), 1), dtype=self.torch.float32)
        width = root.limits.window_wordpieces
        step = width - root.limits.overlap_wordpieces
        windows = 0
        for start in range(0, len(token_ids), step):
            stop = min(len(token_ids), start + width)
            # Transformers 5 removed ``build_inputs_with_special_tokens`` from slow
            # tokenizers. MiniLM/BERT declares explicit CLS/SEP ids, which is the
            # stable model contract we require for offset-preserving windows.
            if self.tokenizer.cls_token_id is None or self.tokenizer.sep_token_id is None:
                raise ValueError("TOKENIZER_SPECIAL_TOKENS_UNAVAILABLE")
            prepared = [self.tokenizer.cls_token_id, *token_ids[start:stop], self.tokenizer.sep_token_id]
            mask = [1, *((0,) * (stop - start)), 1]
            input_ids = self.torch.tensor([prepared], dtype=self.torch.long)
            with self.torch.no_grad():
                hidden = self.model(input_ids=input_ids, attention_mask=self.torch.ones_like(input_ids)).last_hidden_state[0]
            content = hidden[self.torch.tensor([value == 0 for value in mask], dtype=self.torch.bool)]
            if content.shape[0] != stop - start:
                raise ValueError("TOKEN_ALIGNMENT_MISMATCH")
            vectors[start:stop] += content.detach().cpu().float()
            counts[start:stop] += 1
            windows += 1
            if stop == len(token_ids):
                break
        vectors /= counts.clamp_min(1)
        return TokenEncoding(offsets, token_ids, vectors, self.model_manifest_sha256, windows)


class RootAttentionModel:
    """Trainable explicit evidence heads; never reads Transformer attention matrices."""

    revision = "learned-attention/2"
    head_schema = "span-edge-role-identity/3"

    def __init__(self, hidden_size: int, *, device: str = "cpu"):
        import torch
        self.torch = torch
        self.hidden_size = hidden_size
        self.names = semantic_names()
        self.name_index = {name: index for index, name in enumerate(self.names)}
        self.module = self._build_module(hidden_size).to(device)
        self.device = device
        self.checkpoint_sha256 = "unloaded"
        self.loaded_head_schema = self.head_schema

    def _build_module(self, size: int):
        nn = self.torch.nn
        class Heads(nn.Module):
            def __init__(self, count: int):
                super().__init__()
                self.semantic = nn.Embedding(count, size)
                self.query = nn.Linear(size, size, bias=False)
                self.key = nn.Linear(size, size, bias=False)
                self.root_query = nn.Linear(size, size, bias=False)
                self.root_key = nn.Linear(size, size, bias=False)
                self.span = nn.Linear(size * 4, size)
                self.relation = nn.Linear(size * 6 + 2, 1)
                self.role = nn.Bilinear(size, size, 1)
                self.identity = nn.Bilinear(size, size, 1)
                self.context = nn.Linear(size * 2, 3)
        return Heads(len(self.names))

    @property
    def fingerprint(self) -> str:
        return digest((self.revision, self.checkpoint_sha256, self.hidden_size))

    def state_dict(self): return self.module.state_dict()
    def load_state_dict(self, state: dict[str, Any]) -> None: self.module.load_state_dict(state, strict=True)
    def train(self) -> None: self.module.train()
    def eval(self) -> None: self.module.eval()

    def _root_vector(self, root: RootIndex, name: str):
        value = self.torch.tensor(root.vector(name), dtype=self.torch.float32, device=self.device)
        if value.numel() != self.hidden_size:
            raise ValueError("ROOT_VECTOR_DIMENSION_MISMATCH")
        return value

    def pair_logits(self, vectors, root_vector):
        values = vectors.to(self.device)
        query = self.module.query(values) + self.module.root_query(root_vector)
        key = self.module.key(values) + self.module.root_key(root_vector)
        return query @ key.transpose(0, 1) / math.sqrt(self.hidden_size)

    def _span_vector(self, vectors, start: int, end: int, attention):
        rows = vectors[start:end + 1]
        weights = attention[start, start:end + 1].softmax(dim=0).unsqueeze(1)
        return self.module.span(self.torch.cat((rows[0], rows[-1], rows.mean(dim=0), (rows * weights).sum(dim=0))))

    def relation_logit(self, left, right, root_vector, vectors, left_bounds: tuple[int, int], right_bounds: tuple[int, int]):
        """Directed operator evidence with pooled tokens between the spans."""
        left_start, left_end = left_bounds
        right_start, right_end = right_bounds
        between_start, between_end = (left_end, right_start) if left_end <= right_start else (right_end, left_start)
        between = vectors[between_start:between_end]
        pooled = between.mean(dim=0) if between.numel() else self.torch.zeros_like(left)
        distance = abs(right_start - left_end) / max(1, int(vectors.shape[0]))
        direction = 1.0 if left_start <= right_start else -1.0
        features = self.torch.cat((left, right, left - right, left * right, pooled, root_vector,
                                   self.torch.tensor((distance, direction), dtype=self.torch.float32, device=self.device)))
        return self.module.relation(features).squeeze(-1)

    @staticmethod
    def _breakdown(raw: float, root: RootIndex, family: str, backend: str,
                   *, locality: float = 0.0, direction: float = 0.0, compatible: float = 1.0,
                   margin: float | None = None) -> ScoreBreakdown:
        probability = 1 / (1 + math.exp(-max(-60.0, min(60.0, raw))))
        evidence_margin = probability if margin is None else margin
        return ScoreBreakdown(0.0, probability, probability, locality, direction, compatible, 0.0,
                              raw, probability, root.scores.threshold(family),
                              evidence_margin - root.scores.margin(family), backend,
                              "checkpoint-calibration/2")

    def propose_spans(self, envelope: SourceEnvelope, encoding: TokenEncoding, root: RootIndex):
        vectors = encoding.vectors.to(self.device)
        spans: dict[tuple[int, int], SpanHypothesis] = {}
        typed: dict[tuple[str, str], TypedSpanHypothesis] = {}
        per_type = max(1, root.limits.maximum_span_candidates // max(1, len(root.types)))
        for type_spec in root.types:
            logits = self.pair_logits(vectors, self._root_vector(root, f"node:{type_spec.name}"))
            indexes = self.torch.arange(logits.shape[0], device=self.device)
            legal = (indexes[None, :] >= indexes[:, None]) & (indexes[None, :] - indexes[:, None] < root.limits.maximum_span_wordpieces)
            masked = logits.masked_fill(~legal, float("-inf"))
            count = min(per_type + 1, int(legal.sum().item()))
            values, flat = self.torch.topk(masked.flatten(), count)
            floor = float(values[-1].item()) if values.numel() else float("-inf")
            for raw, flat_index in zip(values[:-1].tolist(), flat[:-1].tolist()):
                start, end = divmod(flat_index, logits.shape[1])
                char_start, char_end = encoding.offsets[start][0], encoding.offsets[end][1]
                if char_end <= char_start or not envelope.text[char_start:char_end].strip():
                    continue
                segment = SourceSegment(char_start, char_end, start, end + 1)
                grounding = SourceGrounding(envelope.source_id, envelope.source_sha256, (segment,),
                                            envelope.text[char_start:char_end], envelope.text[char_start:char_end].casefold(),
                                            envelope.text)
                span_id = digest(("span", envelope.source_sha256, grounding))
                vector = self._span_vector(vectors, start, end, logits)
                spans.setdefault((start, end), SpanHypothesis(span_id, grounding,
                                                              tuple(float(value) for value in vector.detach().cpu().tolist())))
                probability = 1 / (1 + math.exp(-max(-60.0, min(60.0, raw))))
                floor_probability = 1 / (1 + math.exp(-max(-60.0, min(60.0, floor))))
                score = self._breakdown(raw, root, "span", self.revision, margin=probability - floor_probability)
                typed[(span_id, type_spec.name)] = TypedSpanHypothesis(digest(("typed", span_id, type_spec.name)),
                                                                       span_id, type_spec.name, score)
        ordered_spans = tuple(sorted(spans.values(), key=lambda item: item.hypothesis_id))
        from dataclasses import replace
        by_span = {item.hypothesis_id: item for item in ordered_spans}
        contextualized = []
        for item in sorted(typed.values(), key=lambda value: value.hypothesis_id):
            vector = self.torch.tensor(by_span[item.span_id].vector, dtype=self.torch.float32,
                                       device=self.device)
            contexts = []
            for axis in root.contexts:
                logits = self.module.context(self.torch.cat((vector, self._root_vector(root, f"context:{axis}"))))
                probabilities = logits.softmax(dim=0)
                values, indexes = self.torch.sort(probabilities, descending=True)
                selected = int(indexes[0].item())
                confidence = float(values[0].item())
                margin = confidence - float(values[1].item())
                labels = ("negative", "positive", "unknown") if axis == "polarity" else ("present", "absent", "unknown")
                if labels[selected] != "unknown" and confidence >= root.scores.threshold("context") and margin >= root.scores.margin("context"):
                    contexts.append((axis, labels[selected], confidence))
            contextualized.append(replace(item, contexts=tuple(contexts)))
        ordered_typed = tuple(contextualized)
        return ordered_spans[:root.limits.maximum_span_candidates], ordered_typed

    def propose_relations(self, spans, typed, root: RootIndex, encoding: TokenEncoding | None = None):
        if len(spans) < 2:
            return ()
        span_index = {item.hypothesis_id: index for index, item in enumerate(spans)}
        types: dict[str, set[str]] = {}
        for item in typed:
            types.setdefault(item.span_id, set()).add(item.type_name)
        vectors = self.torch.tensor([item.vector for item in spans], dtype=self.torch.float32, device=self.device)
        token_vectors = encoding.vectors.to(self.device) if encoding is not None and getattr(encoding.vectors, "numel", lambda: 0)() else None
        output = []
        for operator in root.operators:
            root_vector = self._root_vector(root, f"relation:{operator.name}")
            logits = self.pair_logits(vectors, root_vector) if self.loaded_head_schema == "span-edge-role-identity/2" else None
            candidates = []
            for left in spans:
                if not any(root.is_type_compatible(name, operator.roles[0].allowed_types)
                           for name in types.get(left.hypothesis_id, set())):
                    continue
                for right in spans:
                    if left is right or not any(root.is_type_compatible(name, operator.roles[1].allowed_types)
                                                for name in types.get(right.hypothesis_id, set())):
                        continue
                    if logits is not None or token_vectors is None:
                        raw = float(logits[span_index[left.hypothesis_id], span_index[right.hypothesis_id]].item())
                    else:
                        left_bounds = (left.grounding.segments[0].token_start, left.grounding.segments[-1].token_end)
                        right_bounds = (right.grounding.segments[0].token_start, right.grounding.segments[-1].token_end)
                        raw = float(self.relation_logit(vectors[span_index[left.hypothesis_id]], vectors[span_index[right.hypothesis_id]],
                                                        root_vector, token_vectors, left_bounds, right_bounds).item())
                    candidates.append((raw, left, right))
            candidates.sort(key=lambda item: (-item[0], item[1].hypothesis_id, item[2].hypothesis_id))
            floor = candidates[min(len(candidates) - 1, root.limits.maximum_pair_candidates)] [0] if candidates else -60.0
            floor_probability = 1 / (1 + math.exp(-max(-60.0, min(60.0, floor))))
            for raw, left, right in candidates[:root.limits.maximum_pair_candidates]:
                probability = 1 / (1 + math.exp(-max(-60.0, min(60.0, raw))))
                distance = abs(left.grounding.segments[0].char_start - right.grounding.segments[0].char_start)
                score = self._breakdown(raw, root, "relation", self.revision, locality=1 / (1 + distance),
                                        direction=1.0, margin=probability - floor_probability)
                output.append(EdgeHypothesis(digest(("edge", operator.name, left.hypothesis_id, right.hypothesis_id)),
                                             operator.name, left.hypothesis_id, right.hypothesis_id, score))
        selected = sorted(output, key=lambda item: (-item.score.calibrated, item.hypothesis_id))[:root.limits.maximum_pair_candidates]
        return tuple(sorted(selected, key=lambda item: item.hypothesis_id))

    def propose_roles(self, edges, spans, typed, root: RootIndex):
        by_span = {item.hypothesis_id: item for item in spans}
        typed_by_span: dict[str, set[str]] = {}
        for item in typed:
            typed_by_span.setdefault(item.span_id, set()).add(item.type_name)
        output = []
        for edge in edges:
            operator = root.operator(edge.operator)
            for role in operator.roles:
                root_vector = self._root_vector(root, f"role:{operator.name}:{role.name}")
                for span_id, span in by_span.items():
                    if not any(root.is_type_compatible(name, role.allowed_types)
                               for name in typed_by_span.get(span_id, set())):
                        continue
                    vector = self.torch.tensor(span.vector, dtype=self.torch.float32, device=self.device)
                    raw = float(self.module.role(vector, root_vector).item())
                    output.append(RoleHypothesis(digest(("role", edge.hypothesis_id, role.name, span_id)),
                                                 edge.hypothesis_id, span_id, role.name,
                                                 self._breakdown(raw, root, "role", self.revision)))
        selected = sorted(output, key=lambda item: (-item.score.calibrated, item.hypothesis_id))[:root.limits.maximum_role_candidates]
        return tuple(sorted(selected, key=lambda item: item.hypothesis_id))

    def propose_identity(self, spans, typed, root: RootIndex):
        output = []
        for index, left in enumerate(spans):
            left_vector = self.torch.tensor(left.vector, dtype=self.torch.float32, device=self.device)
            for right in spans[index + 1:]:
                right_vector = self.torch.tensor(right.vector, dtype=self.torch.float32, device=self.device)
                raw = float(((self.module.identity(left_vector, right_vector) +
                              self.module.identity(right_vector, left_vector)) / 2).item())
                output.append(IdentityHypothesis(digest(("identity", left.hypothesis_id, right.hypothesis_id)),
                                                 left.hypothesis_id, right.hypothesis_id,
                                                 self._breakdown(raw, root, "identity", self.revision)))
        selected = sorted(output, key=lambda item: (-item.score.calibrated, item.hypothesis_id))[:root.limits.maximum_pair_candidates]
        return tuple(sorted(selected, key=lambda item: item.hypothesis_id))

    @classmethod
    def load(cls, checkpoint: str | Path, hidden_size: int, *, device: str = "cpu"):
        path = Path(checkpoint)
        manifest_path = path / "manifest.json" if path.is_dir() else path
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("revision") != cls.revision or manifest.get("head_schema") not in {"span-edge-role-identity/2", cls.head_schema}:
            raise ValueError("COMPILER_CHECKPOINT_SCHEMA_MISMATCH")
        model = cls(hidden_size, device=device)
        weights = manifest_path.parent / manifest.get("weights", "heads.pt")
        if hashlib.sha256(weights.read_bytes()).hexdigest() != manifest.get("checkpoint_sha256"):
            raise ValueError("COMPILER_CHECKPOINT_HASH_MISMATCH")
        state = model.torch.load(weights, map_location=device, weights_only=True)
        declared = manifest.get("semantic_vectors", {})
        if set(declared) != set(model.names):
            raise ValueError("COMPILER_SEMANTIC_INVENTORY_MISMATCH")
        declared_tensor = model.torch.tensor([declared[name] for name in model.names], dtype=model.torch.float32,
                                             device=state["semantic.weight"].device)
        if not model.torch.equal(declared_tensor, state["semantic.weight"]):
            raise ValueError("COMPILER_SEMANTIC_VECTOR_MISMATCH")
        model.module.load_state_dict(state, strict=manifest.get("head_schema") == cls.head_schema)
        model.loaded_head_schema = str(manifest.get("head_schema"))
        model.checkpoint_sha256 = str(manifest["checkpoint_sha256"])
        model.eval()
        return model

    def export(self, destination: str | Path, model_manifest_sha256: str, training_manifest: dict[str, Any]):
        path = Path(destination)
        path.mkdir(parents=True, exist_ok=True)
        weights = path / "heads.pt"
        self.torch.save(self.state_dict(), weights)
        checkpoint_sha256 = hashlib.sha256(weights.read_bytes()).hexdigest()
        vectors = {name: tuple(float(value) for value in self.module.semantic.weight[index].detach().cpu().tolist())
                   for name, index in self.name_index.items()}
        manifest = {"revision": self.revision, "head_schema": self.head_schema,
                    "weights": weights.name, "checkpoint_sha256": checkpoint_sha256,
                    "model_manifest_sha256": model_manifest_sha256,
                    "semantic_vectors": vectors, "training": training_manifest}
        (path / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        return manifest


class LearnedAttentionBackend:
    def __init__(self, encoder_model: str | Path, checkpoint: str | Path, model_manifest_sha256: str,
                 *, device: str = "cpu"):
        self.encoder = MiniLMEncoder(encoder_model, model_manifest_sha256)
        self.heads = RootAttentionModel.load(checkpoint, self.encoder.dimension, device=device)

    @property
    def fingerprint(self) -> str:
        return digest(("learned-backend/2", self.encoder.model_manifest_sha256, self.heads.fingerprint))

    def encode(self, source, root):
        self._last_encoding = self.encoder.encode(source, root)
        return self._last_encoding
    def score_spans(self, source, encoding, root): return self.heads.propose_spans(source, encoding, root)
    def score_relations(self, spans, typed, root): return self.heads.propose_relations(spans, typed, root, getattr(self, "_last_encoding", None))
    def score_roles(self, edges, spans, typed, root): return self.heads.propose_roles(edges, spans, typed, root)
    def score_identity(self, spans, typed, root): return self.heads.propose_identity(spans, typed, root)
