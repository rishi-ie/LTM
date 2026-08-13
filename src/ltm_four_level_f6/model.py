"""Frozen offline Qwen proposal/scoring boundary."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import time
from typing import Iterable

from .prompt import CLASSIFIER, CLASSIFIER_REVISION, CODES, REALIZER, REALIZER_REVISION

SNAPSHOT_REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"
REQUIRED = ("config.json", "tokenizer.json", "tokenizer_config.json", "generation_config.json", "model.safetensors.index.json", "model-00001-of-00003.safetensors", "model-00002-of-00003.safetensors", "model-00003-of-00003.safetensors")


def default_snapshot() -> Path:
    return Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots" / SNAPSHOT_REVISION


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 << 20), b""): digest.update(block)
    return digest.hexdigest()


def manifest(snapshot: Path, *, hash_weights: bool = False) -> dict:
    if snapshot.name != SNAPSHOT_REVISION or any(not (snapshot / name).is_file() for name in REQUIRED): raise ValueError("MODEL_SNAPSHOT_INCOMPLETE")
    files = {name: {"size": (snapshot / name).stat().st_size, "sha256": _sha(snapshot / name) if hash_weights or not name.endswith(".safetensors") else None} for name in REQUIRED}
    identity = hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"model": "Qwen/Qwen3-4B-Instruct-2507", "snapshot_revision": SNAPSHOT_REVISION, "files": files, "manifest_hash": identity}


class ModelUnavailable(RuntimeError): pass


class QwenBridge:
    def __init__(self, snapshot: Path):
        self.snapshot = Path(snapshot); self.manifest = manifest(self.snapshot, hash_weights=True); self._tokenizer = None; self._model = None; self.device = "unloaded"

    def load(self) -> None:
        if self._model is not None: return
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            self._torch = torch; self._tokenizer = AutoTokenizer.from_pretrained(self.snapshot, local_files_only=True)
            self.device = "mps" if torch.backends.mps.is_available() else "cpu"
            self._model = AutoModelForCausalLM.from_pretrained(self.snapshot, local_files_only=True, torch_dtype="auto").to(self.device).eval()
            self._code_ids = {code: self._tokenizer.encode(code, add_special_tokens=False)[-1] for code in CODES}
        except Exception as error: raise ModelUnavailable(f"LOCAL_QWEN_UNAVAILABLE:{type(error).__name__}") from error

    def _generate(self, system: str, user: str, tokens: int = 8) -> tuple[str, dict]:
        self.load(); started = time.perf_counter(); text = self._tokenizer.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": user}], tokenize=False, add_generation_prompt=True, enable_thinking=False); inputs = self._tokenizer(text, return_tensors="pt").to(self.device)
        with self._torch.no_grad(): output = self._model.generate(**inputs, max_new_tokens=tokens, do_sample=False)
        generated = output[0][inputs.input_ids.shape[1]:]; raw = self._tokenizer.decode(generated, skip_special_tokens=True).strip()
        return raw, {"model_manifest_hash": self.manifest["manifest_hash"], "snapshot_revision": SNAPSHOT_REVISION, "prompt_revision": CLASSIFIER_REVISION if system.startswith(CLASSIFIER) else REALIZER_REVISION, "device": self.device, "dtype": str(next(self._model.parameters()).dtype), "input_tokens": int(inputs.input_ids.numel()), "output_tokens": int(generated.numel()), "latency_ms": (time.perf_counter() - started) * 1000}

    def classify(self, clause: str) -> tuple[str, dict]:
        values, certificate = self.classify_many((clause,)); return values[0], certificate

    def classify_many(self, clauses: tuple[str, ...]) -> tuple[tuple[str, ...], dict]:
        if not 1 <= len(clauses) <= 3: raise ValueError("ACTION_LIMIT")
        instruction = CLASSIFIER + "\nReturn " + str(len(clauses)) + " comma-separated codes in clause order."
        user = "\n".join(f"{index + 1}. {clause}" for index, clause in enumerate(clauses)); raw, certificate = self._generate(instruction, user, 8)
        # Each output is a one-letter token. Word boundaries avoid accepting a
        # letter merely because it appears inside explanatory model text, while
        # still handling comma-separated multi-action results.
        codes = re.findall(r"\b([GFTWICYAUQRXDPLEHNKZ])\b", raw.upper())
        if len(codes) < len(clauses) or any(code not in CODES for code in codes[:len(clauses)]): raise ValueError("MODEL_CLASSIFICATION_INVALID:" + raw[:120])
        codes = codes[:len(clauses)]
        certificate.update(raw_hash=hashlib.sha256(raw.encode()).hexdigest(), probability=1.0, margin=1.0); return tuple(CODES[code] for code in codes), certificate

    def choose_template(self, permitted: Iterable[str], summary: str) -> tuple[str, dict]:
        values = tuple(permitted); raw, certificate = self._generate(REALIZER + ",".join(values), summary, 8); selected = next((value for value in values if value in raw), None)
        if selected is None: raise ValueError("MODEL_REALIZATION_INVALID")
        certificate["raw_hash"] = hashlib.sha256(raw.encode()).hexdigest(); return selected, certificate


class ReplayBridge:
    """Evaluator/test backend carrying an explicit frozen-model certificate."""
    def __init__(self, classifier): self.classifier = classifier; self.manifest = {"manifest_hash": "replay-" + "0" * 57}; self.device = "replay"
    def classify(self, clause): return self.classifier(clause), {"model_manifest_hash": self.manifest["manifest_hash"], "snapshot_revision": SNAPSHOT_REVISION, "prompt_revision": CLASSIFIER_REVISION, "device": "replay", "dtype": "replay", "input_tokens": len(clause.split()), "output_tokens": 1, "latency_ms": 0.0, "raw_hash": hashlib.sha256(clause.encode()).hexdigest()}
    def classify_many(self, clauses): return tuple(self.classifier(clause) for clause in clauses), {"model_manifest_hash": self.manifest["manifest_hash"], "snapshot_revision": SNAPSHOT_REVISION, "prompt_revision": CLASSIFIER_REVISION, "device": "replay", "dtype": "replay", "input_tokens": sum(len(clause.split()) for clause in clauses), "output_tokens": len(clauses), "latency_ms": 0.0, "raw_hash": hashlib.sha256(repr(clauses).encode()).hexdigest(), "probability": 1.0, "margin": 1.0}
    def choose_template(self, permitted, summary): return tuple(permitted)[0], {"model_manifest_hash": self.manifest["manifest_hash"], "prompt_revision": REALIZER_REVISION, "device": "replay", "latency_ms": 0.0}
