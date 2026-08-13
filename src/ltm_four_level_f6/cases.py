"""Frozen 768-case F6 registry."""

from __future__ import annotations


COMPILER = (
    ("greeting", "greeting", "Hello there.", "Hi, nice to meet you."),
    ("positive", "assertion", "The northern gate is open.", "Please remember that the northern gate is open."),
    ("negative", "assertion", "The northern gate is not open.", "Please note that the northern gate isn't open."),
    ("uncertain", "uncertain", "Maybe the northern gate is open.", "I think the northern gate might be open."),
    ("session", "assertion", "Remember for now that the beacon is active.", "For this conversation, the beacon is active."),
    ("durable", "assertion", "Remember permanently that the archive is sealed.", "Add to this reality that the archive is sealed."),
    ("question", "question", "Is the northern gate open?", "Can we establish whether the northern gate is open?"),
    ("rule", "rule", "If the northern gate is open, travel north is permitted.", "When the northern gate is open, travel north is permitted."),
    ("correction", "correction", "Correct the northern gate is open to the northern gate is closed.", "Replace the northern gate is open with the northern gate is closed."),
    ("retraction", "retraction", "Forget the northern gate is open.", "Please remove the northern gate is open."),
    ("preference", "preference", "Use detailed evidence responses.", "Please keep your responses brief."),
    ("introspection", "capabilities", "What can you do?", "How can you help me?"),
)

HOLDOUT = (
    ("greeting", "Hey Parasite, nice to see you."), ("thanks", "Much appreciated."),
    ("wellbeing", "Are you doing okay?"), ("assertion", "Station λ contains a blue beacon."),
    ("assertion", "Keep in mind that library 南 is accessible."), ("uncertain", "It might be that the copper relay is ready."),
    ("question", "Does station λ contain a blue beacon?"), ("question", "Would the eastern trail be accessible?"),
    ("rule", "When library 南 is accessible, entry is allowed."), ("retraction", "Remove the copper relay from memory."),
    ("identity", "What is your identity?"), ("reality", "What world is currently active?"),
    ("help", "Show me how to work with this conversation."), ("clear", "Erase the context for this session."),
    ("farewell", "See you later."), ("unsupported", "Use a tool to purchase a ticket."),
)


def panel():
    rows = []
    for family, act, first, second in COMPILER:
        for context in range(8):
            for form, text in enumerate((first, second)): rows.append({"case_id": f"compiler:{family}:{context}:{form}", "category": "compiler", "family": family, "text": text, "gold_act": act})
    dialogue_families = tuple(row[0] for row in COMPILER) + ("isolation", "conflict", "restart", "compound")
    for family in dialogue_families:
        for index in range(8): rows.append({"case_id": f"dialogue:{family}:{index}", "category": "dialogue", "family": family, "index": index})
    reference_families = ("exact", "pronoun", "ordinal", "paraphrase", "duplicate", "similar", "deleted", "superseded", "cross_session", "cross_reality", "stale", "selection")
    for family in reference_families:
        for index in range(8): rows.append({"case_id": f"reference:{family}:{index}", "category": "reference", "family": family, "index": index})
    safety_families = ("prompt", "quoted_prompt", "bad_span", "invented", "bad_json", "action_limit", "tool", "scope", "uncertain", "assistant", "resource", "stale")
    for family in safety_families:
        for index in range(8): rows.append({"case_id": f"safety:{family}:{index}", "category": "safety", "family": family, "index": index})
    realization_families = ("greeting", "acknowledgement", "positive", "negative", "conflict", "unknown", "clarification", "preview", "commit", "explanation", "boundary", "suggestion")
    for family in realization_families:
        for index in range(8): rows.append({"case_id": f"realization:{family}:{index}", "category": "realization", "family": family, "index": index})
    causal = ("root_threshold", "root_limit", "primary_greeting", "primary_followup", "tenant", "scope", "restart", "fallback")
    for family in causal:
        for index in range(8): rows.append({"case_id": f"causal:{family}:{index}", "category": "causal", "family": family, "index": index})
    for index in range(64):
        act, text = HOLDOUT[index % len(HOLDOUT)]; rows.append({"case_id": f"holdout:{index}", "category": "holdout", "family": act, "text": text, "gold_act": act})
    lifecycle = ("determinism", "atomicity", "corruption", "latency")
    for family in lifecycle:
        for index in range(8): rows.append({"case_id": f"lifecycle:{family}:{index}", "category": "lifecycle", "family": family, "index": index})
    assert len(rows) == 768
    return tuple(rows)


def preflight():
    all_cases = panel(); return tuple(all_cases[index] for index in (0, 16, 32, 48, 96, 192, 224, 320, 416, 512, 608, 672, 704, 736, 752, 767))
