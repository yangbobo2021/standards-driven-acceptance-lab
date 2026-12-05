"""Audit whether every executed request string can be traced literally to its ticket."""
import argparse
from pathlib import Path
import re
import unicodedata

from run import combinations, read, write


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def trace(handoff, scores, output):
    all_scores = read(scores)
    audit = {}
    totals = {}
    for combination in combinations():
        name = "-".join(combination)
        tickets = {item["id"]: item["feedback"] for item in read(handoff / f"{name}.tickets.json")}
        requests = read(handoff / f"{name}.json")["requests"]
        records = {}
        for request in requests:
            case_id = request["id"]
            result = all_scores["runs"][name][case_id]
            if result["remediation"].get("closure") != "pass":
                continue
            id_pattern = rf"(?<![A-Za-z0-9-]){re.escape(request['requirement'])}(?![A-Za-z0-9-])"
            relevant = [item for item in tickets[case_id] if re.search(id_pattern, item["requirement"])]
            pieces = [
                normalize(text) for item in relevant
                for text in [*item["evidence"], *item["targets"], item["reason"], item["change"], item["retest"]]
            ]
            missing = {
                field: request[field] for field in ("source", "destination", "state", "stimulus", "expected",
                                                    "patch_target", "patch_value")
                if request[field] and not any(normalize(request[field]) in piece for piece in pieces)
            }
            records[case_id] = {
                "freeze_scored_first_try": result["actionable_first_try"],
                "feedback_identifies_requirement": bool(relevant),
                "request_parameters_without_literal_match": missing,
            }
        audit[name] = {
            "successful_requests": len(records),
            "all_parameters_trace_literally": sum(not row["request_parameters_without_literal_match"]
                                                  for row in records.values()),
            "feedback_identifies_requirement": sum(row["feedback_identifies_requirement"] for row in records.values()),
            "freeze_scored_first_try": sum(row["freeze_scored_first_try"] for row in records.values()),
            "cases": records,
        }
        stem = "-".join(combination[:2])
        group = totals.setdefault(stem, {})
        for metric, value in audit[name].items():
            if metric != "cases":
                group[metric] = group.get(metric, 0) + value
    write(output, {
        "scope": "secondary literal trace; semantic equivalents need manual review; not the primary closure gate",
        "totals": totals,
        "runs": audit,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff", type=Path)
    parser.add_argument("scores", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    trace(args.handoff, args.scores, args.output)
