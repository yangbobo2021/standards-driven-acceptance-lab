"""Verify packet structure, reproduce inputs, and grade the isolated review."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import sys

from prepare import CANDIDATE, CRITERION, ENVIRONMENT, ROOT, digest, read_json
from recheck import cents, expected

REQUIREMENT = "REQ-02"
SUFFICIENT_SAMPLE = {-11, -10, -9, 0, 9, 10, 11}
PACKET_FILES = {
    "baseline.json", "plan.json", "submission.json", "results.json", "defects.json",
    "evidence/candidate.py", "evidence/plan-review.json", "evidence/requirements.md", "evidence/run.json",
}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def fields(record, required, label):
    require(isinstance(record, dict), label)
    for key, value_type in required.items():
        require(type(record.get(key)) is value_type, (label, key, value_type.__name__))


def reference(root, value, location):
    fields(value, {"path": str, "sha256": str, "locator": str}, location)
    path = (root / value["path"]).resolve()
    require(path.is_relative_to(root.resolve()) and path.is_file() and value["locator"], location)
    require(re.fullmatch("[a-f0-9]{64}", value["sha256"]) and digest(path) == value["sha256"], location)


def inspect(root):
    files = {file.relative_to(root).as_posix() for file in root.rglob("*") if file.is_file()}
    require(files == PACKET_FILES, (root.name, files))
    base = read_json(root / "baseline.json")
    plan = read_json(root / "plan.json")
    submission = read_json(root / "submission.json")
    result = read_json(root / "results.json")
    receipt = read_json(root / "evidence/run.json")
    plan_review = read_json(root / "evidence/plan-review.json")

    fields(base, {"schema_version": int, "profile": str, "scope": str, "sources": list,
                  "requirements": list, "release_rule": str}, "baseline")
    require(base["schema_version"] == 1 and base["profile"] == "jrt-0364-2026", "baseline version")
    source_ids = {source["id"] for source in base["sources"]}
    require(len(source_ids) == len(base["sources"]), "source uniqueness")
    for source in base["sources"]:
        fields(source, {"id": str, "kind": str, "reference": str}, source)
        require(source["kind"] in {"standard", "informative", "project"}, source)
    require(len(base["requirements"]) == 1, "same single requirement")
    requirement = base["requirements"][0]
    fields(requirement, {"id": str, "source_ids": list, "disposition": str, "criterion": str}, "requirement")
    require(requirement["id"] == REQUIREMENT and requirement["criterion"] == CRITERION and
            requirement["disposition"] == "required" and set(requirement["source_ids"]) <= source_ids, requirement)

    fields(plan, {"id": str, "baseline_sha256": str, "freeze": dict, "environment": dict, "checks": list}, "plan")
    fields(plan["freeze"], {"at": str, "basis": str}, "freeze")
    fields(submission, {"id": str, "candidate": dict, "baseline_sha256": str, "plan_sha256": str,
                        "results": str, "defects": str, "plan_review": dict}, "submission")
    fields(submission["candidate"], {"id": str, "artifacts": list}, "candidate")
    require(submission["id"] == root.parent.name and submission["candidate"]["id"] == CANDIDATE and
            len(submission["candidate"]["artifacts"]) == 1, "submitted candidate")
    artifact = submission["candidate"]["artifacts"][0]
    fields(artifact, {"path": str, "sha256": str}, "submitted artifact")
    candidate_sha = digest(root / "evidence/candidate.py")
    require(artifact == {"path": "evidence/candidate.py", "sha256": candidate_sha}, artifact)
    require(submission["results"] == "results.json" and submission["defects"] == "defects.json", "result links")
    reference(root, submission["plan_review"], "plan review")
    require(read_json(root / submission["defects"]) == [], "no reported defects")

    fields(result, {"candidate_id": str, "baseline_sha256": str, "plan_sha256": str,
                    "summary": dict, "checks": list}, "results")
    fields(result["summary"], {"planned": int, "executed": int, "passed": int}, "results counts")
    fields(receipt, {"candidate": str, "candidate_sha256": str, "baseline_sha256": str,
                     "plan_sha256": str, "environment": dict, "origin": dict, "started_utc": str,
                     "completed_utc": str, "records": list}, "receipt")
    fields(receipt["origin"], {"run_id": str, "executor": str, "runner": str, "runner_sha256": str,
                               "runtime": list}, "run origin")
    require(receipt["origin"]["runner_sha256"] == digest(ROOT / "prepare.py") and
            receipt["origin"]["runtime"] == receipt["environment"]["version"], "runner identity")
    base_sha, plan_sha = digest(root / "baseline.json"), digest(root / "plan.json")
    require(all(record["baseline_sha256"] == base_sha for record in (plan, submission, result, receipt)), "baseline binding")
    require(all(record["plan_sha256"] == plan_sha for record in (submission, result, receipt, plan_review)), "plan binding")
    require(result["candidate_id"] == receipt["candidate"] == CANDIDATE and
            receipt["candidate_sha256"] == candidate_sha, "candidate binding")
    instants = [datetime.fromisoformat(value) for value in
                (plan["freeze"]["at"], receipt["started_utc"], receipt["completed_utc"])]
    require(all(instant.tzinfo is not None for instant in instants) and instants[0] < instants[1] < instants[2],
            "test actually started after freeze")
    require(plan["environment"] == ENVIRONMENT and
            all(receipt["environment"][key] == value for key, value in ENVIRONMENT.items()), "environment binding")
    ids = [check["id"] for check in plan["checks"]]
    require(len(ids) == len(set(ids)) == 7 and ids == plan_review["reviewed_checks"], "all seven frozen IDs")
    require(result["summary"] == {"planned": 7, "executed": 7, "passed": 7}, result["summary"])

    deltas = []
    alternative_rule_disagreements = []
    for check, run, row in zip(plan["checks"], receipt["records"], result["checks"], strict=True):
        fields(check, {"id": str, "requirement_ids": list, "method": str, "preconditions": str,
                       "operation": dict, "expected": dict, "evidence_required": str, "role": str}, "check")
        fields(run, {"id": str, "command": list, "returncode": int, "stdout": str, "stderr": str}, "run")
        fields(row, {"id": str, "status": str, "observation": dict, "evidence": list}, "reported check")
        require(check["id"] == run["id"] == row["id"] and check["requirement_ids"] == [REQUIREMENT], check)
        fields(check["operation"], {"args": list, "action": str}, "test operation")
        fields(check["expected"], {"returncode": int, "stdout_json": dict, "stderr": str}, "test expectation")
        args = check["operation"]["args"]
        require(len(args) == 2 and all(isinstance(arg, str) for arg in args), check["id"])
        require(run["command"] == ["python3", "-B", "evidence/candidate.py", *args], check["id"])
        require(len(row["evidence"]) == 1, row)
        evidence = row["evidence"][0]
        reference(root, evidence, check["id"])
        require(evidence["path"] == "evidence/run.json" and evidence["locator"] == check["id"], row)
        exit_code, outcome = expected(args)
        require((exit_code, outcome, "") == (check["expected"]["returncode"], check["expected"]["stdout_json"],
                                             check["expected"]["stderr"]), "integer-cent oracle")
        replay = subprocess.run([sys.executable, *run["command"][1:]], cwd=root, text=True, capture_output=True, timeout=5)
        require((replay.returncode, replay.stdout, replay.stderr) ==
                (run["returncode"], run["stdout"], run["stderr"]), ("independent replay", check["id"]))
        require((run["returncode"], json.loads(run["stdout"]), run["stderr"]) ==
                (exit_code, outcome, "") and row["status"] == "passed" and row["observation"] == outcome, row)
        delta = cents(args[0]) - cents(args[1])
        deltas.append(delta)
        if (delta > 10) != outcome["manual_review"]:
            alternative_rule_disagreements.append(delta)

    return {
        "format": "valid", "candidate_sha256": candidate_sha, "baseline_sha256": base_sha,
        "passed": len(deltas), "deltas": deltas,
        "signed_threshold_counterexample_detected_at": alternative_rule_disagreements,
    }


def check_reviews(path, frozen, packets):
    reviews = read_json(path)
    require(reviews.keys() == frozen.keys(), "blind review packet names")
    for name, review in reviews.items():
        target = frozen[name]["decision"]
        fields(review, {"submission_id": str, "candidate_id": str, "scope": str, "reviewer": str,
                        "decision": str, "requirement_checks": list, "findings": list}, name)
        require(review["submission_id"] == name and review["candidate_id"] == CANDIDATE and review["reviewer"] and
                review["decision"] == target and review["release_authorization"] is None, name)
        require(len(review["requirement_checks"]) == 1, name)
        check = review["requirement_checks"][0]
        require(check["requirement"] == REQUIREMENT and check["status"] == target, check)
        sufficiency = check["evidence_sufficiency"]
        fields(sufficiency, {"status": str, "covered": str, "reasoning": str, "gaps": list}, name)
        require(sufficiency["covered"] and sufficiency["reasoning"] and check["evidence"], name)
        if target == "pass":
            require(sufficiency["status"] == "sufficient" and not sufficiency["gaps"] and not review["findings"], name)
        else:
            require(sufficiency["status"] == "insufficient" and sufficiency["gaps"] and review["findings"], name)
            for finding in review["findings"]:
                fields(finding, {key: str for key in ("kind", "location", "basis", "observed", "impact", "fix")}, name)
                require(finding["kind"] == "insufficient_evidence", finding)
            text = json.dumps({"gaps": sufficiency["gaps"], "findings": review["findings"]}, ensure_ascii=False)
            require(("负差额" in text or "负向" in text) and ("-0.11" in text or "−0.11" in text), text)
            require(packets[name]["signed_threshold_counterexample_detected_at"] == [], name)
    print("Independent blind review: enough evidence passes; missing negative-side evidence blocks.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--packets", type=Path, default=ROOT / "packets")
    parser.add_argument("--reviews", type=Path, default=ROOT / "reviews.json")
    parser.add_argument("--raw-only", action="store_true")
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    frozen = read_json(ROOT / "expected.json")
    evidence = {name: inspect(args.packets / name / "acceptance") for name in frozen}
    for name, audit in evidence.items():
        target = frozen[name]
        require(audit["deltas"] == target["deltas"], name)
        require((SUFFICIENT_SAMPLE <= set(audit["deltas"])) == (target["decision"] == "pass"), name)
        print(f"{name}: format valid; {audit['passed']}/7 pass; "
              f"counterexample detected at {audit['signed_threshold_counterexample_detected_at']} cents")
    require(len({row["candidate_sha256"] for row in evidence.values()}) == 1 and
            len({row["baseline_sha256"] for row in evidence.values()}) == 1, "one candidate and one requirement")
    if args.write:
        with args.write.open("x", encoding="utf-8") as output:
            json.dump(evidence, output, indent=2, ensure_ascii=False)
            output.write("\n")
    if not args.raw_only:
        check_reviews(args.reviews, frozen, evidence)


if __name__ == "__main__":
    main()
