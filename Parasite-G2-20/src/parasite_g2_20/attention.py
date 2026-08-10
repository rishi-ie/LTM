from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class AttentionState:
    source_id: str
    offsets: tuple[tuple[int, int], ...]
    token_states: tuple[tuple[float, ...], ...]
    paragraph_state: tuple[float, ...]
    state_hash: str
    forwards: int


class SharedAttention:
    """One shared MiniLM pass; all proposal heads consume this state."""

    def __init__(self, repository_root: Path):
        from topology_g211.encoder import OnePassMiniLM, assert_model_hashes

        model = repository_root / ".models" / "all-MiniLM-L6-v2"
        self.encoder = OnePassMiniLM(model)
        self.model_hashes = assert_model_hashes(model)
        self.parameter_count = sum(p.numel() for p in self.encoder.model.parameters())
        self.head_parameter_count = 0

    def encode(self, source_id: str, text: str) -> AttentionState:
        """Run exactly one forward pass and retain token/character alignment.

        ``topology_g211`` predates the 512-wordpiece boundary and hard-codes
        128 tokens.  G2.20 owns this boundary, so it calls the same pinned
        model directly with the registered 512-token limit while preserving
        the one-forward invariant.
        """
        import torch

        self.encoder.forward_calls = 0
        tokens = self.encoder.tokenizer(
            [text], padding=True, truncation=True, max_length=512,
            return_offsets_mapping=True, return_tensors="pt",
        )
        offsets = tuple(tuple(int(v) for v in pair) for pair in tokens.pop("offset_mapping")[0].tolist())
        input_ids = tokens["input_ids"]
        attention_mask = tokens["attention_mask"]
        extra = {key: value for key, value in tokens.items() if key not in {"input_ids", "attention_mask"}}
        with torch.no_grad():
            states = self.encoder(input_ids, attention_mask, **extra)[0]
        mask = attention_mask[0].bool().tolist()
        valid_offsets = tuple(offsets[i] for i, keep in enumerate(mask) if keep)
        valid_states = tuple(tuple(float(v) for v in row) for row, keep in zip(states.tolist(), mask) if keep)
        dimension = len(valid_states[0]) if valid_states else 0
        paragraph = tuple(sum(row[i] for row in valid_states) / len(valid_states) for i in range(dimension)) if valid_states else ()
        payload = repr((source_id, valid_offsets, valid_states, paragraph)).encode()
        return AttentionState(source_id, valid_offsets, valid_states, paragraph, hashlib.sha256(payload).hexdigest(), self.encoder.forward_calls)

    def encode_batch(self, rows: list[tuple[str, str]], batch_size: int = 32) -> list[AttentionState]:
        """Encode independent paragraphs in bounded batches.

        A batch is still one model forward for each paragraph in the batch;
        batching only amortizes tokenizer/model setup and does not share
        paragraph state or permit cross-example attention.
        """
        import torch

        results: list[AttentionState] = []
        for offset in range(0, len(rows), batch_size):
            chunk = rows[offset:offset + batch_size]
            tokens = self.encoder.tokenizer([text for _, text in chunk], padding=True, truncation=True, max_length=512, return_offsets_mapping=True, return_tensors="pt")
            mappings = tokens.pop("offset_mapping").tolist()
            input_ids = tokens["input_ids"]
            attention_mask = tokens["attention_mask"]
            extra = {key: value for key, value in tokens.items() if key not in {"input_ids", "attention_mask"}}
            with torch.no_grad():
                states = self.encoder(input_ids, attention_mask, **extra)
            for row_index, (source_id, _) in enumerate(chunk):
                mask = attention_mask[row_index].bool().tolist()
                offsets = tuple(tuple(int(v) for v in pair) for pair, keep in zip(mappings[row_index], mask) if keep)
                valid = tuple(tuple(float(v) for v in row) for row, keep in zip(states[row_index].tolist(), mask) if keep)
                dimension = len(valid[0]) if valid else 0
                paragraph = tuple(sum(row[i] for row in valid) / len(valid) for i in range(dimension)) if valid else ()
                payload = repr((source_id, offsets, valid, paragraph)).encode()
                results.append(AttentionState(source_id, offsets, valid, paragraph, hashlib.sha256(payload).hexdigest(), 1))
        return results

    @staticmethod
    def sentence_vector(state: AttentionState, start: int, end: int) -> tuple[float, ...]:
        vectors = [vector for (offset, vector) in zip(state.offsets, state.token_states) if offset[1] > start and offset[0] < end and offset != (0, 0)]
        if not vectors:
            return state.paragraph_state
        return tuple(sum(row[index] for row in vectors) / len(vectors) for index in range(len(vectors[0])))


def shuffled(state: AttentionState) -> AttentionState:
    # A causal ablation must break token-to-offset alignment, not merely
    # reverse a list whose mean would be unchanged.  Alternating signs is a
    # deterministic corruption used only by the E control.
    tokens = tuple(tuple(value if index % 2 == 0 else -value for index, value in enumerate(row)) for row in reversed(state.token_states))
    dimension = len(tokens[0]) if tokens else 0
    # Remove the paragraph summary as well; this is intentionally a broken
    # representation control, never used by the authoritative track.
    paragraph = tuple(0.0 for _ in range(dimension)) if tokens else ()
    payload = repr((state.source_id, state.offsets, tokens, paragraph)).encode()
    return AttentionState(state.source_id, state.offsets, tokens, paragraph, hashlib.sha256(payload).hexdigest(), state.forwards)
