"""Evidence backends. These produce hypotheses, never topology authority."""

from __future__ import annotations

import re
from collections import defaultdict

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


def _score(*, family: str, root: RootIndex, backend: str, raw: float, lexical: float = 0.0,
           contextual: float = 0.0, root_label: float = 0.0, locality: float = 0.0,
           directionality: float = 0.0, type_compatibility: float = 0.0,
           negative: float = 0.0, margin: float = 1.0, calibration: str = "deterministic/1") -> ScoreBreakdown:
    calibrated = max(0.0, min(1.0, raw))
    return ScoreBreakdown(lexical, contextual, root_label, locality, directionality,
                          type_compatibility, negative, raw, calibrated,
                          root.scores.threshold(family), margin - root.scores.margin(family), backend, calibration)


class DeterministicStructuralBackend:
    """Compiles only exact Root labels/aliases and explicit operator markers."""

    revision = "deterministic-structural/1"

    @property
    def fingerprint(self) -> str:
        return digest((self.revision, "unicode-casefold", "exact-root-aliases"))

    def encode(self, source: SourceEnvelope, root: RootIndex) -> TokenEncoding:
        offsets = tuple((match.start(), match.end()) for match in re.finditer(r"\S+", source.text))
        if not offsets:
            raise ValueError("SOURCE_EMPTY")
        if len(offsets) > root.limits.maximum_source_wordpieces:
            raise ValueError("SOURCE_WORDPIECE_LIMIT_EXCEEDED")
        return TokenEncoding(offsets, tuple(range(len(offsets))), (), self.fingerprint, 1)

    @staticmethod
    def _token_range(offsets: tuple[tuple[int, int], ...], start: int, end: int) -> tuple[int, int]:
        indexes = [index for index, (left, right) in enumerate(offsets) if left < end and right > start]
        if not indexes:
            raise ValueError("TOKEN_ALIGNMENT_MISMATCH")
        return indexes[0], indexes[-1] + 1

    def score_spans(self, source: SourceEnvelope, encoding: TokenEncoding, root: RootIndex):
        found: dict[tuple[int, int], SpanHypothesis] = {}
        typed: list[TypedSpanHypothesis] = []
        folded = source.text.casefold()
        for type_spec in root.types:
            terms = tuple(sorted({*type_spec.labels, *type_spec.aliases}, key=lambda value: (-len(value), value)))
            for term in terms:
                if not term.strip():
                    continue
                pattern = re.compile(rf"(?<!\w){re.escape(term.casefold())}(?!\w)")
                for match in pattern.finditer(folded):
                    token_start, token_end = self._token_range(encoding.offsets, match.start(), match.end())
                    segment = SourceSegment(match.start(), match.end(), token_start, token_end)
                    grounding = SourceGrounding(source.source_id, source.source_sha256, (segment,),
                                                source.text[match.start():match.end()], term.casefold(), source.text)
                    span_id = digest(("span", source.source_sha256, grounding))
                    found.setdefault((match.start(), match.end()), SpanHypothesis(span_id, grounding, ()))
                    score = _score(family="span", root=root, backend=self.revision, raw=1.0,
                                   lexical=1.0, root_label=1.0)
                    prefix = folded[max(0, match.start() - 48):match.start()]
                    contexts = []
                    if "polarity" in root.contexts and re.search(r"\b(?:not|no|never)\b", prefix):
                        contexts.append(("polarity", "negative", 1.0))
                    if "modality" in root.contexts and re.search(r"\b(?:may|might|could|possibly)\b", prefix):
                        contexts.append(("modality", "present", 1.0))
                    if "quotation" in root.contexts and source.text[:match.start()].count('"') % 2:
                        contexts.append(("quotation", "present", 1.0))
                    typed.append(TypedSpanHypothesis(digest(("typed", span_id, type_spec.name)),
                                                     span_id, type_spec.name, score, tuple(contexts)))
        spans = tuple(sorted(found.values(), key=lambda item: item.hypothesis_id))
        typed = sorted(typed, key=lambda item: item.hypothesis_id)
        return spans[:root.limits.maximum_span_candidates], tuple(typed)

    def score_relations(self, spans, typed, root: RootIndex):
        if len(spans) < 2:
            return ()
        by_span: dict[str, set[str]] = defaultdict(set)
        for item in typed:
            by_span[item.span_id].add(item.type_name)
        output = []
        ordered = sorted(spans, key=lambda item: item.grounding.segments[0].char_start)
        for operator in root.operators:
            markers = tuple(sorted({*operator.labels, *operator.aliases}, key=lambda value: (-len(value), value)))
            for left in ordered:
                for right in ordered:
                    if left.hypothesis_id == right.hypothesis_id:
                        continue
                    left_types = by_span[left.hypothesis_id]
                    right_types = by_span[right.hypothesis_id]
                    if not any(root.is_type_compatible(name, operator.roles[0].allowed_types) for name in left_types) or not any(
                        root.is_type_compatible(name, operator.roles[1].allowed_types) for name in right_types
                    ):
                        continue
                    left_end = left.grounding.segments[-1].char_end
                    right_start = right.grounding.segments[0].char_start
                    if right_start <= left_end:
                        continue
                    between = left.grounding.document_text[left_end:right_start].casefold()
                    marker = next((value for value in markers if re.search(
                        rf"(?<!\w){re.escape(value.casefold())}(?!\w)", between)), None)
                    if marker is None:
                        continue
                    distance = right_start - left_end
                    locality = 1.0 / (1.0 + distance)
                    score = _score(family="relation", root=root, backend=self.revision, raw=1.0,
                                   lexical=1.0, root_label=1.0, locality=locality,
                                   directionality=1.0, type_compatibility=1.0)
                    output.append(EdgeHypothesis(digest(("edge", operator.name, left.hypothesis_id,
                                                         right.hypothesis_id)), operator.name,
                                                 left.hypothesis_id, right.hypothesis_id, score))
        return tuple(sorted(output, key=lambda item: item.hypothesis_id)[:root.limits.maximum_pair_candidates])

    def score_roles(self, edges, spans, typed, root: RootIndex):
        typed_by_span: dict[str, set[str]] = defaultdict(set)
        for item in typed:
            typed_by_span[item.span_id].add(item.type_name)
        output = []
        for edge in edges:
            operator = root.operator(edge.operator)
            for role in operator.roles:
                for span in spans:
                    if not any(root.is_type_compatible(name, role.allowed_types)
                               for name in typed_by_span[span.hypothesis_id]):
                        continue
                    structurally_bound = ((role is operator.roles[0] and span.hypothesis_id == edge.source_span_id) or
                                          (role is operator.roles[1] and span.hypothesis_id == edge.target_span_id) or
                                          role not in operator.roles[:2])
                    if structurally_bound:
                        output.append(RoleHypothesis(digest(("role", edge.hypothesis_id, role.name, span.hypothesis_id)),
                                                     edge.hypothesis_id, span.hypothesis_id, role.name,
                                                     _score(family="role", root=root, backend=self.revision, raw=1.0,
                                                            type_compatibility=1.0)))
        selected = sorted(output, key=lambda item: (-item.score.calibrated, item.hypothesis_id))[:root.limits.maximum_role_candidates]
        return tuple(sorted(selected, key=lambda item: item.hypothesis_id))

    def score_identity(self, spans, typed, root: RootIndex):
        by_span: dict[str, set[str]] = defaultdict(set)
        for item in typed:
            by_span[item.span_id].add(item.type_name)
        allowed = {tuple(sorted(item)) for item in root.constraints.identity_compatible}
        output = []
        for index, left in enumerate(spans):
            for right in spans[index + 1:]:
                if left.grounding.normalized_text != right.grounding.normalized_text:
                    continue
                compatible = any(a == b or tuple(sorted((a, b))) in allowed
                                 for a in by_span[left.hypothesis_id] for b in by_span[right.hypothesis_id])
                if compatible:
                    output.append(IdentityHypothesis(digest(("identity", left.hypothesis_id, right.hypothesis_id)),
                                                     left.hypothesis_id, right.hypothesis_id,
                                                     _score(family="identity", root=root, backend=self.revision,
                                                            raw=1.0, lexical=1.0, type_compatibility=1.0)))
        selected = sorted(output, key=lambda item: (-item.score.calibrated, item.hypothesis_id))[:root.limits.maximum_pair_candidates]
        return tuple(sorted(selected, key=lambda item: item.hypothesis_id))


class CompositeBackend:
    """Union deterministic evidence with a learned backend using stable de-duplication."""

    revision = "composite-evidence/1"

    def __init__(self, *backends):
        if not backends:
            raise ValueError("BACKEND_REQUIRED")
        self.backends = backends

    @property
    def fingerprint(self) -> str:
        return digest((self.revision, tuple(item.fingerprint for item in self.backends)))

    def encode(self, source, root):
        return tuple(item.encode(source, root) for item in self.backends)

    @staticmethod
    def _merge(rows):
        best = {}
        for row in rows:
            current = best.get(row.hypothesis_id)
            score = getattr(row, "score", None)
            if current is None or (score and score.calibrated > current.score.calibrated):
                best[row.hypothesis_id] = row
        return tuple(best[key] for key in sorted(best))

    def score_spans(self, source, encodings, root):
        pairs = [backend.score_spans(source, encoding, root)
                 for backend, encoding in zip(self.backends, encodings)]
        self._backend_candidates = pairs
        return self._merge(row for spans, _ in pairs for row in spans), self._merge(row for _, typed in pairs for row in typed)

    def score_relations(self, spans, typed, root):
        pairs = getattr(self, "_backend_candidates", tuple((spans, typed) for _ in self.backends))
        return self._merge(row for backend, (own_spans, own_typed) in zip(self.backends, pairs)
                           for row in backend.score_relations(own_spans, own_typed, root))

    def score_roles(self, edges, spans, typed, root):
        pairs = getattr(self, "_backend_candidates", tuple((spans, typed) for _ in self.backends))
        output = []
        for backend, (own_spans, own_typed) in zip(self.backends, pairs):
            revision = getattr(getattr(backend, "heads", backend), "revision", "")
            own_edges = tuple(item for item in edges if item.score.backend == revision)
            output.extend(backend.score_roles(own_edges, own_spans, own_typed, root))
        return self._merge(output)

    def score_identity(self, spans, typed, root):
        pairs = getattr(self, "_backend_candidates", tuple((spans, typed) for _ in self.backends))
        return self._merge(row for backend, (own_spans, own_typed) in zip(self.backends, pairs)
                           for row in backend.score_identity(own_spans, own_typed, root))
