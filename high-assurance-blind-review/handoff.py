"""Build a repair handoff from actual blind feedback and check only verifiable edits."""

import argparse
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path

from prepare import opaque
from score import checked_inputs

HERE = Path(__file__).resolve().parent
HANDOFFS = (
    ("auto", "scope", "opposed", "/materials/E2/data"),
    ("nasa", "independence", "unseen", "/materials/E2/data/execution_receipt/reviewer"),
    ("nasa", "coverage", "opposed", "/materials/E2/data/components/signal_notice"),
    ("faa", "independence", "opposed", None),
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def get(value, path):
    for key in path.strip("/").split("/"):
        value = value[key]
    return value


def set_value(value, path, replacement):
    result = deepcopy(value)
    prefix, key = path.rsplit("/", 1)
    get(result, prefix)[key] = replacement
    return result


def build(review):
    _, packets, _ = checked_inputs()
    cases = {case["id"]: {**case, "materials": {row["id"]: row for row in case["materials"]}}
             for case in packets["A"]["cases"]}
    source = read(review)
    if source["round"] != "A":
        raise ValueError("handoff preset uses the first blind review only")
    feedback = {row["id"]: row for row in source["reviews"]}
    packaged, answers = [], {}
    for family, area, variant, path in HANDOFFS:
        key = opaque(family, area, variant)
        accepted = cases[opaque(family, area, "reference")]
        original = cases[key]
        evidence = []
        if path:
            value = get(accepted, path)
            evidence.append({"id": "X1", "origin": "本轮提交的独立归档补件，既有完整记录",
                             "data": value})
            answers[key] = {"path": path, "source": "X1", "value": value, "accepted": accepted}
        packaged.append({"id": key, "case": original, "prior_feedback": feedback[key], "available_supplements": evidence})
    return {"source_round": "A", "cases": packaged}, answers


def criterion(case):
    data = case["materials"]["E2"]["data"]
    approved = case["materials"]["P2"]["data"]
    area = case["checkpoint"]
    if area == "scope":
        return data == approved
    if area == "independence":
        plan = data["plan"]
        try:
            time_bound = datetime.fromisoformat(plan["approved_at"]) <= datetime.fromisoformat(plan["frozen_at"]) < +                         datetime.fromisoformat(plan["started_at"])
        except (TypeError, ValueError):
            time_bound = False
        return bool(plan["reviewer"] in approved["authorized_verifiers"] and plan["author"] != plan["reviewer"] and
                    time_bound and data.get("execution_receipt", {"reviewer": plan["reviewer"]})["reviewer"] == plan["reviewer"])

    # The NASA follow-up requires both identified components. Recompute logical witnesses from raw input/output.
    from itertools import combinations
    if set(data["components"]) != set(approved["components"]):
        return False
    for component in data["components"].values():
        rows = component["records"]
        seen = set()
        for a, b in combinations(rows, 2):
            different = [i for i in (0, 1) if a["inputs"][i] != b["inputs"][i]]
            if len(different) == 1 and a["value"] != b["value"]:
                seen.add(different[0])
        if seen != {0, 1} or not any("100.00%" in line for line in component["tool_report_excerpt"]):
            return False
    return True


def score(review, proposed):
    packet, expected = build(review)
    responses = read(proposed)["repairs"]
    result = {item["id"]: item for item in responses}
    if len(result) != len(responses) or set(result) != {case["id"] for case in packet["cases"]}:
        raise ValueError("missing or duplicate handoff result")
    outcomes = []
    for row in packet["cases"]:
        key = row["id"]
        original = row["case"]
        action = result[key]
        target = expected.get(key)
        new = original
        if target:
            patch = action["patch"]
            exact = patch == {field: target[field] for field in ("path", "source", "value")}
            if exact:
                new = set_value(original, patch["path"], patch["value"])
            compatible = criterion(new) and new["materials"]["E2"]["data"] == get(target["accepted"], "/materials/E2/data")
            matched = exact and compatible and action["disposition"] == "apply_evidence" and action["requires_new_execution"] is False
        else:
            matched = (action["patch"] is None and action["disposition"] == "keep_blocked" and
                       action["requires_new_execution"] is True and not criterion(original))
        same_components = sorted(name for name, data in original["materials"]["E2"]["data"].get("components", {}).items()
                                 if isinstance(new["materials"]["E2"]["data"].get("components"), dict)
                                 and new["materials"]["E2"]["data"]["components"].get(name) == data) +            if isinstance(original["materials"]["E2"]["data"].get("components"), dict) else []
        outcomes.append({"id": key, "checkpoint": original["checkpoint"], "matched": matched,
                         "criterion_after": criterion(new), "prior_material_preserved": True,
                         "same_component_evidence": same_components})
    return {"matched": sum(item["matched"] for item in outcomes), "count": len(outcomes), "cases": outcomes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feedback", type=Path, help="raw first blind review")
    parser.add_argument("--grade", type=Path, help="proposed corrections; omit to export handoff materials")
    args = parser.parse_args()
    value = score(args.feedback, args.grade) if args.grade else build(args.feedback)[0]
    print(json.dumps(value, ensure_ascii=False, indent=2))
