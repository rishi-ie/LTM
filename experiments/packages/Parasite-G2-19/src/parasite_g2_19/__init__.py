"""Isolated G2.19 attention-causal compiler experiment."""

from .compiler import commit_paragraph, compile_paragraph
from .contracts import ParagraphRequest

__all__ = ["ParagraphRequest", "commit_paragraph", "compile_paragraph"]
