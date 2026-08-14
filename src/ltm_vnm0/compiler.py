"""Frozen MiniLM encoder and small directional attention-pooling heads."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional


class FrozenEncoder:
    def __init__(self, model_path: Path):
        from transformers import AutoModel, AutoTokenizer

        self.path = model_path
        self.tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
        self.model = AutoModel.from_pretrained(model_path, local_files_only=True)
        self.model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)
        self.dimension = int(self.model.config.hidden_size)
        files = sorted(path for path in model_path.rglob("*") if path.is_file())
        payload = tuple((str(path.relative_to(model_path)), hashlib.sha256(path.read_bytes()).hexdigest()) for path in files)
        self.manifest_sha256 = hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()

    def encode(self, texts: list[str], batch_size: int = 128) -> tuple[torch.Tensor, torch.Tensor]:
        rows: list[torch.Tensor] = []
        masks: list[torch.Tensor] = []
        for start in range(0, len(texts), batch_size):
            batch = self.tokenizer(
                texts[start:start + batch_size], padding=True, truncation=True,
                max_length=64, return_tensors="pt",
            )
            with torch.no_grad():
                hidden = self.model(input_ids=batch["input_ids"], attention_mask=batch["attention_mask"]).last_hidden_state
            rows.extend(item.cpu() for item in hidden)
            masks.extend(item.bool().cpu() for item in batch["attention_mask"])
        width = max(item.shape[0] for item in rows)
        output = torch.zeros((len(rows), width, self.dimension), dtype=torch.float32)
        mask = torch.zeros((len(rows), width), dtype=torch.bool)
        for index, (row, row_mask) in enumerate(zip(rows, masks, strict=True)):
            output[index, :len(row)] = row
            mask[index, :len(row_mask)] = row_mask
        return output, mask


class DirectionalSlotCompiler(nn.Module):
    def __init__(self, dimension: int = 384, slots: int = 4) -> None:
        super().__init__()
        scale = dimension ** -0.5
        self.inbound_queries = nn.Parameter(torch.randn(slots, dimension) * scale)
        self.outbound_queries = nn.Parameter(torch.randn(slots, dimension) * scale)
        self.inbound_projection = nn.Linear(dimension, dimension, bias=False)
        self.outbound_projection = nn.Linear(dimension, dimension, bias=False)
        self.content_projection = nn.Linear(dimension, dimension, bias=False)
        self.confidence = nn.Linear(dimension, 1)
        self.dimension = dimension
        self.slots = slots

    @staticmethod
    def _pool(hidden: torch.Tensor, mask: torch.Tensor, queries: torch.Tensor) -> torch.Tensor:
        logits = torch.einsum("btd,sd->bst", hidden, queries) / hidden.shape[-1] ** .5
        logits = logits.masked_fill(~mask[:, None, :], -1e4)
        return torch.einsum("bst,btd->bsd", logits.softmax(dim=-1), hidden)

    def forward(self, hidden: torch.Tensor, mask: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        inbound = functional.normalize(self.inbound_projection(self._pool(hidden, mask, self.inbound_queries)), dim=-1)
        outbound = functional.normalize(self.outbound_projection(self._pool(hidden, mask, self.outbound_queries)), dim=-1)
        weights = mask.float(); mean = (hidden * weights[..., None]).sum(dim=1) / weights.sum(dim=1, keepdim=True).clamp_min(1)
        content = functional.normalize(self.content_projection(mean), dim=-1)
        confidence = self.confidence(mean).sigmoid().squeeze(-1)
        return content, inbound, outbound, confidence


def slot_scores(left: torch.Tensor, right: torch.Tensor) -> torch.Tensor:
    return torch.einsum("bsd,ctd->bcst", left, right).flatten(2).amax(dim=-1)


def diversity_loss(values: torch.Tensor) -> torch.Tensor:
    matrix = torch.einsum("bsd,btd->bst", values, values)
    identity = torch.eye(matrix.shape[-1], device=matrix.device)[None]
    return ((matrix - identity) ** 2).mean()


def train_compiler(
    encoder: FrozenEncoder,
    records: tuple[dict[str, str], ...],
    settings: dict[str, float | int],
    seed: int,
) -> tuple[DirectionalSlotCompiler, list[float]]:
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    unique = sorted({row[key] for row in records for key in ("left", "right", "prompt")})
    hidden, mask = encoder.encode(unique)
    index = {text: position for position, text in enumerate(unique)}
    triples = np.asarray([[index[row["left"]], index[row["right"]], index[row["prompt"]]] for row in records])
    model = DirectionalSlotCompiler(encoder.dimension, int(settings["slots"]))
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=float(settings["learning_rate"]), weight_decay=float(settings["weight_decay"])
    )
    rng = np.random.default_rng(seed)
    losses: list[float] = []
    batch_size = int(settings["batch_size"])
    temperature = float(settings["temperature"])
    for _ in range(int(settings["steps"])):
        selected = rng.choice(len(triples), size=min(batch_size, len(triples)), replace=False)
        left_i, right_i, prompt_i = (torch.from_numpy(triples[selected, column]) for column in range(3))
        _, left_k, left_v, left_c = model(hidden[left_i], mask[left_i])
        _, right_k, right_v, right_c = model(hidden[right_i], mask[right_i])
        _, prompt_k, prompt_v, prompt_c = model(hidden[prompt_i], mask[prompt_i])
        labels = torch.arange(len(selected))
        adjacent = functional.cross_entropy(slot_scores(left_v, right_k) / temperature, labels)
        start = functional.cross_entropy(slot_scores(prompt_k, left_k) / temperature, labels)
        goal = functional.cross_entropy(slot_scores(prompt_v, right_v) / temperature, labels)
        reversed_margin = functional.relu(.20 - slot_scores(left_v, right_k).diag() + slot_scores(right_v, left_k).diag()).mean()
        diversity = sum(diversity_loss(value) for value in (left_k, left_v, right_k, right_v))
        confidence = functional.binary_cross_entropy(torch.cat((left_c, right_c, prompt_c)), torch.ones(len(selected) * 3))
        loss = adjacent + .5 * (start + goal) + .25 * reversed_margin + .02 * diversity + .02 * confidence
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        losses.append(float(loss.detach()))
    return model.eval(), losses


def save_compiler(path: Path, model: DirectionalSlotCompiler, encoder: FrozenEncoder, losses: list[float]) -> dict[str, object]:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state": model.state_dict(), "dimension": model.dimension, "slots": model.slots}, path)
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "encoder_sha256": encoder.manifest_sha256,
        "parameters": sum(parameter.numel() for parameter in model.parameters()),
        "final_loss": losses[-1],
    }


def load_compiler(path: Path) -> DirectionalSlotCompiler:
    payload = torch.load(path, map_location="cpu", weights_only=True)
    model = DirectionalSlotCompiler(int(payload["dimension"]), int(payload["slots"]))
    model.load_state_dict(payload["state"])
    return model.eval()


def compile_texts(
    encoder: FrozenEncoder, model: DirectionalSlotCompiler, texts: list[str]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    hidden, mask = encoder.encode(texts)
    with torch.no_grad():
        content, inbound, outbound, confidence = model(hidden, mask)
    return tuple(value.numpy() for value in (content, inbound, outbound, confidence))  # type: ignore[return-value]
