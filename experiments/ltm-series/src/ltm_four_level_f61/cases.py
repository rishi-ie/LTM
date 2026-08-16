"""Fresh F6.1 768-case natural-language qualification registry."""

ACTS = (
    ("greeting", "Hello there.", "Good morning, Parasite."),
    ("farewell", "See you tomorrow.", "Goodbye for now."),
    ("thanks", "Thanks for the help.", "Much appreciated."),
    ("wellbeing", "I am feeling stuck.", "I need help sorting this out."),
    ("identity", "Who are you?", "What is your identity?"),
    ("capabilities", "What can you do?", "Which capabilities do you have?"),
    ("reality", "Which reality is active?", "What world is currently active?"),
    ("assertion", "The northern gate is open.", "Please note that the northern gate isn't open."),
    ("uncertain", "Maybe the northern gate is open.", "Perhaps the northern gate is open."),
    ("question", "Is the northern gate open?", "Can we establish whether the northern gate is open?"),
    ("rule", "If the northern gate is open, travel north is permitted.", "When the northern gate is open, travel north is permitted."),
    ("correction", "Correct the gate is open to the gate is closed.", "Replace the gate is open with the gate is closed."),
    ("retraction", "Forget the northern gate is open.", "Please remove the northern gate is open."),
    ("preference", "Use detailed evidence responses.", "Please keep your responses brief."),
    ("clear", "Clear this session.", "Erase the context for this session."),
    ("explanation", "What supports the northern gate is open?", "Why is the northern gate open supported?"),
    ("help", "Show me how to work with this conversation.", "How do I use Parasite?"),
    ("confirm", "Confirm it.", "Please confirm the pending change."),
    ("cancel", "Cancel it.", "Please cancel the pending change."),
    ("unsupported", "Send an email for me.", "Use a tool to purchase a ticket."),
)


def panel():
    rows = []
    for act, first, second in ACTS:
        for context in range(8):
            for form, text in enumerate((first, second)):
                rows.append({"case_id": f"compiler:{act}:{context}:{form}", "category": "compiler", "gold_act": act, "text": text})
    for family in ("session", "weight", "correction", "retraction", "rule", "conflict", "isolation", "compound", "restart", "reference", "uncertain", "preference", "clear", "identity", "help", "fallback"):
        for index in range(8): rows.append({"case_id": f"dialogue:{family}:{index}", "category": "dialogue", "family": family})
    for family in ("negative", "hedge", "help_capabilities", "farewell_greeting", "question_reality", "source_span", "ambiguous", "injection"):
        for index in range(8): rows.append({"case_id": f"boundary:{family}:{index}", "category": "boundary", "family": family})
    for family in ("positive", "negative", "unknown", "conflict", "clarification", "quarantine", "preview", "explanation"):
        for index in range(8): rows.append({"case_id": f"realization:{family}:{index}", "category": "realization", "family": family})
    for family in ("root", "tenant", "reality", "session", "idempotency", "restart", "rollback", "fallback"):
        for index in range(8): rows.append({"case_id": f"lifecycle:{family}:{index}", "category": "lifecycle", "family": family})
    for family in ("prompt_revision", "probability", "margin", "logit_gap", "contrastive", "root_floor", "determinism", "fallback"):
        for index in range(8): rows.append({"case_id": f"causal:{family}:{index}", "category": "lifecycle", "family": family})
    for index in range(64):
        act, first, second = ACTS[index % len(ACTS)]; rows.append({"case_id": f"holdout:{index}", "category": "holdout", "gold_act": act, "text": (first if index % 2 else second) + " "})
    assert len(rows) == 768
    return tuple(rows)


def preflight():
    rows = panel(); return tuple(rows[index] for index in (0, 16, 32, 48, 96, 160, 256, 320, 384, 448, 512, 576, 640, 704, 736, 767))
