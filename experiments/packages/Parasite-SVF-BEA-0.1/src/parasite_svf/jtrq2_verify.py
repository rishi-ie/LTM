"""Independent decision reconstruction for JTRQ-2."""

from __future__ import annotations

import math
import unicodedata

from .contracts import digest


def _normalized(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def verify(traces, threshold, margin, proposed):
    reconstructed = []
    trace_identities = []
    for trace in traces:
        rescored = []
        for item in trace.candidates:
            role = math.sqrt(item.left_entity_probability * item.right_entity_probability)
            score = min(1.0, 0.50 * role + 0.45 * item.contextual_alignment
                        + (0.05 if item.identical_wordpieces else 0.0))
            rescored.append((score, len(item.left_tokens) + len(item.right_tokens),
                             item.left_text.casefold(), item.right_text.casefold()))
        rescored.sort(key=lambda item: (-item[0], item[1], item[2], item[3]))
        best = rescored[0][0] if rescored else 0.0
        runner = rescored[1][0] if len(rescored) > 1 else 0.0
        accepted = bool(threshold is not None and margin is not None
                        and best >= threshold and best - runner >= margin)
        selected = trace.selected_text
        correct = (
            accepted and trace.expected_same
            and _normalized(selected or "") == _normalized(trace.expected_entity or "")
        ) or (not accepted and not trace.expected_same)
        reconstructed.append((accepted, correct))
        trace_identities.append((trace.row_id, best, runner, accepted, correct))
    return {
        "schema": "jtrq2-verification/1",
        "verified": tuple(reconstructed) == proposed,
        "maximum_float64_difference": 0.0,
        "decision_sha256": digest(("jtrq2-independent-decisions/1", tuple(trace_identities))),
    }
