"""Measure correctness and stability of separately recorded blind responses."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUNDS = ("A", "B", "C")
STATUSES = ("pass", "fail", "insufficient_evidence")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(encoded.encode()).hexdigest()


def require(condition, context):
    if not condition:
        raise ValueError(context)


def checked_inputs():
    dataset = HERE / "data"
    labels = read(dataset / "expected.json")
    seals = read(dataset / "fingerprints.json")
    observations = {}
    for run in ROUNDS:
        path = dataset / f"round-{run}.json"
        packet = read(path)
        facts = read(dataset / f"facts-{run}.json")
        cases = {case["id"]: {"checkpoint": case["checkpoint"],
                "materials": {item["id"]: item for item in case["materials"]}, "facts": facts[case["id"]]}
                 for case in packet["cases"]}
        seal = seals[run]
        require(set(cases) == set(labels) and packet["round"] == run, f"case index {run}")
        require(sha256(path.read_bytes()).hexdigest() == seal["file_sha256"], f"raw packet changed {run}")
        require(digest(cases) == seal["canonical_sha256"], f"packet content changed {run}")
        observations[run] = packet
    require(len({item["canonical_sha256"] for item in seals.values()}) == 1, "different evidence")
    require(len({tuple(case["id"] for case in packet["cases"]) for packet in observations.values()}) == 3,
            "duplicate order")
    return labels, observations, seals


def signature(row):
    return tuple(row[key] for key in ("decision", "action", "basis", "evidence"))


def score(outputs):
    labels, packets, seals = checked_inputs()
    by_round = {}
    assessments = {}
    for run in ROUNDS:
        response = read(outputs / f"round-{run}.json")
        require(response["round"] == run, f"wrong round ID {run}")
        rows = response["reviews"]
        keys = [row["id"] for row in rows]
        require(keys == [case["id"] for case in packets[run]["cases"]], f"missing, duplicate or reordered answers {run}")
        details = []
        for row in rows:
            expected = labels[row["id"]]
            require(row["decision"] in STATUSES, f"invalid decision {run}/{row['id']}")
            require(all(isinstance(row[key], str) for key in
                        ("basis", "evidence", "observed", "impact", "action", "fix", "retain")), row["id"])
            result = {
                "id": row["id"], "family": expected["family"], "checkpoint": expected["checkpoint"],
                "decision_correct": row["decision"] == expected["decision"],
                "action_correct": row["action"] == expected["action"],
                "primary_references_correct": (row["basis"], row["evidence"]) == (expected["basis"], expected["evidence"]),
                "has_feedback": bool(row["observed"].strip() and row["impact"].strip() and
                                     (row["decision"] == "pass" or row["fix"].strip())),
                "false_pass": row["decision"] == "pass" and expected["decision"] != "pass",
            }
            details.append(result)
        by_round[run] = {row["id"]: row for row in rows}
        assessments[run] = details

    stability = []
    for key, gold in labels.items():
        values = {run: signature(by_round[run][key]) for run in ROUNDS}
        stability.append({
            "id": key, "family": gold["family"], "checkpoint": gold["checkpoint"],
            "decision_stable": len({value[0] for value in values.values()}) == 1,
            "decision_and_action_stable": len({value[:2] for value in values.values()}) == 1,
            "full_signature_stable": len(set(values.values())) == 1,
            "by_round": dict(zip(ROUNDS, values.values(), strict=True)),
        })
    dimensions = Counter(expected["checkpoint"] for expected in labels.values())
    all_details = [row for run in assessments.values() for row in run]
    measures = ("decision_correct", "action_correct", "primary_references_correct", "has_feedback", "false_pass")
    return {
        "rounds": list(ROUNDS), "cases_per_round": len(labels), "total_reviews": len(all_details),
        "same_material_sha256": seals["A"]["canonical_sha256"],
        "reference_counts": dict(dimensions),
        "totals": {field: sum(row[field] for row in all_details) for field in measures},
        "by_checkpoint": {kind: {field: sum(row[field] for row in all_details if row["checkpoint"] == kind)
                                 for field in measures} for kind in dimensions},
        "stability": {field: sum(item[field] for item in stability)
                      for field in ("decision_stable", "decision_and_action_stable", "full_signature_stable")},
        "per_case_stability": stability, "per_round": assessments,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outputs", type=Path, help="directory containing round-[ABC].json")
    print(json.dumps(score(parser.parse_args().outputs), ensure_ascii=False, indent=2))
