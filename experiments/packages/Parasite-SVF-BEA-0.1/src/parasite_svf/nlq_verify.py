"""Independent ONNX/tokenizer/compiler reconstruction for NLQ-1."""

from __future__ import annotations

import unicodedata
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import onnxruntime as ort
from parasite_v1.contracts import digest as bea_digest

from .contracts import SourceEnvelope, bytes_digest, digest
from .nlq import (
    MAX_TOKENS,
    NLCompiledSentence,
    NLCompilerManifest,
    NLFieldGeneration,
    decode_record,
)
from .odq_bea import (
    LIMITS,
    DimensionalAtom,
    DimensionalFieldGeneration,
    DimensionalRelation,
    DimensionalRule,
    DimensionalSentence,
    DimensionalSource,
    UnifiedFieldProgram,
)


def _offsets(text: str) -> tuple[int, ...]:
    rows, total = [0], 0
    for character in text:
        total += len(character.encode("utf-8"))
        rows.append(total)
    return tuple(rows)


def _spans(text: str) -> tuple[tuple[int, int], ...]:
    rows, start, fenced, cursor = [], 0, False, 0
    while cursor < len(text):
        if text.startswith("```", cursor):
            fenced = not fenced
            cursor += 3
            continue
        terminal = not fenced and text[cursor] in ".!?" and (cursor + 1 == len(text) or text[cursor + 1].isspace())
        paragraph = not fenced and text.startswith("\n\n", cursor)
        if terminal or paragraph:
            end = cursor + int(terminal)
            left, right = start, end
            while left < right and text[left].isspace():
                left += 1
            while right > left and text[right - 1].isspace():
                right -= 1
            if left < right:
                rows.append((left, right))
            if paragraph:
                while cursor < len(text) and text[cursor] == "\n":
                    cursor += 1
                start = cursor
                continue
            start = end
        cursor += 1
    left, right = start, len(text)
    while left < right and text[left].isspace():
        left += 1
    while right > left and text[right - 1].isspace():
        right -= 1
    if left < right:
        rows.append((left, right))
    return tuple(rows)


class IndependentWordPiece:
    def __init__(self, vocab_path: str | Path):
        values = Path(vocab_path).read_text(encoding="utf-8").splitlines()
        self.vocab = {value: index for index, value in enumerate(values)}
        self.cls, self.sep, self.unknown = (self.vocab["[CLS]"], self.vocab["[SEP]"], self.vocab["[UNK]"])

    @staticmethod
    def _basic(text: str):
        chars = []
        for index, character in enumerate(text):
            if character.isspace() or unicodedata.category(character) in {"Cc", "Cf"}:
                chars.append((" ", index, index + 1))
                continue
            normalized = unicodedata.normalize("NFD", character.casefold())
            for item in normalized:
                if unicodedata.category(item) != "Mn":
                    chars.append((item, index, index + 1))
        tokens, current = [], []
        for character, start, end in chars:
            punctuation = unicodedata.category(character).startswith("P")
            cjk = any(low <= ord(character) <= high for low, high in ((0x4E00, 0x9FFF), (0x3400, 0x4DBF)))
            if character == " " or punctuation or cjk:
                if current:
                    tokens.append(("".join(x[0] for x in current), current[0][1], current[-1][2]))
                    current = []
                if character != " ":
                    tokens.append((character, start, end))
            else:
                current.append((character, start, end))
        if current:
            tokens.append(("".join(x[0] for x in current), current[0][1], current[-1][2]))
        return tokens

    def encode(self, text: str):
        ids, offsets = [self.cls], [(0, 0)]
        for token, token_start, token_end in self._basic(text):
            if len(token) > 100:
                pieces = [("[UNK]", token_start, token_end)]
            else:
                pieces, cursor = [], 0
                while cursor < len(token):
                    end, found = len(token), None
                    while end > cursor:
                        candidate = token[cursor:end]
                        if cursor:
                            candidate = "##" + candidate
                        if candidate in self.vocab:
                            found = (candidate, cursor, end)
                            break
                        end -= 1
                    if found is None:
                        pieces = [("[UNK]", token_start, token_end)]
                        break
                    candidate, left, right = found
                    # Registered data is ASCII; Unicode reconstruction still anchors the full basic token.
                    span_start = token_start if left == 0 else token_start + left
                    span_end = token_end if right == len(token) else token_start + right
                    pieces.append((candidate, span_start, span_end))
                    cursor = right
            for piece, start, end in pieces:
                ids.append(self.vocab.get(piece, self.unknown))
                offsets.append((start, end))
        ids.append(self.sep)
        offsets.append((0, 0))
        return ids, offsets


@dataclass(frozen=True, slots=True)
class NLProjectionCertificate:
    certificate_sha256: str
    program_sha256: str
    reconstructed_field_sha256: str
    reconstructed_relations_sha256: str
    backend_max_abs_difference: float
    verified: bool
    failure_codes: tuple[str, ...] = ()

    def payload(self):
        from .contracts import plain

        value = plain(self)
        value.pop("certificate_sha256")
        return value


class ONNXCompiler:
    def __init__(self, compiler_dir: str | Path, base_model: str | Path, manifest: NLCompilerManifest):
        root, base = Path(compiler_dir), Path(base_model)
        if bytes_digest((root / "compiler.onnx").read_bytes()) != manifest.onnx_sha256:
            raise ValueError("VERIFY_ONNX_HASH")
        options = ort.SessionOptions()
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        options.enable_mem_pattern = False
        self.session = ort.InferenceSession(str(root / "compiler.onnx"), options, providers=["CPUExecutionProvider"])
        self.tokenizer = IndependentWordPiece(base / "vocab.txt")
        self.manifest = manifest

    def compile(self, text: str) -> tuple[NLCompiledSentence, tuple[int, ...], tuple[tuple[int, int], ...], tuple[np.ndarray, ...]]:
        ids, offsets = self.tokenizer.encode(text)
        if len(ids) - 2 > MAX_TOKENS:
            from .nlq import _abstention

            return _abstention("sentence_too_long", text, (), (), self.manifest.threshold), tuple(ids), tuple(offsets), ()
        arrays = {
            "input_ids": np.asarray([ids], dtype=np.int64),
            "attention_mask": np.ones((1, len(ids)), dtype=np.int64),
            "special_tokens_mask": np.asarray([[1, *([0] * (len(ids) - 2)), 1]], dtype=np.int64),
        }
        outputs = tuple(self.session.run(None, arrays))
        return decode_record(text, offsets, outputs, self.manifest), tuple(ids), tuple(offsets), outputs


def _paths(field, left):
    graph = defaultdict(list)
    for sentence in field.sentences:
        for rule in sentence.rules:
            graph[rule.antecedent].append((rule.consequent, sentence.sentence_id))
    nodes = {item for key, values in graph.items() for item in (key, *(value[0] for value in values))}
    indegree = dict.fromkeys(nodes, 0)
    for values in graph.values():
        for child, _ in values:
            indegree[child] += 1
    queue, seen = deque(sorted(node for node, degree in indegree.items() if degree == 0)), 0
    while queue:
        node = queue.popleft()
        seen += 1
        for child, _ in graph.get(node, ()):
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if seen != len(indegree):
        raise ValueError("VERIFY_CYCLE")
    found = {(atom.entity, atom.coordinate, atom.polarity): (left.sentence_id,) for atom in left.atoms}
    pending = deque(sorted(found))
    while pending:
        entity, coordinate, polarity = pending.popleft()
        if polarity < 0:
            continue
        for consequent, sentence_id in sorted(graph.get(coordinate, ())):
            key = (entity, consequent, 1)
            candidate = (*found[(entity, coordinate, polarity)], sentence_id)
            if len(candidate) - 1 > LIMITS[4]:
                raise ValueError("VERIFY_DEPTH")
            if key not in found or candidate < found[key]:
                found[key] = candidate
                pending.append(key)
    return found


def _relations(field):
    rows = []
    for left in field.sentences:
        for right in field.sentences:
            if left.sentence_id == right.sentence_id:
                continue
            relation, proof, unknown = None, (), "NO_REGISTERED_DERIVATION"
            if left.abstentions or right.abstentions or not left.atoms or not right.atoms:
                unknown = "ABSTAINED_OR_RULE_ENDPOINT"
            elif set(left.atoms) == set(right.atoms):
                relation, proof, unknown = "same_meaning", (left.sentence_id, right.sentence_id), None
            else:
                paths = _paths(field, left)
                inverse = [paths.get((atom.entity, atom.coordinate, -atom.polarity)) for atom in right.atoms]
                support = [paths.get((atom.entity, atom.coordinate, atom.polarity)) for atom in right.atoms]
                if any(inverse):
                    path = min(item for item in inverse if item is not None)
                    relation, proof, unknown = "contradicts", tuple(dict.fromkeys((*path, right.sentence_id))), None
                elif all(support):
                    proof = tuple(dict.fromkeys(item for path in support for item in path))
                    relation, proof, unknown = "entails", (*proof, right.sentence_id), None
            opposing = 0.0
            if relation == "entails" and any(
                DimensionalAtom(atom.entity, atom.entity_sha256, atom.coordinate, -atom.polarity) in set(sentence.atoms)
                for atom in right.atoms
                for sentence in field.sentences
                if sentence.sentence_id not in {left.sentence_id, right.sentence_id}
            ):
                opposing = 1.0
            trace = digest(("odq-bea-relation/1", left.sentence_id, right.sentence_id, relation, proof, opposing, unknown))
            rows.append(DimensionalRelation(left.sentence_id, right.sentence_id, relation, proof, 1.0 if relation else 0.0, opposing, unknown, trace))
    return tuple(rows)


def verify_projection(
    envelopes: tuple[SourceEnvelope, ...],
    production_records: tuple[tuple[str, NLCompiledSentence], ...],
    production_logits: dict[str, tuple[np.ndarray, ...]],
    compiler_dir: str | Path,
    base_model: str | Path,
    manifest: NLCompilerManifest,
    nl_field: NLFieldGeneration,
    request,
    program: UnifiedFieldProgram,
    bea_field,
    bea_request,
) -> NLProjectionCertificate:
    failures, maximum = [], 0.0
    try:
        compiler = ONNXCompiler(compiler_dir, base_model, manifest)
        source_rows, sentence_rows, rebuilt_records = [], [], []
        for source in sorted(envelopes, key=lambda item: item.source_id):
            text, offsets = source.source_bytes.decode("utf-8", errors="strict"), _offsets(source.source_bytes.decode("utf-8", errors="strict"))
            source_rows.append(DimensionalSource(source.source_id, source.source_sha256, source.source_group, source.authority, source.reality_id, source.scope_id, source.valid_from, source.valid_to))
            for start, end in _spans(text):
                sentence_text = text[start:end]
                record, _ids, _token_offsets, outputs = compiler.compile(sentence_text)
                sentence_id = digest(("nlq-sentence/1", source.source_id, source.source_sha256, start, end))
                rebuilt_records.append((sentence_id, record))
                expected_outputs = production_logits.get(sentence_id, ())
                if len(outputs) != len(expected_outputs):
                    failures.append("BACKEND_OUTPUT_COUNT_MISMATCH")
                else:
                    maximum = max((maximum, *(float(np.max(np.abs(a - b))) for a, b in zip(outputs, expected_outputs, strict=True))))
                atoms = tuple(DimensionalAtom(item.entity, item.entity_sha256, item.coordinate, item.polarity) for item in record.atoms)
                rules = tuple(DimensionalRule(item.antecedent, item.consequent) for item in record.rules)
                abstentions = (record.abstention_reason,) if record.abstention_reason else ()
                trace = digest(("nlq-dimensional-compile/1", sentence_id, record))
                sentence_rows.append(DimensionalSentence(sentence_id, source.source_id, sentence_text, start, end, offsets[start], offsets[end], atoms, rules, abstentions, trace))
        dimensional = nl_field.dimensional_field
        base_field = DimensionalFieldGeneration("", dimensional.profile_sha256, manifest.manifest_sha256, manifest.pytorch_sha256, tuple(source_rows), tuple(sorted(sentence_rows, key=lambda item: item.sentence_id)))
        rebuilt_field = replace(base_field, generation_sha256=digest(("nlq-dimensional-field/1", base_field.payload())))
        rebuilt_relations = _relations(rebuilt_field)
        if tuple(sorted(rebuilt_records)) != tuple(sorted(production_records)):
            failures.append("TYPED_RECORD_MISMATCH")
        if rebuilt_field != dimensional:
            failures.append("FIELD_RECONSTRUCTION_MISMATCH")
        if rebuilt_relations != program.relations:
            failures.append("RELATION_RECONSTRUCTION_MISMATCH")
        if maximum > 1e-5:
            failures.append("BACKEND_LOGIT_MISMATCH")
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        rebuilt_field, rebuilt_relations = nl_field.dimensional_field, ()
        failures.append(f"RECONSTRUCTION_FAILED:{exc}")
    field = nl_field.dimensional_field
    if digest(("odq-bea-request/1", request.payload())) != request.request_sha256:
        failures.append("REQUEST_HASH_MISMATCH")
    if digest(("odq-bea-program/1", program.payload())) != program.program_sha256:
        failures.append("PROGRAM_HASH_MISMATCH")
    if program.pair_count != len(field.sentences) * (len(field.sentences) - 1) or len(program.relations) != program.pair_count:
        failures.append("PAIR_COVERAGE_MISMATCH")
    if bea_digest(bea_field.payload()) != bea_field.generation_sha256 or bea_field.generation_sha256 != program.bea_field_sha256:
        failures.append("BEA_FIELD_MISMATCH")
    if bea_digest(bea_request.payload()) != bea_request.request_sha256 or bea_request.request_sha256 != program.bea_request_sha256:
        failures.append("BEA_REQUEST_MISMATCH")
    provenance = {item.provenance_id for item in bea_field.provenance}
    if any(item.provenance_id not in provenance for item in bea_field.factors):
        failures.append("FACTOR_PROVENANCE_MISMATCH")
    base = NLProjectionCertificate("", program.program_sha256, rebuilt_field.generation_sha256, digest(rebuilt_relations), maximum, not failures, tuple(sorted(set(failures))))
    return replace(base, certificate_sha256=digest(("nlq-projection-certificate/1", base.payload())))
