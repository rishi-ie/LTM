"""Independent representation scorer; it never imports the runtime compiler."""
from __future__ import annotations

from .contracts import RawCase


def exact(case: RawCase, prediction: dict) -> bool:
    return prediction["disposition"] == case.disposition and prediction["anchors"] == [item.__dict__ if False else {"element_id": item.element_id, "value": item.value, "kind": item.kind, "source_start": item.source_start, "source_end": item.source_end} for item in case.anchors] and prediction["relations"] == [{"operator": item.operator, "ports": [list(port) for port in item.ports], "source_start": item.source_start, "source_end": item.source_end, "polarity": item.polarity, "modality": item.modality, "quoted": item.quoted} for item in case.relations]
