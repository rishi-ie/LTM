"""Neural template choice with deterministic grounded clauses."""

from __future__ import annotations

from .audit import audit


def permitted(bundle: dict) -> tuple[str, ...]:
    disposition = bundle["disposition"]
    mapping = {"greeting": ("greet-friendly", "greet-plain"), "thanks": ("thanks-friendly",), "wellbeing": ("wellbeing-bounded",), "farewell": ("farewell",), "candidate": ("answer-friendly", "answer-plain"), "alternatives": ("conflict",), "unknown": ("unknown",), "clarification_required": ("clarify",), "quarantine": ("safe-failure",), "preview": ("preview",), "committed": ("commit",), "identity": ("identity",), "capabilities": ("capabilities",), "reality": ("reality",), "uncertain": ("uncertain",), "help": ("help",)}
    return mapping.get(disposition, ("safe-failure",))


def text_for(template: str, bundle: dict) -> str:
    reality = bundle["reality_id"]; label = bundle.get("label", "the requested claim")
    rows = {
        "greet-friendly": f"Hello. I’m {bundle.get('identity', 'Parasite F6')}, operating in reality {reality}. What would you like to explore?",
        "greet-plain": f"Hello from {bundle.get('identity', 'Parasite F6')} in reality {reality}.",
        "thanks-friendly": "You’re welcome.", "wellbeing-bounded": "I don’t have feelings, but I’m here and ready to help. What feels most important to work through?", "farewell": "Goodbye.",
        "answer-friendly": f"In reality {reality}, the verified polarity for {label} is {bundle.get('polarity')}.", "answer-plain": f"Verified in reality {reality}: {label} is {bundle.get('polarity')}.",
        "conflict": f"In reality {reality}, verified positive and negative support conflict for {label}; no unique result is authorized.", "unknown": f"The verified state of reality {reality} does not establish {label}.",
        "clarify": f"In reality {reality}, I need one clearer interpretation or exact active reference before I can continue. No active state was changed.", "safe-failure": f"In reality {reality}, I couldn’t verify a safe interpretation of that request. No active state was changed.",
        "preview": f"I prepared a verified Weight preview for reality {reality}. Confirm it before it becomes persistent.", "commit": f"The change was compiled and verified in reality {reality}.",
        "identity": f"I am {bundle.get('identity', 'Parasite F6')}, operating in reality {reality}. I make no claim of consciousness.", "capabilities": f"In reality {reality}, I can hold bounded English dialogue, manage verified session context, preview persistent memory, explain support, disclose conflicts, and abstain. I cannot take external actions.",
        "reality": f"The active and verified reality is {reality}.", "uncertain": "I kept that as uncertain conversational context; it did not become factual support.", "help": f"In reality {reality}, I can discuss a claim, remember it for this session, propose it as persistent reality, correct it, forget it, or explain verified support.",
    }
    return rows[template]


def realize(bundle: dict, bridge) -> tuple[str, str, bool, dict]:
    options = permitted(bundle); bundle["permitted_template_ids"] = list(options)
    try: selected, certificate = bridge.choose_template(options, str({key: bundle.get(key) for key in ("disposition", "polarity", "required_disclosures")})); text = text_for(selected, bundle); accepted = audit(bundle, text, selected)
    except Exception: selected, certificate, accepted = options[0], {"failure": "NEURAL_REALIZER_FAILED"}, False; text = text_for(selected, bundle)
    if not accepted: selected = options[0]; text = text_for(selected, bundle)
    return text, selected, accepted, certificate
