"""Small, auditable parser for the FOLIO formula notation.

This module deliberately describes syntax separately from the runtime fragment.
Parsing a formula must not be mistaken for being able to execute it safely.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


class FormulaError(ValueError):
    pass


@dataclass(frozen=True)
class Formula:
    op: str
    value: str | None = None
    args: tuple[Formula, ...] = ()

    def canonical(self) -> str:
        if self.op == "atom":
            return self.value or ""
        if self.op in {"forall", "exists"}:
            return f"{self.op}({self.value},{self.args[0].canonical()})"
        return f"{self.op}({','.join(arg.canonical() for arg in self.args)})"


_TOKENS = re.compile(r"\s*(∀|∃|¬|∧|∨|→|↔|⊕|\(|\)|,|[A-Za-z_][A-Za-z0-9_]*|.)")
_PRECEDENCE = {"↔": 1, "→": 2, "⊕": 3, "∨": 4, "∧": 5}
_OP = {"↔": "iff", "→": "implies", "⊕": "xor", "∨": "or", "∧": "and"}


def _tokenize(text: str) -> list[str]:
    text = text.strip().replace("~", "¬")
    values = [match.group(1) for match in _TOKENS.finditer(text)]
    if not values or values[-1] == "":
        raise FormulaError("empty_formula")
    if any(value and not value.isspace() and value == "?" for value in values):
        raise FormulaError("invalid_character")
    return values


class _Parser:
    def __init__(self, tokens: list[str]):
        self.tokens = tokens
        self.index = 0

    def take(self) -> str:
        if self.index >= len(self.tokens):
            raise FormulaError("unexpected_end")
        item = self.tokens[self.index]
        self.index += 1
        return item

    def peek(self) -> str | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def expression(self, minimum: int = 0) -> Formula:
        left = self.prefix()
        while self.peek() in _PRECEDENCE and _PRECEDENCE[self.peek()] >= minimum:
            token = self.take()
            precedence = _PRECEDENCE[token]
            # implication is right associative; all other binary forms are left.
            right = self.expression(precedence if token == "→" else precedence + 1)
            left = Formula(_OP[token], args=(left, right))
        return left

    def prefix(self) -> Formula:
        token = self.take()
        if token == "¬":
            return Formula("not", args=(self.prefix(),))
        if token in {"∀", "∃"}:
            variable = self.take()
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", variable):
                raise FormulaError("invalid_binding")
            # FOLIO frequently writes a harmless leading universal binder without
            # parentheses: "∀x P(a)".  It is kept syntactically explicit.
            return Formula("forall" if token == "∀" else "exists", variable, (self.expression(),))
        if token == "(":
            nested = self.expression()
            if self.take() != ")":
                raise FormulaError("missing_close_paren")
            return nested
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token):
            raise FormulaError("expected_atom")
        if self.peek() != "(":
            return Formula("atom", token)
        self.take()
        arguments: list[str] = []
        while self.peek() != ")":
            argument = self.take()
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", argument):
                raise FormulaError("invalid_term")
            arguments.append(argument)
            if self.peek() == ",":
                self.take()
            elif self.peek() != ")":
                raise FormulaError("invalid_argument_separator")
        self.take()
        return Formula("atom", f"{token}({','.join(arguments)})")


def parse(text: str) -> Formula:
    parser = _Parser(_tokenize(text))
    formula = parser.expression()
    if parser.peek() is not None:
        raise FormulaError("trailing_tokens")
    return formula


def supported_reason(formula: Formula) -> str | None:
    """Return a precise non-executable reason, or ``None`` for Horn-safe forms."""
    if formula.op == "forall":
        # FOLIO's leading binder is valid, but generic rule instantiation is only
        # implemented for a universally quantified implication/conjunction body.
        body = formula.args[0]
        if body.op == "atom" and formula.value not in (body.value or ""):
            return None
        if body.op != "implies":
            return "universal_non_rule"
        return _horn_rule_reason(body)
    if formula.op in {"exists", "or", "xor", "iff"}:
        return f"unsupported_{formula.op}"
    if formula.op == "implies":
        return _horn_rule_reason(formula)
    if _literal(formula) is not None:
        return None
    return f"unsupported_{formula.op}"


def _horn_rule_reason(formula: Formula) -> str | None:
    left, right = formula.args
    if _literal(right) is None:
        return "nonliteral_rule_head"
    if not _conjunction_literals(left):
        return "nonliteral_rule_body"
    return None


def _literal(formula: Formula) -> Formula | None:
    if formula.op == "atom":
        return formula
    if formula.op == "not" and formula.args[0].op == "atom":
        return formula
    return None


def _conjunction_literals(formula: Formula) -> list[Formula] | None:
    literal = _literal(formula)
    if literal is not None:
        return [literal]
    if formula.op != "and":
        return None
    left = _conjunction_literals(formula.args[0])
    right = _conjunction_literals(formula.args[1])
    return None if left is None or right is None else left + right
