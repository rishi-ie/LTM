"""G2.20 source-faithful proposition compiler."""

from .compiler import compile_paragraph
from .contracts import ParagraphCompilation, ParagraphRequest

__all__ = ["ParagraphCompilation", "ParagraphRequest", "compile_paragraph"]
