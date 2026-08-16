from __future__ import annotations

from .contracts import (
    BookFactor,
    BookField,
    BookMumbrane,
    BookQuestion,
    BookResult,
    Frontier,
    digest,
)


def build_fixture(*, mumbrane_count: int = 10_000) -> tuple[BookField, tuple[BookQuestion, ...]]:
    """Deterministic development fixture; never a substitute for protected B5 data."""
    if mumbrane_count < 10_000:
        raise ValueError("B5_FIELD_TOO_SMALL")
    mumbranes: list[BookMumbrane] = []
    factors: list[BookFactor] = []
    clamps: list[str] = []
    for chain in range(100):
        section = f"section-{chain:03d}"
        for depth in range(21):
            item_id = f"term-{chain:03d}-{depth:02d}"
            mumbranes.append(BookMumbrane(item_id, section, f"Opaque term {chain}:{depth}", "fact", "opaque-book"))
            if depth == 0:
                clamps.append(item_id)
            else:
                factors.append(BookFactor(f"factor-{chain:03d}-{depth:02d}", section, (f"term-{chain:03d}-{depth - 1:02d}",), item_id, 1))
        if chain < 20:
            factors.append(BookFactor(f"opposition-{chain:03d}", section, (f"term-{chain:03d}-00",), f"term-{chain:03d}-20", -1))
    while len(mumbranes) + len(factors) < mumbrane_count:
        index = len(mumbranes)
        mumbranes.append(BookMumbrane(f"padding-{index:05d}", "padding", f"Opaque padding {index}", "opaque", "opaque-book"))
    field_hash = digest([mumbranes, factors, clamps, (), "b5", "textbook"])
    field = BookField(tuple(mumbranes), tuple(factors), tuple(clamps), (), field_hash)
    questions: list[BookQuestion] = []
    categories = (("direct", 300, 0), ("depth-1-3", 300, 3), ("depth-4-10", 240, 10), ("depth-11-20", 120, 20))
    index = 0
    for category, count, depth in categories:
        for offset in range(count):
            chain = 50 + ((index + offset) % 50)
            actual_depth = 0 if depth == 0 else 1 + ((index + offset) % depth)
            if category == "depth-4-10":
                actual_depth = 4 + ((index + offset) % 7)
            elif category == "depth-11-20":
                actual_depth = 11 + ((index + offset) % 10)
            questions.append(BookQuestion(f"q-{len(questions):04d}", f"term-{chain:03d}-{actual_depth:02d}", category, "true", actual_depth))
        index += count
    for offset in range(120):
        questions.append(BookQuestion(f"q-{len(questions):04d}", f"term-{offset % 20:03d}-20", "contradiction-scope-time", "inconsistent", 20))
    for offset in range(120):
        questions.append(BookQuestion(f"q-{len(questions):04d}", f"padding-{2100 + offset:05d}", "unanswerable", "unknown", 0))
    return field, tuple(questions)


def route(field: BookField, question: BookQuestion, *, maximum_mumbranes: int = 512) -> Frontier:
    if question.tenant_id != field.tenant_id or question.reality_id != field.reality_id:
        members: tuple[str, ...] = ()
        factors: tuple[str, ...] = ()
        return Frontier(members, factors, True, digest([field.field_hash, question.question_id, members, factors, True]))
    by_id = {row.mumbrane_id: row for row in field.mumbranes}
    target = by_id.get(question.target_id)
    if target is None:
        return Frontier((), (), True, digest([field.field_hash, question.question_id, (), ()]))
    # Derive the smallest complete backward closure.  Section membership is a
    # routing hint, not permission to treat every member as decisive.
    needed = {question.target_id}
    selected_factors: set[str] = set()
    changed = True
    while changed:
        changed = False
        for factor in field.factors:
            if factor.section_id != target.section_id or factor.outcome_id not in needed:
                continue
            if factor.factor_id not in selected_factors:
                selected_factors.add(factor.factor_id)
                before = len(needed)
                needed.update(factor.premise_ids)
                changed = changed or len(needed) != before
    members = tuple(sorted(needed))
    factors = tuple(sorted(selected_factors))
    complete = len(members) + len(factors) <= maximum_mumbranes
    if not complete:
        members, factors = (), ()
    return Frontier(members, factors, complete, digest([field.field_hash, question.question_id, members, factors, complete]))


def solve(field: BookField, question: BookQuestion, *, frontier: Frontier | None = None, maximum_sweeps: int = 64, policy: bool = True) -> BookResult:
    selected = frontier or Frontier(tuple(row.mumbrane_id for row in field.mumbranes), tuple(row.factor_id for row in field.factors), True, digest("full"))
    if frontier is not None:
        expected_frontier_hash = digest([field.field_hash, question.question_id, selected.mumbrane_ids, selected.factor_ids, selected.complete])
        if expected_frontier_hash != selected.certificate_hash:
            return BookResult(question.question_id, "incomplete_coverage", (), (), (), 0, field.field_hash, selected.certificate_hash, digest("invalid-frontier"))
    if not selected.complete:
        return BookResult(question.question_id, "incomplete_coverage", (), (), (), 0, field.field_hash, selected.certificate_hash, digest("incomplete"))
    members = set(selected.mumbrane_ids)
    factor_ids = set(selected.factor_ids)
    positive = set(field.positive_clamps) & members
    negative = set(field.negative_clamps) & members
    used: set[str] = set()
    sweeps = 0
    for sweep in range(maximum_sweeps):
        before = (frozenset(positive), frozenset(negative))
        next_positive = set(positive)
        next_negative = set(negative)
        for factor in field.factors:
            polarities = factor.premise_polarities or (1,) * len(factor.premise_ids)
            premises_satisfied = all(
                premise in (before[0] if polarity > 0 else before[1])
                for premise, polarity in zip(factor.premise_ids, polarities)
            )
            if factor.factor_id not in factor_ids or not premises_satisfied:
                continue
            if not policy and sweep > 0:
                continue
            (next_positive if factor.outcome_polarity > 0 else next_negative).add(factor.outcome_id)
            used.add(factor.factor_id)
        positive, negative = next_positive, next_negative
        sweeps = sweep + 1
        if before == (frozenset(positive), frozenset(negative)):
            break
    target_positive = question.target_id in positive
    target_negative = question.target_id in negative
    disposition = "inconsistent" if target_positive and target_negative else "true" if target_positive else "false" if target_negative else "unknown"
    certificate = digest([field.field_hash, question.question_id, sorted(positive), sorted(negative), sorted(used), selected.certificate_hash])
    return BookResult(question.question_id, disposition, tuple(sorted(positive)), tuple(sorted(negative)), tuple(sorted(used)), sweeps, field.field_hash, selected.certificate_hash, certificate)
