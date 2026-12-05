"""Exploratory checks for multi-pointer feedback and two disputed case assumptions."""

import argparse
import re
from pathlib import Path

from run import MODES, measure, read, write


def evaluate(output):
    here = Path(__file__).resolve().parent
    cases = {row["id"]: row for row in read(here / "inputs/packet-a.json")}
    truth = read(here / "inputs/answer-key.json")
    disputed_variants = {("finance", "good"), ("payload", "inference")}
    disputed = {
        key for key, item in truth.items() if (item["family"], item["variant"]) in disputed_variants
    }
    frozen = read(here / "results.json")["per_run"]
    results = {}
    for mode in MODES:
        improved = []
        count = 0
        for letter in "ab":
            name = f"{mode}-{letter}"
            for review in read(here / f"raw/{name}.json")["reviews"]:
                case_id = review["id"]
                primary = measure(cases[case_id], truth[case_id], review)
                findings = [
                    {**finding, "target": target.strip()} for finding in review["findings"]
                    for target in re.split(r"、|，|；|\s+和\s+|\s+及\s+|;", finding["target"])
                    if target.strip()
                ]
                expanded = measure(cases[case_id], truth[case_id], {**review, "findings": findings})
                count += expanded["actionable"]
                if expanded["actionable"] and not primary["actionable"]:
                    improved.append({"run": name, "case_id": case_id})
        rows = [
            row for letter in "ab" for key, row in frozen[f"{mode}-{letter}"].items() if key not in disputed
        ]
        results[mode] = {
            "actionable_after_target_split": count,
            "newly_counted": improved,
            "release_decisions_excluding_disputed_cases": {
                key: sum(row[key] for row in rows) for key in ("missed_release_block", "false_block")
            },
        }
    write(output, {
        "scope": "exploratory; primary scores remain in results.json",
        "disputed_case_ids": sorted(disputed),
        "totals": results,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    evaluate(parser.parse_args().output)
