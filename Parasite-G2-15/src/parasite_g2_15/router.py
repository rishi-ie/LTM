"""Train and run the single shared-attention relation router."""

from __future__ import annotations

from pathlib import Path

import torch

from .corpus import generate

LABELS = (
    "supports", "opposes", "implies", "conjoins", "before", "after", "requires",
    "causes_hypothetically", "uncertainty", "supersedes", "prefers", "instruction", "clarify",
)
_INDEX = {label: index for index, label in enumerate(LABELS)}


def label(case) -> str:
    if case.disposition != "accept":
        return "clarify"
    if case.family == "instruction":
        return "instruction"
    return case.relations[0].relation_type


class Router(torch.nn.Module):
    def __init__(self, root: Path) -> None:
        super().__init__()
        from topology_g211.encoder import OnePassMiniLM

        self.encoder = OnePassMiniLM(root / ".models" / "all-MiniLM-L6-v2")
        self.head = torch.nn.Linear(384, len(LABELS))

    @property
    def forward_calls(self) -> int:
        return self.encoder.forward_calls

    def _pool(self, texts: list[str]) -> torch.Tensor:
        tokens = self.encoder.tokenize(texts)
        tokens.pop("offset_mapping")
        mask = tokens.pop("attention_mask")
        input_ids = tokens.pop("input_ids")
        states = self.encoder(input_ids, mask, **tokens)
        weights = mask.unsqueeze(-1).to(states.dtype)
        return (states * weights).sum(1) / weights.sum(1).clamp_min(1)

    def forward(self, texts: list[str]) -> torch.Tensor:
        return self.head(self._pool(texts))

    @torch.no_grad()
    def classify(self, text: str) -> tuple[str, float, int]:
        before = self.forward_calls
        logits = self([text])[0]
        probabilities = torch.softmax(logits, dim=0)
        index = int(probabilities.argmax())
        return LABELS[index], float(probabilities[index]), self.forward_calls - before


def train(root: Path, checkpoint: Path) -> dict:
    """One bounded epoch over the frozen 12,000-case development corpus."""
    torch.manual_seed(21501)
    torch.set_num_threads(4)
    router = Router(root)
    router.train()
    optimizer = torch.optim.AdamW(
        [
            {"params": router.encoder.model.encoder.layer[-2:].parameters(), "lr": 1e-5},
            {"params": router.head.parameters(), "lr": 3e-4},
        ]
    )
    loss_fn = torch.nn.CrossEntropyLoss()
    cases = generate(12_000, 21501)
    batch_size = 32
    for offset in range(0, len(cases), batch_size):
        batch = cases[offset:offset + batch_size]
        logits = router([item.text for item in batch])
        targets = torch.tensor([_INDEX[label(item)] for item in batch])
        loss = loss_fn(logits, targets)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"labels": LABELS, "state_dict": router.state_dict()}, checkpoint)
    return {"training_cases": len(cases), "forward_calls": router.forward_calls, "head_parameters": sum(item.numel() for item in router.head.parameters())}


def load(root: Path, checkpoint: Path) -> Router:
    router = Router(root)
    payload = torch.load(checkpoint, map_location="cpu", weights_only=True)
    if tuple(payload["labels"]) != LABELS:
        raise RuntimeError("ROUTER_LABEL_MANIFEST_MISMATCH")
    router.load_state_dict(payload["state_dict"])
    router.eval()
    return router
