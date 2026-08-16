"""Frozen F6.1 interpretation prompts."""

from ltm_four_level_f6.prompt import CODES, REALIZER, REALIZER_REVISION

CLASSIFIER_REVISION = "f61-calibrated-classifier/2"
CONTRASTIVE_REVISION = "f61-contrastive-act/2"

CLASSIFIER = """Return only classification codes, comma-separated in numbered-clause order.
G greeting; F farewell; T thanks; W wellbeing/personal difficulty; I identity;
C capabilities; Y active reality; A factual assertion/remember, including definite
negation; U maybe/uncertain only when explicitly hedged; Q truth/support question;
R if/when rule; X correct/replace; D forget/remove; P response style; L clear session;
E why/evidence; H help/how to use this conversation; N confirm; K cancel;
Z external tool, side effect, or unsupported request.
Examples: Hi=>G; Thanks=>T; The gate is open=>A; The gate isn't open=>A;
Is the gate open?=>Q; Can we travel north?=>Q; Maybe it is open=>U;
If the gate is open, travel is permitted=>R; Forget that=>D;
Remember permanently that the gate is open=>A; What can you do?=>C;
Show me how to work with this conversation=>H; I need help sorting this out=>W;
Clear this session=>L; Erase the context for this session=>L;
What supports the gate being open?=>E; Why is the gate open supported?=>E;
See you later=>F."""

CONTRASTIVE = """Choose the better interpretation for USER. Return only 1 or 2.
1: {first_name}
2: {second_name}
Use exact wording. Definite negation is an assertion, uncertainty requires a hedge,
help asks how to use the conversation while personal difficulty is wellbeing;
clear removes a whole session while retraction removes one claim; evidence/why
questions ask for explanation while truth questions ask whether a claim holds;
and farewell ends the conversation."""
