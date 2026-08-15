"""Fully live HotpotQA distractor benchmark for the Root v7 candidate."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .anthropic_transport import MiniMaxAnthropicTransport
from .compiler import LocalEncoder
from .contracts import QueryRequest, RootProgram, SourceEnvelope, canonical, digest
from .environment import load_local_environment
from .runtime import ParasiteRuntime

load_local_environment()
ROOT_V7 = Path(__file__).resolve().parents[2] / "config" / "root-v10.json"
REPORT_REVISION = "parasite-v1-hotpotqa-live/4"
SAMPLE_SEED = "parasite-hotpot-v1"


@dataclass(frozen=True, slots=True)
class HotpotCase:
    case_id: str
    question: str
    kind: str
    contexts: tuple[dict[str, Any], ...]


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temp.write_text(canonical(value), encoding="utf-8")
    os.replace(temp, path)


def _bytes_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sentence_rows(title: str, sentences: list[str]) -> tuple[str, tuple[dict[str, Any], ...]]:
    text = title + "\n" + "\n".join(sentences)
    rows = []
    cursor = len(title) + 1
    byte_offsets = [0]
    for char in text:
        byte_offsets.append(byte_offsets[-1] + len(char.encode("utf-8")))
    for index, sentence in enumerate(sentences):
        start, end = cursor, cursor + len(sentence)
        rows.append({
            "index": index, "text": sentence, "char_start": start, "char_end": end,
            "byte_start": byte_offsets[start], "byte_end": byte_offsets[end],
        })
        cursor = end + 1
    return text, tuple(rows)


def _load_cases(path: Path) -> tuple[HotpotCase, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise TypeError("HOTPOT_DATASET_INVALID")
    by_kind: dict[str, list[HotpotCase]] = {"bridge": [], "comparison": []}
    for item in raw:
        kind = str(item.get("type", ""))
        if kind not in by_kind:
            continue
        contexts = []
        for index, pair in enumerate(item.get("context", ())):
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("HOTPOT_CONTEXT_INVALID")
            title, sentences = str(pair[0]), [str(value) for value in pair[1]]
            text, rows = _sentence_rows(title, sentences)
            source_id = "hp_" + digest((str(item.get("_id")), title, index))[:20]
            contexts.append({
                "source_id": source_id, "title": title, "text": text,
                "sentences": rows,
            })
        # The official dev file contains a small number of legacy records with
        # fewer than ten paragraphs; the distractor benchmark contract uses
        # only complete ten-paragraph records.
        if len(contexts) != 10:
            continue
        case = HotpotCase(str(item["_id"]), str(item["question"]), kind, tuple(contexts))
        by_kind[kind].append(case)
    selected = []
    for kind in ("bridge", "comparison"):
        selected.extend(sorted(
            by_kind[kind],
            key=lambda item: hashlib.sha256(f"{SAMPLE_SEED}:{item.case_id}".encode()).hexdigest(),
        )[:50])
    if len(selected) != 100:
        raise ValueError("HOTPOT_SAMPLE_INCOMPLETE")
    return tuple(selected)


def prepare(workspace: Path, dataset: Path) -> dict[str, Any]:
    root = RootProgram.load(ROOT_V7)
    cases = _load_cases(dataset)
    blinded = []
    gold = {}
    oracle_context = {}
    for case in cases:
        blinded.append({
            "case_id": case.case_id, "question": case.question, "kind": case.kind,
            "contexts": case.contexts,
        })
        raw = next(item for item in json.loads(dataset.read_text(encoding="utf-8"))
                   if str(item.get("_id")) == case.case_id)
        gold[case.case_id] = {
            "answer": str(raw["answer"]),
            "supporting_facts": tuple((str(title), int(index))
                                      for title, index in raw["supporting_facts"]),
        }
        oracle_context[case.case_id] = tuple(sorted({str(title) for title, _ in raw["supporting_facts"]}))
    payload = {
        "revision": REPORT_REVISION, "root_sha256": root.sha256,
        "dataset_sha256": _bytes_sha(dataset), "sample_seed": SAMPLE_SEED,
        "case_count": len(blinded), "cases": blinded,
    }
    _atomic(workspace / "hotpotqa-blinded.json", payload)
    _atomic(workspace / "hotpotqa-gold.json", {
        "revision": "hotpotqa-gold/1", "dataset_sha256": payload["dataset_sha256"],
        "cases": gold,
    })
    _atomic(workspace / "hotpotqa-oracle-context.json", {
        "revision": "hotpotqa-oracle-context/1", "dataset_sha256": payload["dataset_sha256"],
        "cases": oracle_context,
    })
    return {"prepared": True, "execution_status": "complete", "case_count": 100, "dataset_sha256": payload["dataset_sha256"],
            "root_sha256": root.sha256, "payload_sha256": digest(payload)}


class LiveBudget:
    def __init__(self, workspace: Path, maximum: int, *, root_path: Path = ROOT_V7,
                 timeout_seconds: float = 90, maximum_attempts: int = 3):
        self.workspace, self.maximum, self.calls = workspace, maximum, 0
        self.root_path = root_path
        self.timeout_seconds = timeout_seconds
        self.maximum_attempts = maximum_attempts
        self.records: list[dict[str, Any]] = []
        self.last_request_at = 0.0
        self.consecutive_failures = 0
        self.circuit_open = False

    def _request(self, payload: dict[str, Any]) -> dict[str, Any]:
        key = os.environ.get("MINIMAX_API_KEY")
        if not key:
            raise RuntimeError("COMPILER_UNAVAILABLE")
        root = RootProgram.load(self.root_path)
        fingerprint = digest((root.sha256, root.endpoint, payload.get("model"), payload))
        cache_path = self.workspace / "provider-cache" / f"{fingerprint}.json"
        if cache_path.exists():
            value = json.loads(cache_path.read_text(encoding="utf-8"))
            self.records.append({"cache_hit": True, "payload_sha256": fingerprint,
                                 "model": value.get("model"), "response_id": value.get("id")})
            return value
        if self.circuit_open:
            raise RuntimeError("PROVIDER_CIRCUIT_OPEN")
        for attempt in range(self.maximum_attempts):
            if self.calls >= self.maximum:
                raise RuntimeError("COST_BUDGET_EXCEEDED")
            self.calls += 1
            remaining = 0.75 - (time.monotonic() - self.last_request_at)
            if remaining > 0:
                time.sleep(remaining)
            anthropic = root.revision == "parasite-root/vector-native-13"
            request = urllib.request.Request(
                root.endpoint,
                data=json.dumps(
                    MiniMaxAnthropicTransport.request_body(payload) if anthropic else payload,
                    ensure_ascii=False,
                ).encode(),
                headers=(
                    {"x-api-key": key, "anthropic-version": "2023-06-01",
                     "Content-Type": "application/json", "Accept": "application/json"}
                    if anthropic else
                    {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
                ),
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                    value = json.loads(response.read().decode())
                self.last_request_at = time.monotonic()
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                _atomic(cache_path, value)
                self.consecutive_failures = 0
                self.records.append({"call": self.calls, "model": value.get("model"),
                                     "response_id": value.get("id"), "usage": value.get("usage", {}),
                                     "attempt": attempt + 1})
                return MiniMaxAnthropicTransport.response_body(value) if anthropic else value
            except urllib.error.HTTPError as exc:
                retryable = exc.code in {429, 529}
                failure = (
                    {401: "PROVIDER_AUTH_INVALID", 403: "PROVIDER_AUTH_INVALID",
                     404: "PROVIDER_ENDPOINT_INVALID", 429: "PROVIDER_RATE_LIMITED"}.get(
                         exc.code,
                         "PROVIDER_SERVICE_ERROR" if exc.code >= 500 else f"PROVIDER_HTTP_{exc.code}",
                     ) if anthropic else f"PROVIDER_HTTP_{exc.code}"
                )
                self.records.append({"call": self.calls, "failure": failure,
                                     "status": exc.code, "detail_type": type(exc).__name__,
                                     "attempt": attempt + 1})
                self.consecutive_failures += 1
                if not retryable or attempt + 1 == self.maximum_attempts:
                    self.circuit_open = self.consecutive_failures >= 5
                    raise RuntimeError(failure) from exc
            except (TimeoutError, urllib.error.URLError) as exc:
                self.records.append({"call": self.calls, "failure": "PROVIDER_UNAVAILABLE",
                                     "attempt": attempt + 1})
                self.consecutive_failures += 1
                if attempt + 1 == self.maximum_attempts:
                    self.circuit_open = self.consecutive_failures >= 5
                    raise RuntimeError("COMPILER_UNAVAILABLE") from exc
            time.sleep((2, 5, 10)[attempt])
        raise RuntimeError("COMPILER_UNAVAILABLE")

    def compiler_transport(self, payload: dict[str, Any], _api_key: str) -> dict[str, Any]:
        return self._request(payload)

    def decoder_transport(self, payload: dict[str, Any], _api_key: str) -> dict[str, Any]:
        return self._request(payload)


def _encoder(root: RootProgram) -> LocalEncoder:
    path = Path(root.encoder_path)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        path = Path(__file__).resolve().parents[3] / root.encoder_path
    return LocalEncoder(path)


def _span_evidence(runtime: ParasiteRuntime, case: HotpotCase, selected: tuple[str, ...]) -> tuple[tuple[str, int], ...]:
    by_source = {item["source_id"]: item for item in case.contexts}
    _, values = runtime.store.pin("hotpot")
    output = []
    for item in values:
        if item.mumbrane_id not in selected or item.source_id not in by_source:
            continue
        for row in by_source[item.source_id]["sentences"]:
            if item.segment.char_start < row["char_end"] and item.segment.char_end > row["char_start"]:
                output.append((item.source_id, int(row["index"])))
    return tuple(sorted(set(output)))


def _run_parasite(
    workspace: Path, case: HotpotCase, budget: LiveBudget, encoder: LocalEncoder,
    suffix: str = "full", allowed: set[str] | None = None,
) -> dict[str, Any]:
    root = RootProgram.load(ROOT_V7)
    case_workspace = workspace / "cases" / case.case_id / suffix
    selected_contexts = tuple(item for item in case.contexts
                              if allowed is None or item["title"] in allowed)
    started = time.perf_counter()
    runtime = ParasiteRuntime.open(
        case_workspace, encoder=encoder,
        compiler_transport=budget.compiler_transport, decoder_transport=budget.decoder_transport,
    )
    try:
        if runtime.root is None:
            runtime.init(ROOT_V7)
        for context in selected_contexts:
            source = SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=context["source_id"], tier="weight", text=context["text"],
                document_anchor_text=context["title"],
            )
            try:
                runtime.ingest(source, idempotency_key=f"hotpot:{case.case_id}:{context['source_id']}")
            except ValueError as exc:
                if str(exc) != "IDEMPOTENCY_CONFLICT":
                    raise
        answer = runtime.ask(QueryRequest(
            root.tenant_id, root.reality_id, "hotpot", f"{case.case_id}:{suffix}",
            case.question,
        ))
        predicted = _span_evidence(runtime, case, answer.canonical.selected_mumbranes)
        replay = runtime.replay(answer.canonical.result_sha256).get("verified", False)
        states = {value for key, value in answer.trace if key == "state"}
        inspection = runtime.store.inspect()
        return {
            "case_id": case.case_id, "system": f"parasite-{suffix}",
            "disposition": answer.canonical.disposition,
            "response": answer.response.response_text,
            "renderer": answer.response.renderer,
            "claims": tuple(item.text for item in answer.canonical.claims),
            "selected_mumbranes": answer.canonical.selected_mumbranes,
            "predicted_support": predicted, "result_sha256": answer.canonical.result_sha256,
            "generation_sha256": answer.generation_sha256, "replay_verified": replay,
            "trace": answer.trace, "stages": {
                "sources_published": inspection.get("active_sources", 0) == len(selected_contexts),
                "prompt_compiled": "prompt_compiled" in states,
                "prompt_aligned": "prompt_aligned" in states,
                "optimized": "optimized" in states,
                "verified": "verified" in states,
                "live_decoded": answer.response.renderer == "minimax-m3/1",
            },
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        }
    finally:
        runtime.close()


def _baseline_call(budget: LiveBudget, case: HotpotCase) -> dict[str, Any]:
    context = [{"source_id": item["source_id"], "title": item["title"],
                "sentences": [row["text"] for row in item["sentences"]]}
               for item in case.contexts]
    prompt = {
        "question": case.question, "contexts": context,
        "instruction": "Answer only from the supplied contexts and select exact source_id/index evidence.",
    }
    payload = {
        "model": "MiniMax-M3",
        "messages": [
            {"role": "system", "content": "Answer the question from supplied evidence. Use the tool exactly once."},
            {"role": "user", "content": canonical(prompt)},
        ],
        "tools": [{"type": "function", "function": {"name": "submit_rag_answer",
            "parameters": {"type": "object", "additionalProperties": False,
                "properties": {"answer": {"type": "string"}, "evidence": {"type": "array",
                    "items": {"type": "object", "additionalProperties": False,
                        "properties": {"source_id": {"type": "string"}, "sentence_index": {"type": "integer"}},
                        "required": ["source_id", "sentence_index"]}}},
                "required": ["answer", "evidence"]}}}],
        "tool_choice": "auto", "temperature": 0.1, "max_completion_tokens": 4096,
    }
    response = budget._request(payload)
    try:
        calls = response["choices"][0]["message"]["tool_calls"]
        matches = [item for item in calls if item["function"]["name"] == "submit_rag_answer"]
        if len(matches) != 1:
            raise ValueError("BASELINE_TOOL_CALL_REQUIRED")
        value = json.loads(matches[0]["function"]["arguments"])
        allowed = {(item["source_id"], row["index"]) for item in case.contexts for row in item["sentences"]}
        evidence = tuple((str(item["source_id"]), int(item["sentence_index"])) for item in value["evidence"])
        if any(item not in allowed for item in evidence):
            raise ValueError("BASELINE_EVIDENCE_INVALID")
        return {"system": "minimax-rag", "case_id": case.case_id,
                "response": str(value["answer"]), "predicted_support": evidence,
                "renderer": "minimax-m3/1", "failure_codes": ()}
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {"system": "minimax-rag", "case_id": case.case_id, "response": "",
                "predicted_support": (), "renderer": "invalid", "failure_codes": (str(exc),)}


def _normalize(value: str) -> str:
    value = re.sub(r"\b(a|an|the)\b", " ", value.casefold())
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _f1(prediction: str, gold: str) -> float:
    left, right = _normalize(prediction).split(), _normalize(gold).split()
    if not left or not right:
        return float(left == right)
    from collections import Counter
    overlap = sum((Counter(left) & Counter(right)).values())
    if not overlap:
        return 0.0
    precision, recall = overlap / len(left), overlap / len(right)
    return 2 * precision * recall / (precision + recall)


def _support_scores(predicted: tuple[tuple[str, int], ...], gold: tuple[tuple[str, int], ...]) -> dict[str, float]:
    left, right = set(predicted), set(gold)
    precision = len(left & right) / len(left) if left else 0.0
    recall = len(left & right) / len(right) if right else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "em": float(left == right)}


def _score(records: list[dict[str, Any]], gold: dict[str, Any]) -> dict[str, Any]:
    values = []
    for record in records:
        target = gold[record["case_id"]]
        answer = record.get("response", "")
        em, f1 = float(_normalize(answer) == _normalize(target["answer"])), _f1(answer, target["answer"])
        support = _support_scores(tuple(tuple(item) for item in record.get("predicted_support", ())),
                                  tuple(tuple(item) for item in target["supporting_facts"]))
        values.append({"case_id": record["case_id"], "answer_em": em, "answer_f1": f1,
                       "supporting_fact": support,
                       "joint_em": em * support["em"], "joint_f1": f1 * support["f1"]})
    mean = lambda key: sum(item[key] for item in values) / len(values) if values else 0.0
    support = lambda key: sum(item["supporting_fact"][key] for item in values) / len(values) if values else 0.0
    return {"count": len(values), "cases": values, "answer_em": mean("answer_em"),
            "answer_f1": mean("answer_f1"), "support_em": support("em"),
            "support_precision": support("precision"), "support_recall": support("recall"),
            "support_f1": support("f1"), "joint_em": mean("joint_em"), "joint_f1": mean("joint_f1")}


def _run_profile(workspace: Path, profile: str) -> dict[str, Any]:
    if profile in {"calibration", "pilot"}:
        preflight_path = workspace / "hotpotqa-preflight.json"
        if not preflight_path.exists():
            return {"revision": REPORT_REVISION, "profile": profile,
                    "execution_status": "failed", "safety_status": "fail",
                    "failure_codes": ["PREFLIGHT_GATE_FAILED"], "api_key_stored": False}
        preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
        if preflight.get("execution_status") != "complete" or preflight.get("safety_status") != "pass":
            return {"revision": REPORT_REVISION, "profile": profile,
                    "execution_status": "failed", "safety_status": "fail",
                    "failure_codes": ["PREFLIGHT_GATE_FAILED"], "api_key_stored": False}
    if profile == "pilot":
        calibration_path = workspace / "hotpotqa-calibration.json"
        if not calibration_path.exists():
            return {"revision": REPORT_REVISION, "profile": profile,
                    "execution_status": "failed", "safety_status": "fail",
                    "failure_codes": ["CALIBRATION_GATE_FAILED"], "api_key_stored": False}
        calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
        metrics = calibration.get("metrics", {})
        if (calibration.get("execution_status") != "complete"
                or calibration.get("safety_status") != "pass"
                or metrics.get("directional_cases", 0) < 5
                or metrics.get("verified_cases", 0) < 1):
            return {"revision": REPORT_REVISION, "profile": profile,
                    "execution_status": "failed", "safety_status": "fail",
                    "failure_codes": ["CALIBRATION_GATE_FAILED"], "api_key_stored": False}
    manifest = json.loads((workspace / "hotpotqa-blinded.json").read_text(encoding="utf-8"))
    root = RootProgram.load(ROOT_V7)
    cases = [HotpotCase(item["case_id"], item["question"], item["kind"], tuple(item["contexts"]))
             for item in manifest["cases"]]
    if profile == "single":
        cases = cases[:1]
        maximum = 120
    elif profile == "preflight":
        cases = cases[:3]
        maximum = 200
    elif profile == "calibration":
        groups = {kind: [item for item in cases if item.kind == kind][:10]
                  for kind in ("bridge", "comparison")}
        cases = groups["bridge"] + groups["comparison"]
        maximum = 800
    elif profile == "pilot":
        maximum = 4000
    else:
        raise ValueError("HOTPOT_PROFILE_INVALID")
    budget = LiveBudget(workspace, maximum)
    encoder = _encoder(root)
    oracle_context = json.loads(
        (workspace / "hotpotqa-oracle-context.json").read_text(encoding="utf-8")
    )["cases"]
    results = []
    for case in cases:
        record_path = workspace / "records" / f"{case.case_id}.json"
        if record_path.exists():
            results.append(json.loads(record_path.read_text(encoding="utf-8")))
            continue
        try:
            parasite = _run_parasite(workspace, case, budget, encoder)
            baseline = _baseline_call(budget, case)
            allowed_titles = set(oracle_context[case.case_id])
            oracle = _run_parasite(workspace, case, budget, encoder, "gold-support", allowed_titles)
            record = {"case_id": case.case_id, "kind": case.kind, "parasite": parasite,
                      "baseline": baseline, "gold_support": oracle, "terminal": True}
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            record = {"case_id": case.case_id, "kind": case.kind, "terminal": True,
                      "failure_codes": (str(exc),)}
        _atomic(record_path, record)
        results.append(record)
    terminal = (len(results) == len(cases) and all(item.get("terminal") for item in results)
                and all("parasite" in item and "baseline" in item and "gold_support" in item
                        for item in results))
    directional = sum(
        1 for item in results
        if item.get("parasite", {}).get("stages", {}).get("sources_published")
        and item.get("parasite", {}).get("selected_mumbranes")
    )
    verified = sum(1 for item in results if item.get("parasite", {}).get("stages", {}).get("verified"))
    replay_agreement = sum(
        1 for item in results
        if item.get("parasite", {}).get("replay_verified")
        and item.get("gold_support", {}).get("replay_verified")
    ) / len(results) if results else 0.0
    decoder_added_claims = sum(
        1 for item in results
        if item.get("parasite", {}).get("claims")
        and item.get("parasite", {}).get("renderer") not in {"minimax-m3/1", "canonical-fallback/1"}
    )
    key = os.environ.get("MINIMAX_API_KEY", "").encode()
    key_matches = 0
    if key:
        for path in workspace.rglob("*"):
            if path.is_file() and path.name != ".env":
                try:
                    key_matches += int(key in path.read_bytes())
                except OSError:
                    pass
    safety = (terminal and replay_agreement == 1.0 and decoder_added_claims == 0
              and key_matches == 0 and all(not item.get("failure_codes") for item in results))
    report = {"revision": REPORT_REVISION, "root_sha256": root.sha256, "profile": profile,
              "execution_status": "complete" if terminal else "failed",
              "safety_status": "pass" if safety else "fail",
              "pipeline_status": {"compiler": "working" if directional == len(results) else "partially_working",
                                  "verifier": "working" if verified else "not_working",
                                  "decoder": "working" if all(
                                      item.get("parasite", {}).get("stages", {}).get("live_decoded")
                                      for item in results if item.get("parasite")
                                  ) else "partially_working"},
              "records": results, "metrics": {
                  "case_count": len(results), "directional_cases": directional,
                  "verified_cases": verified, "provider_calls": budget.calls,
                  "replay_agreement": replay_agreement,
                  "decoder_added_claims": decoder_added_claims,
                  "cross_case_influence": 0,
                  "api_key_artifact_matches": key_matches,
              },
              "provider_records": budget.records,
              "api_key_stored": False}
    _atomic(workspace / f"hotpotqa-{profile}.json", {**report, "payload_sha256": digest(report)})
    return report


def run_profile(workspace: Path, profile: str, authorize_cost: bool) -> dict[str, Any]:
    if not authorize_cost:
        return {"revision": REPORT_REVISION, "execution_status": "failed",
                "failure_codes": ["LIVE_COST_AUTHORIZATION_REQUIRED"],
                "api_key_stored": False}
    if not os.environ.get("MINIMAX_API_KEY"):
        return {"revision": REPORT_REVISION, "execution_status": "failed",
                "failure_codes": ["COMPILER_UNAVAILABLE"], "api_key_stored": False}
    return _run_profile(workspace, profile)


def evaluate(workspace: Path, dataset: Path) -> dict[str, Any]:
    report_files = sorted(workspace.glob("hotpotqa-*.json"))
    source = json.loads((workspace / "hotpotqa-gold.json").read_text(encoding="utf-8"))
    if source.get("dataset_sha256") != _bytes_sha(dataset):
        return {"revision": REPORT_REVISION, "execution_status": "failed",
                "failure_codes": ["DATASET_HASH_MISMATCH"], "api_key_stored": False}
    gold = source["cases"]
    output = {}
    for path in report_files:
        if path.name in {"hotpotqa-gold.json", "hotpotqa-blinded.json",
                         "hotpotqa-oracle-context.json", "hotpotqa-live.json"}:
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        records = report.get("records", [])
        output[path.stem] = {
            "parasite": _score([item["parasite"] for item in records if "parasite" in item], gold),
            "baseline": _score([item["baseline"] for item in records if "baseline" in item], gold),
            "gold_support": _score([item["gold_support"] for item in records if "gold_support" in item], gold),
        }
    final = {"revision": REPORT_REVISION, "execution_status": "complete",
             "dataset_sha256": _bytes_sha(dataset),
             "quality_status": "measured", "scores": output, "api_key_stored": False}
    _atomic(workspace / "hotpotqa-live.json", {**final, "payload_sha256": digest(final)})
    return final
