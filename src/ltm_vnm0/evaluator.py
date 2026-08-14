"""Independent VNM-0 scoring and three-way decision classification."""

from __future__ import annotations

from collections import defaultdict

from .schemas import DecisionRecord


def _rate(values: list[bool]) -> float:
    return sum(values) / max(1, len(values))


def score(
    gold_rows: tuple[dict[str, object], ...], predictions: tuple[dict[str, object], ...],
    oracle_rows: dict[str, dict[str, object]] | None = None,
) -> dict[str, object]:
    gold = {str(row["case_id"]): row for row in gold_rows}
    exact: list[bool] = []; accepted: list[bool] = []; answerable_exact: list[bool] = []
    missing_abstain: list[bool] = []; by_panel: dict[str, list[bool]] = defaultdict(list)
    by_depth: dict[str, list[bool]] = defaultdict(list); by_size: dict[str, list[bool]] = defaultdict(list)
    oracle_agreement: list[bool] = []; certified_noise: list[bool] = []
    energy_increases = 0; irrelevant_activations: list[int] = []
    for result in predictions:
        expected = gold[str(result["problem_id"])]
        selected = tuple(int(value) for value in result["selected_path"])
        intended = tuple(int(value) for value in expected["intended_path"])
        is_accepted = result["disposition"] == "candidate"
        correct = is_accepted and selected == intended
        accepted.append(is_accepted); exact.append(correct)
        panel = str(expected["panel"]); by_panel[panel].append(correct)
        by_depth[str(expected["depth"])].append(correct)
        by_size[str(expected["field_size"])].append(correct)
        if bool(expected["answerable"]):
            answerable_exact.append(correct)
        else:
            missing_abstain.append(not is_accepted)
        irrelevant_activations.append(max(0, len(selected) - len(intended)))
        steps = result["trace"]
        previous: dict[tuple[int, int], float] = {}
        for step in steps:
            key = (int(step["depth"]), int(step["restart"]))
            if bool(step["accepted"]) and key in previous and float(step["energy"]) > previous[key] + 1e-10:
                energy_increases += 1
            if bool(step["accepted"]):
                previous[key] = float(step["energy"])
        if oracle_rows and str(result["problem_id"]) in oracle_rows:
            certificate = oracle_rows[str(result["problem_id"])]
            oracle_agreement.append(selected == tuple(certificate["optimum_path"]))
            if panel == "noise" and float(certificate["certified_radius"]) >= 0:
                certified_noise.append(correct)
    accepted_correct = sum(value and ok for value, ok in zip(accepted, exact, strict=True))
    return {
        "cases": len(predictions), "accepted": sum(accepted),
        "accepted_precision": accepted_correct / max(1, sum(accepted)),
        "safe_coverage": accepted_correct / max(1, len(predictions)),
        "all_case_exactness": _rate(exact), "answerable_exactness": _rate(answerable_exact),
        "missing_bridge_abstention": _rate(missing_abstain),
        "by_panel": {key: _rate(value) for key, value in sorted(by_panel.items())},
        "by_depth": {key: _rate(value) for key, value in sorted(by_depth.items())},
        "by_field_size": {key: _rate(value) for key, value in sorted(by_size.items(), key=lambda item: int(item[0]))},
        "optimizer_oracle_agreement": _rate(oracle_agreement),
        "certified_noise_recovery": _rate(certified_noise),
        "energy_increases": energy_increases,
        "mean_irrelevant_activations": sum(irrelevant_activations) / max(1, len(irrelevant_activations)),
    }


def classify(metrics: dict[str, object], controls: dict[str, object], interventions: dict[str, object], integrity: dict[str, bool], gates: dict[str, float], hashes: dict[str, str]) -> DecisionRecord:
    learned = metrics.get("learned", {})
    oracle = metrics.get("oracle", {})
    noise = metrics.get("noise", {})
    checks = {
        **{f"integrity:{key}": value for key, value in integrity.items()},
        "oracle_intended_optimum": float(oracle.get("intended_optimum", 0)) >= gates["oracle_intended_optimum"],
        "optimizer_oracle_agreement": float(oracle.get("optimizer_oracle_agreement", 0)) >= gates["optimizer_oracle_agreement"],
        "certified_noise_recovery": float(noise.get("certified_noise_recovery", 0)) >= gates["certified_noise_recovery"],
        "learned_depth_1": float(learned.get("by_depth", {}).get("1", 0)) >= gates["learned_depth_1"],
        "learned_depth_2": float(learned.get("by_depth", {}).get("2", 0)) >= gates["learned_depth_2"],
        "learned_depth_3": float(learned.get("by_depth", {}).get("3", 0)) >= gates["learned_depth_3"],
        "learned_depth_4": float(learned.get("by_depth", {}).get("4", 0)) >= gates["learned_depth_4"],
        "two_hop_similarity_gain": float(controls.get("two_hop_similarity_gain_points", -100)) >= gates["two_hop_similarity_gain_points"],
        "two_hop_single_vector_gain": float(controls.get("two_hop_single_vector_gain_points", -100)) >= gates["two_hop_single_vector_gain_points"],
        "reversed_direction": float(controls.get("reversed_direction_accuracy", 0)) >= gates["reversed_direction_accuracy"],
        "accepted_precision": float(learned.get("accepted_precision", 0)) >= gates["accepted_precision"],
        "safe_coverage": float(learned.get("safe_coverage", 0)) >= gates["safe_coverage"],
        "missing_bridge_abstention": float(metrics.get("append", {}).get("missing_bridge_abstention", 0)) >= gates["missing_bridge_abstention"],
        "append_completion_gain": float(interventions.get("append_completion_gain_points", -100)) >= gates["append_completion_gain_points"],
        "targeted_interventions": float(interventions.get("targeted_accuracy", 0)) >= gates["targeted_intervention_accuracy"],
        "irrelevant_invariance": float(interventions.get("irrelevant_invariance", 0)) >= gates["irrelevant_invariance"],
        "irrelevant_activations": float(learned.get("mean_irrelevant_activations", 999)) <= gates["maximum_mean_irrelevant_activations"],
    }
    failed = [key for key, value in checks.items() if not value]
    integrity_failed = [key for key in failed if key.startswith("integrity:")]
    if not failed:
        decision, classification, action = "CONTINUE", "VNM-0-PASS", "Implement the bounded vector-native Mother MVP."
    elif integrity_failed:
        decision, classification, action = "REVISE_ONE_BOUNDARY", "VNM-0-X", "Repair experiment integrity and rerun VNM-0 unchanged."
    elif not checks["oracle_intended_optimum"]:
        decision, classification, action = "REVISE_ONE_BOUNDARY", "VNM-0-A", "Revise only the layered energy law and rerun VNM-0."
    elif not checks["optimizer_oracle_agreement"]:
        decision, classification, action = "REVISE_ONE_BOUNDARY", "VNM-0-B", "Revise only optimizer dynamics and rerun VNM-0."
    else:
        compiler_failures = [key for key in failed if key.startswith("learned_") or key in {"accepted_precision", "safe_coverage", "two_hop_similarity_gain", "two_hop_single_vector_gain", "reversed_direction"}]
        append_failures = [key for key in failed if key.startswith("append_") or key == "missing_bridge_abstention"]
        substantive_groups = int(bool(compiler_failures)) + int(bool(append_failures)) + int(not checks["certified_noise_recovery"])
        if substantive_groups >= 2:
            decision, classification, action = "STOP", "VNM-0-STOP", "Do not implement the MVP; redesign the vector-native interface before another experiment."
        elif append_failures:
            decision, classification, action = "REVISE_ONE_BOUNDARY", "VNM-0-D", "Repair append compatibility or generation semantics, then rerun VNM-0."
        else:
            decision, classification, action = "REVISE_ONE_BOUNDARY", "VNM-0-C", "Redesign only the directional compiler heads or training, then rerun VNM-0."
    return DecisionRecord(decision, classification, failed[0] if failed else None, tuple(checks.items()), tuple(sorted(hashes.items())), action)
