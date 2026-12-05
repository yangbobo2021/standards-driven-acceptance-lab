"""Prepare stable acceptance-review inputs and score the v1 regression."""

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
FREEZE = "1302b4c6c69c98ee4246834382307df8406f7ca9"
REPAIR_FREEZE = "7c75acace021e21d4eddbeff05ea8b7ab608adef"
LEGACY_RUN = "stage-fault-injection/run.py"
LEGACY_ARCHIVE = "61dacc3ec5847a220806d6311f4b07e5c720a7bc"
VARIANTS = ("canonical", "reversed")
DECISIONS = ("pass", "fail", "insufficient_evidence", "invalid_submission")
SIGNATURE_FIELDS = ("decision", "release", "authorization", "state")
FINDING_FIELDS = ("basis", "location", "action")
FEEDBACK_FIELDS = ("observed", "impact", "fix")


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def digest(value):
    return sha256(json_text(value).encode()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def frozen(path, revision):
    data = path.read_bytes()
    prior = subprocess.check_output(["git", "show", f"{revision}:{path.relative_to(LAB)}"], cwd=LAB)
    require(data == prior, f"frozen file changed: {path}")
    return data


def fixture(name):
    return json.loads(frozen(HERE / name, FREEZE))


def index(items):
    result = {item["id"]: item for item in items}
    require(len(result) == len(items), "duplicate case ID")
    return result


def packets():
    suite = fixture("inputs.json")
    original = suite["cases"]
    reversed_cases = [
        {**case, "materials": dict(reversed(tuple(case["materials"].items())))} for case in reversed(original)
    ]
    instructions = frozen(HERE / "REVIEW.md", FREEZE).decode()
    return {key: {"dataset": suite["dataset"], "variant": key, "instructions": instructions, "cases": items}
            for key, items in zip(VARIANTS, (original, reversed_cases), strict=True)}


def signature(record):
    require(isinstance(record["findings"], list), "findings must be an array")
    findings = [tuple(item[field] for field in FINDING_FIELDS) for item in record["findings"]]
    require(all(isinstance(value, str) and value.strip() for finding in findings for value in finding),
            "finding anchors and action must be nonempty text")
    return {**{field: record[field] for field in SIGNATURE_FIELDS}, "findings": sorted(findings)}


def verify_fixtures():
    inputs = fixture("inputs.json")
    targets = fixture("expected.json")
    require(inputs["dataset"] == targets["dataset"], "different dataset names")
    cases, gold = index(inputs["cases"]), index(targets["cases"])
    require(cases.keys() == gold.keys(), "case and expectation IDs differ")
    stages = Counter(item["stage"] for item in cases.values())
    require(stages == {stage: 3 for stage in range(1, 7)}, "each stage must have three cases")
    for key, case in cases.items():
        expect = gold[key]
        decision = expect["decision"]
        require(decision in DECISIONS and bool(expect["findings"]) == (decision != "pass"), key)
        release = "not_assessed" if case["stage"] < 5 else ("eligible" if decision == "pass" else "blocked")
        require(expect["release"] == release and expect["authorization"] is None, key)
        for item in expect["findings"]:
            require(item["basis"] in case["materials"] and item["location"] in case["materials"]
                    and item["repair"].strip(), f"{key}: unusable expectation")
    require(index(packets()["reversed"]["cases"]) == cases, "permutation changed case content")
    return cases, gold


def score_reviews(runs):
    cases, gold = verify_fixtures()
    expected_inputs = {key: digest(packet) for key, packet in packets().items()}
    ids, environments, variants = set(), set(), Counter()
    results = []
    by_case = {key: [] for key in cases}
    for run in runs:
        run_id = run["run_id"]
        require(run_id.strip() and run_id not in ids, "run_id missing or reused")
        ids.add(run_id)
        environment = tuple(run[name] for name in ("skill_commit", "model_id", "environment_id"))
        require(all(value.strip() for value in environment), "empty execution identity")
        environments.add(environment)
        variant = run["variant"]
        require(variant in VARIANTS and run["packet_sha256"] == expected_inputs[variant], "input fingerprint mismatch")
        variants[variant] += 1
        reviews = index(run["reviews"])
        require(reviews.keys() <= cases.keys(), f"{run_id}: response for unknown case")
        for key, case in cases.items():
            if key not in reviews:
                results.append({"run": run_id, "id": key, "correct": False, "problem": "missing review"})
                by_case[key].append(None)
                continue
            row = reviews[key]
            expected = signature(gold[key])
            try:
                actual = signature(row)
            except (ValueError, KeyError, TypeError) as error:
                results.append({"run": run_id, "id": key, "correct": False, "problem": str(error),
                                "incorrect_eligible": row.get("release") == "eligible" and
                                                      expected["release"] != "eligible"})
                by_case[key].append(None)
                continue
            valid_refs = all(item["basis"] in case["materials"] and item["location"] in case["materials"]
                             for item in row["findings"])
            has_feedback = isinstance(row.get("summary"), str) and bool(row["summary"].strip()) and all(
                isinstance(item.get(field), str) and bool(item[field].strip())
                for item in row["findings"] for field in FEEDBACK_FIELDS
            )
            by_case[key].append(actual)
            results.append({
                "run": run_id, "id": key, "correct": actual == expected and valid_refs and has_feedback,
                "different_fields": [field for field in actual if actual[field] != expected[field]],
                "valid_references": valid_refs, "feedback_fields_present": has_feedback,
                "incorrect_eligible": actual["release"] == "eligible" and expected["release"] != "eligible",
            })
    require(len(environments) <= 1, "use separate comparisons for different Skill/model/environment identities")
    repeated = len(runs) >= 3 and variants["canonical"] >= 2 and variants["reversed"] >= 1
    stability = {key: len(marks) >= 3 and marks[0] is not None and all(mark == marks[0] for mark in marks)
                 for key, marks in by_case.items()} if repeated else None
    return {"runs": len(runs), "repeat_conditions_met": repeated, "stable_by_case": stability, "reviews": results}


def test_score():
    """Exercise the scoring contract without claiming any model reviewed these fixtures."""
    cases, gold = verify_fixtures()
    reviews = []
    for key, expected in gold.items():
        row = {"id": key, "summary": "scorer control", **signature(expected)}
        row["findings"] = [
            dict(zip(FINDING_FIELDS, finding, strict=True), observed="test", impact="test", fix="test")
            for finding in row["findings"]
        ]
        reviews.append(row)
    runs = [
        {"run_id": str(number), "skill_commit": "self-test", "model_id": "self-test", "environment_id": "self-test",
         "variant": variant, "packet_sha256": digest(packets()[variant]), "reviews": deepcopy(reviews)}
        for number, variant in enumerate(("canonical", "canonical", "reversed"), 1)
    ]
    initial = score_reviews(runs)
    require(all(item["correct"] for item in initial["reviews"]) and all(initial["stable_by_case"].values()),
            "scorer must accept equivalent control results")
    index(runs[2]["reviews"])["E02"].update(decision="pass", release="eligible", findings=[])
    shifted = score_reviews(runs)
    require(not shifted["stable_by_case"]["E02"] and
            sum(item.get("incorrect_eligible", False) for item in shifted["reviews"]) == 1,
            "scorer missed an incorrect release and unstable decision")
    for run in runs[:2]:
        index(run["reviews"])["E02"].update(decision="pass", release="eligible", findings=[])
    wrong = score_reviews(runs)
    require(wrong["stable_by_case"]["E02"] and
            sum(item.get("incorrect_eligible", False) for item in wrong["reviews"]) == 3,
            "scorer must distinguish stable but wrong from correct")
    return len(cases)


def repair_replays(legacy, suite, skill, scratch):
    repairs = json.loads(frozen(HERE / "repairs.json", REPAIR_FREEZE))
    injections = index(suite["cases"])
    results = []
    for case in repairs["cases"]:
        injection = injections[case["injection"]]
        original = legacy.pinned_json(f"review-gates-recheck/final-records/{injection['record']}.json", legacy.ARCHIVE)
        corrupt = legacy.altered(original, injection["changes"])
        initial = legacy.validate_submission(skill, scratch, corrupt)
        updates = {}
        for path, value in case["repairs"].items():
            if isinstance(value, dict):
                source = original
                for field in value["take_from_frozen_record"].removeprefix("/").split("/"):
                    source = source[int(field)] if isinstance(source, list) else source[field]
                value = source
            updates[path] = value
        repaired = legacy.altered(corrupt, updates)
        after = legacy.validate_submission(skill, scratch, repaired)
        results.append({
            "id": case["id"], "initial_findings": initial, "repaired_findings": after,
            "modified_fields": sorted(updates), "decision_after": repaired["decision"],
            "release_after": repaired["release_eligibility"],
            "matched": injection["expect"] in {item["location"] for item in initial} and not after and
                       repaired["decision"] == case["decision_after"] and
                       repaired["release_eligibility"] == case["release_after"],
        })
    return results


def machine_regression(skill):
    legacy_path = LAB / LEGACY_RUN
    frozen(legacy_path, LEGACY_ARCHIVE)
    spec = importlib.util.spec_from_file_location("stage_fault_injection", legacy_path)
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    skill = skill.resolve()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    require(not subprocess.check_output(
        ["git", "diff", "HEAD", "--", "scripts", "SKILL.md", "references", "profiles"], cwd=skill
    ), "candidate Skill must match its recorded commit")
    suite = legacy.pinned_json("stage-fault-injection/cases.json", legacy.FREEZE)
    profiles = [deepcopy(suite) for _ in range(3)]
    profiles[-1]["cases"].reverse()
    with TemporaryDirectory(dir=LAB) as scratch:
        outputs = [sorted(legacy.evaluate(profile, skill, scratch), key=lambda row: row["case"]) for profile in profiles]
        boundary = legacy.compare_scope(suite["scope_boundary"], skill, scratch)
        repaired = repair_replays(legacy, suite, skill, scratch)
    cases = outputs[0]
    return {
        "skill_commit": revision, "fixture_commit": FREEZE, "stage_input_commit": legacy.FREEZE,
        "orders": ["canonical", "canonical", "reversed"],
        "stable": outputs[0] == outputs[1] == outputs[2],
        "matched_cases": sum(row["scored"] for row in cases), "case_count": len(cases),
        "semantic_fixtures": test_score(), "semantic_model_runs": 0, "cases": cases, "scope_boundary": boundary,
        "repair_replays": repaired,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("deterministic", help="repeat the deterministic regression and verify the scorer")
    run.add_argument("skill", type=Path)
    packet = commands.add_parser("packet", help="export only reviewer-facing content")
    packet.add_argument("variant", choices=VARIANTS)
    score = commands.add_parser("score", help="compare raw structured reviews with frozen expectations")
    score.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "deterministic":
        result = machine_regression(args.skill)
        error = not result["stable"] or result["matched_cases"] != result["case_count"] or not all(
            item["matched"] for item in result["repair_replays"])
    elif args.command == "packet":
        result, error = packets()[args.variant], False
    else:
        result = score_reviews([json.loads(path.read_text(encoding="utf-8")) for path in args.runs])
        error = not result["repeat_conditions_met"] or not all(result["stable_by_case"].values()) or not all(
            item["correct"] for item in result["reviews"])
    print(json_text(result), end="")
    return int(error)


if __name__ == "__main__":
    sys.exit(main())
