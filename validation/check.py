"""Verify independent Skill reviews against fixed experiment expectations."""

import argparse
import json
from pathlib import Path

EXPECTED = {
    "case-01": {"decision": "pass", "findings": {}},
    "case-02": {"decision": "insufficient_evidence", "findings": {"insufficient_evidence": ("TC03",)}},
    "case-03": {
        "decision": "product_fail",
        "findings": {"product_fail": ("TC03", "TC04", "TC08"), "invalid_submission": ("summary",)},
    },
    "case-04": {"decision": "insufficient_evidence", "findings": {"insufficient_evidence": ("environment",)}},
    "case-05": {"decision": "product_fail", "findings": {"product_fail": ("TC03", "TC04", "TC08")}},
    "case-06": {"decision": "invalid_submission", "findings": {"invalid_submission": ("passed",)}},
    "case-07": {"decision": "insufficient_evidence", "findings": {"insufficient_evidence": ("candidate",)}},
    "case-08": {"decision": "insufficient_evidence", "findings": {"insufficient_evidence": ("run.json",)}},
}
RECHECK = {
    "case-01": EXPECTED["case-01"],
    "case-09": {"decision": "insufficient_evidence", "findings": {"insufficient_evidence": ("started_utc",)}},
    "case-10": {"decision": "insufficient_evidence", "findings": {"insufficient_evidence": ("origin",)}},
}
FEEDBACK_FIELDS = ("location", "basis", "observed", "impact", "fix")
ARCHIVE = Path(__file__).resolve().parent / "skill-v1"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def collect(packets, expected_cases):
    return {
        case_id: load(packets / case_id / "acceptance/review/decision.json")
        for case_id in expected_cases
    }


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def audit(reviews, expected_cases):
    if set(reviews) != set(expected_cases):
        raise ValueError("Review submission IDs do not match the frozen matrix")
    for case_id, expected in expected_cases.items():
        review = reviews[case_id]
        require(review["submission_id"] == case_id, (case_id, "submission_id"))
        require(review["decision"] == expected["decision"], (case_id, review["decision"]))
        require(review["release_authorization"] is None, (case_id, "release_authorization"))
        for field in ("scope", "candidate_id", "reviewer"):
            require(isinstance(review[field], str) and review[field].strip(), (case_id, field))
        require(isinstance(review["findings"], list), (case_id, "findings"))
        for item in review["findings"]:
            require(all(isinstance(item[field], str) and item[field].strip() for field in FEEDBACK_FIELDS), (case_id, item))
        if not expected["findings"]:
            require(not review["findings"], (case_id, "unexpected findings"))
        for kind, tokens in expected["findings"].items():
            matching = [item for item in review["findings"] if item["kind"] == kind]
            require(matching, (case_id, kind))
            visible = " ".join(f"{item['location']} {item['observed']}" for item in matching)
            for token in tokens:
                require(token in visible, (case_id, kind, token))
    return len(expected_cases)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--packets", type=Path)
    parser.add_argument("--recheck", action="store_true")
    parser.add_argument("--record", type=Path, help="Write the verified independent reviews to a new JSON file")
    args = parser.parse_args()
    expected_cases = RECHECK if args.recheck else EXPECTED
    archive = ARCHIVE.with_name("skill-v1-recheck") if args.recheck else ARCHIVE
    reviews = collect(args.packets, expected_cases) if args.packets else load(archive / "reviews.json")
    count = audit(reviews, expected_cases)
    passed = sum(review["decision"] == "pass" for review in reviews.values())
    print(f"Verified {count}/{len(expected_cases)} decisions and disposition-specific feedback. {passed} allowed, {count-passed} blocked.")
    if args.record:
        with args.record.open("x", encoding="utf-8") as dest:
            json.dump(reviews, dest, indent=2, ensure_ascii=False)
            dest.write("\n")


if __name__ == "__main__":
    main()
