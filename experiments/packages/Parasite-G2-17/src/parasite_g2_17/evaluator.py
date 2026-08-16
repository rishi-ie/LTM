from __future__ import annotations


def exact(case: dict, prediction: dict) -> bool:
    return case["disposition"] == prediction["disposition"] and case["anchors"] == prediction["anchors"] and case["relations"] == prediction["relations"]
