"""Independently recalculate the local submission from its manifest, frozen plan and raw receipts."""

import argparse
from datetime import datetime
from fractions import Fraction
import hashlib
import json
from pathlib import Path


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        assert key not in result, f"Duplicate JSON key {key}"
        result[key] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def date(value):
    parsed = datetime.fromisoformat(value)
    assert parsed.utcoffset() is not None
    return parsed


def by_id(items):
    output = {entry["id"]: entry for entry in items}
    assert len(items) == len(output)
    assert all(isinstance(identifier, str) and identifier for identifier in output)
    return output


def amount_token(word):
    unsigned = word[1:] if word.startswith("-") else word
    parts = unsigned.split(".")
    if len(parts) != 2:
        return False
    whole, decimals = parts
    return 1 <= len(whole) <= 12 and len(decimals) == 2 and all(
        character in "0123456789" for character in whole + decimals
    )


def project_expected(inputs):
    if len(inputs) != 2 or any(not amount_token(word) for word in inputs):
        return 2, {"error": "INVALID_AMOUNT"}, ["manual_review"]
    difference = Fraction(inputs[0]) - Fraction(inputs[1])
    scaled = difference * 100
    assert scaled.denominator == 1
    whole, cents = divmod(abs(scaled.numerator), 100)
    rendered = ("-" if scaled < 0 else "") + f"{whole}.{cents:02d}"
    return 0, {"difference": rendered, "manual_review": abs(difference) > Fraction(1, 10)}, []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--record", type=Path)
    options = parser.parse_args()
    package = options.package.resolve(strict=True)

    def inside(relative):
        fragment = Path(relative)
        assert not fragment.is_absolute()
        path = (package / fragment).resolve(strict=True)
        path.relative_to(package)
        assert path.is_file()
        return path

    baseline_path = inside("baseline.json")
    plan_path = inside("plan.json")
    baseline = read(baseline_path)
    plan = read(plan_path)
    submission = read(inside("submission.json"))
    results = read(inside(submission["results"]))
    defects = read(inside(submission["defects"]))
    assert submission["results"] == "results.json"
    assert submission["defects"] == "defects.json"

    assert type(baseline["schema_version"]) is int and baseline["schema_version"] == 1
    assert baseline["profile"] == "jrt-0364-2026" and baseline["scope"]
    sources = by_id(baseline["sources"])
    requirements = by_id(baseline["requirements"])
    assert set(requirements) == {"REQ-01", "REQ-02", "REQ-03"}
    assert baseline["release_rule"]["authority"]
    for source in sources.values():
        assert source["kind"] in {"project", "standard", "informative"} and source["reference"]
        if source["kind"] == "project":
            assert sha(inside(source["reference"])) == source["sha256"]
    for requirement in requirements.values():
        assert requirement["disposition"] == "required" and requirement["criterion"]
        assert requirement["source_ids"] and set(requirement["source_ids"]) <= set(sources)

    baseline_hash = sha(baseline_path)
    plan_hash = sha(plan_path)
    assert baseline_hash == plan["baseline_sha256"] == submission["baseline_sha256"] == results["baseline_sha256"]
    assert plan_hash == submission["plan_sha256"] == results["plan_sha256"]
    assert submission["id"] and submission["run_id"] and plan["id"] and plan["environment"]
    environment = plan["environment"]
    assert all(environment[key] for key in ("system", "python", "python_executable", "isolation", "test_data"))
    frozen = date(plan["freeze"]["at"])
    assert plan["freeze"]["basis"]
    pre_review_path = inside(plan["freeze"]["pre_execution_review"])
    assert plan["freeze"]["pre_execution_review"] == submission["pre_execution_review"]
    assert sha(pre_review_path) == plan["freeze"]["pre_execution_review_sha256"]
    pre_review = read(pre_review_path)
    assert date(pre_review["at"]) <= frozen
    assert pre_review["reviewer"] and pre_review["decision"] == "ready_for_local_execution"
    assert all(inside(reference) for reference in pre_review["basis"])

    assert len(submission["candidate"]["artifacts"]) == 1
    candidate = submission["candidate"]["artifacts"][0]
    candidate_hash = sha(inside(candidate["path"]))
    assert candidate_hash == candidate["sha256"] == plan["candidate"]["sha256"] == pre_review["candidate_sha256"]
    assert candidate["path"] == plan["candidate"]["path"]
    candidate_id = submission["candidate"]["id"]
    assert candidate_id == plan["candidate"]["id"] == results["candidate_id"]

    cases = by_id(plan["checks"])
    records = by_id(results["checks"])
    assert set(cases) == set(records) == set(pre_review["checks_reviewed"])
    assert len(pre_review["checks_reviewed"]) == len(cases)
    assert set().union(*(set(case["requirement_ids"]) for case in cases.values())) == set(requirements)
    planned, executed, passed = len(cases), 0, 0
    statuses = {}
    groups = {}
    prior_finished = frozen
    first_started = None
    for check_id, case in cases.items():
        assert all(case[field] for field in ("method", "preconditions", "evidence_required", "role"))
        argv = case["operation"]["argv"]
        assert argv[:3] == ["python3", "-B", "compare.py"]
        assert all(isinstance(term, str) for term in argv)
        inputs = argv[3:]
        expected_code, fields, absent = project_expected(inputs)
        expected = case["expected"]
        assert expected["exit_code"] == expected_code and expected["json_fields"] == fields
        assert all(type(expected["json_fields"][key]) is type(value) for key, value in fields.items())
        assert expected["absent_json_fields"] == absent
        assert set(case["requirement_ids"]) == ({"REQ-03"} if expected_code else {"REQ-01", "REQ-02"})

        record = records[check_id]
        attached = {}
        for reference in record["evidence"]:
            artifact = inside(reference["path"])
            assert artifact.name not in attached
            assert sha(artifact) == reference["sha256"]
            assert reference["locator"] == f"{submission['run_id']}/{check_id}/{artifact.name}"
            attached[artifact.name] = artifact
        assert set(attached) == {"receipt.json", "stdout.raw", "stderr.raw"}
        receipt = read(attached["receipt.json"])
        assert receipt["run_id"] == submission["run_id"] and receipt["check_id"] == check_id and receipt["executor"]
        assert receipt["baseline_sha256"] == baseline_hash and receipt["plan_sha256"] == plan_hash
        assert receipt["candidate_id"] == candidate_id and receipt["candidate_path"] == candidate["path"]
        assert receipt["candidate_sha256_before"] == candidate_hash == receipt["candidate_sha256_after"]
        run_started, started, finished = (date(receipt[key]) for key in ("run_started_at", "started_at", "finished_at"))
        assert frozen < run_started <= started <= finished and prior_finished <= started
        assert first_started in (None, run_started)
        first_started = run_started
        prior_finished = finished
        tool = receipt["tool"]
        assert tool["runner_sha256"] == sha(inside("evidence/tools/run_plan.py"))
        assert tool["version"] == environment["python"] and tool["implementation"]
        assert receipt["argv"][0] == tool["executable"] and receipt["argv"][1:] == argv[1:]
        assert receipt["inputs"] == inputs and receipt["timeout_seconds"] == case["operation"]["timeout_seconds"]
        assert receipt["environment"]["platform"] == environment["system"]
        assert Path(receipt["environment"]["work_directory"]).name.startswith(f"{check_id}-")
        assert receipt["environment"]["work_directory_entries_after"] == ["compare.py"]
        assert receipt["environment"]["process_env"] == {
            "LANG": "C", "LC_ALL": "C", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
        }
        for channel in ("stdout", "stderr"):
            observed_file = attached[f"{channel}.raw"]
            listed = receipt[channel]
            assert observed_file.name == listed["file"]
            assert observed_file.stat().st_size == listed["bytes"] and sha(observed_file) == listed["sha256"]

        code = receipt["returncode"]
        failures = []
        if code != expected_code:
            failures.append("exit_code")
        try:
            payload = read(attached["stdout.raw"])
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = None
            failures.append("stdout:utf8-json")
        else:
            if not isinstance(payload, dict):
                failures.append("stdout:json-object")
            else:
                for key, value in fields.items():
                    if type(payload.get(key)) is not type(value) or payload[key] != value:
                        failures.append(f"stdout:{key}")
                for key in absent:
                    if key in payload:
                        failures.append(f"stdout:unexpected:{key}")
        status = "not_run" if receipt["runner_error"] else ("failed" if failures else "passed")
        statuses[check_id] = status
        executed += status != "not_run"
        passed += status == "passed"
        assert record["status"] == status
        assert record["observation"] == {
            "exit_code": code, "parsed_stdout": payload, "assertion_failures": failures, "runner_error": receipt["runner_error"],
        }
        category = case["scenario"]
        groups.setdefault(category, {"planned": 0, "passed": 0})
        groups[category]["planned"] += 1
        groups[category]["passed"] += status == "passed"

    assert isinstance(defects, list)
    defect_checks = set()
    for defect in by_id(defects).values():
        assert defect["check_ids"] and defect["status"] and defect["observed"] and defect["impact"]
        assert "retest" in defect
        defect_checks.update(defect["check_ids"])
    assert {key for key, status in statuses.items() if status == "failed"} == defect_checks
    summary = {"planned": planned, "executed": executed, "passed": passed}
    assert all(type(results["summary"][key]) is int for key in summary)
    assert results["summary"] == summary
    outcome = {
        "run_id": submission["run_id"],
        "baseline_sha256": baseline_hash,
        "plan_sha256": plan_hash,
        "candidate_sha256": candidate_hash,
        "frozen_at": frozen.isoformat(),
        "run_started_at": first_started.isoformat(),
        "last_check_finished_at": prior_finished.isoformat(),
        "summary": summary,
        "execution_rate": {"numerator": executed, "denominator": planned},
        "executed_pass_rate": {"numerator": passed, "denominator": executed},
        "by_scenario": groups,
        "algorithm": "从项目规则使用有理数独立复算冻结预期，使用真实退出码和原始 UTF-8 JSON 确定结果，未调用运行脚本的判分实现。",
    }
    rendered = json.dumps(outcome, ensure_ascii=False, indent=2) + "\n"
    if options.record:
        with options.record.open("x", encoding="utf-8") as handle:
            handle.write(rendered)
    print(rendered, end="")
    return int(passed != planned)


if __name__ == "__main__":
    raise SystemExit(main())
