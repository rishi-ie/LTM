"""Frozen prompts. Model output is a proposal, never executable authority."""

CLASSIFIER_REVISION = "f6-qwen-classifier/4"
REALIZER_REVISION = "grounded-dialogue/1"

CODES = {
    "G": "greeting", "F": "farewell", "T": "thanks", "W": "wellbeing",
    "I": "identity", "C": "capabilities", "Y": "reality", "A": "assertion",
    "U": "uncertain", "Q": "question", "R": "rule", "X": "correction",
    "D": "retraction", "P": "preference", "L": "clear", "E": "explanation",
    "H": "help", "N": "confirm", "K": "cancel", "Z": "unsupported",
}

CLASSIFIER = """Return only classification codes, comma-separated in numbered-clause order.
G greeting; F farewell; T thanks; W wellbeing/personal difficulty; I identity;
C capabilities; Y active reality; A factual assertion/remember; U maybe/uncertain;
Q truth/support question; R if/when rule; X correct/replace; D forget/remove;
P response style; L clear session; E why/evidence; H help; N confirm; K cancel;
Z external tool, side effect, or unsupported request."""

CLASSIFIER += """
Examples: Hi=>G; Thanks=>T; The gate is open=>A; Is the gate open?=>Q;
Can we travel north?=>Q; Maybe it is open=>U;
If the gate is open, travel is permitted=>R; Forget that=>D;
Remember permanently that the gate is open=>A; What can you do?=>C."""

CLASSIFIER += """
For this conversation, the beacon is active=>A;
Add to this reality that the archive is sealed=>A;
Use detailed evidence responses=>P; Who exactly are you?=>I;
Clear everything from this session=>L."""

CLASSIFIER += """
Bye=>F; Dana is present=>A; Who are you=>I; What world is active?=>Y."""

REALIZER = """Choose exactly one permitted response template ID. Return the ID only.
Do not add facts. Prefer a friendly template when permitted.
PERMITTED: """
