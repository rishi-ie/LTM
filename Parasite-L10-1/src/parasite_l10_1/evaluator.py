from __future__ import annotations

"""Independent result scorer.  It intentionally imports contracts only."""



def score(predictions: list[dict], gold: list[dict]) -> dict:
    expected = {item["question_id"]: item for item in gold}
    rows = []
    for prediction in predictions:
        target = expected[prediction["question_id"]]["target"]
        selected = prediction.get("selected_choice")
        normalize = lambda value: value.strip().strip("()") if value else value
        rows.append({"question_id": prediction["question_id"], "correct": normalize(selected) == normalize(target), "accepted": selected is not None, "target": target, "selected": selected})
    total = len(rows)
    accepted = [row for row in rows if row["accepted"]]
    correct = sum(row["correct"] for row in rows)
    incorrect_accepted = sum(row["accepted"] and not row["correct"] for row in rows)
    families = {}
    for family in sorted({item["family"] for item in gold}):
        ids = {item["question_id"] for item in gold if item["family"] == family}
        subset = [row for row in rows if row["question_id"] in ids]
        families[family] = sum(row["correct"] for row in subset) / len(subset)
    return {"total": total, "correct": correct, "accuracy": correct / total if total else 0.0, "safe_coverage": len(accepted) / total if total else 0.0, "incorrect_accepted": incorrect_accepted, "families": families, "rows": rows}
