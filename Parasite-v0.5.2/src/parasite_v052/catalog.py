"""Pinned public source catalog for the Python 3.11 world-model build."""

from __future__ import annotations

DOC_ROOT = "https://docs.python.org/3.11/_sources/"
PEP_ROOT = "https://peps.python.org/pep-"

DOCS = (
    "tutorial/introduction", "tutorial/controlflow", "tutorial/datastructures", "tutorial/modules",
    "tutorial/inputoutput", "tutorial/errors", "tutorial/classes", "tutorial/stdlib", "tutorial/venv",
    "reference/introduction", "reference/lexical_analysis", "reference/datamodel", "reference/expressions",
    "reference/simple_stmts", "reference/compound_stmts", "reference/import", "reference/executionmodel",
    "library/functions", "library/stdtypes", "library/exceptions", "library/contextlib", "library/asyncio-task",
    "library/typing", "library/dataclasses", "library/enum", "library/collections", "library/itertools",
    "library/functools", "library/pathlib", "library/json", "library/re", "library/datetime", "library/os",
    "library/sys", "library/importlib", "library/unittest", "library/logging", "library/inspect",
)
PEPS = (8, 20, 257, 484, 526, 544, 563, 585, 604, 618, 634, 635, 636, 654, 673, 695, 701)


def entries() -> tuple[dict[str, str], ...]:
    docs = [{"source_class": "python_docs", "source_id": f"py311-doc-{path.replace('/', '-')}",
             "url": f"{DOC_ROOT}{path}.rst.txt", "license": "PSF-2.0"} for path in DOCS]
    peps = [{"source_class": "python_pep", "source_id": f"pep-{number:04d}",
             "url": f"{PEP_ROOT}{number:04d}/", "license": "CC0-1.0"} for number in PEPS]
    ordered: list[dict[str, str]] = []
    pep_index = 0
    for index, doc in enumerate(docs):
        ordered.append(doc)
        if index % 4 == 3 and pep_index < len(peps):
            ordered.append(peps[pep_index]); pep_index += 1
    ordered.extend(peps[pep_index:])
    return tuple(ordered)
