"""Recheck RCN-001 frozen data using standard-library data readers only.

From the package root, run python3 -B review/recompute.py to print a fresh
review computation. This script reads candidate and runner bytes for hashing
only. It never imports or launches them.
"""

import base64
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def in_package(relative):
    path = (ROOT / relative).resolve()
    require(path.is_relative_to(ROOT) and path.is_file(), f"Invalid package file: {relative}")
    return path


def digest(relative):
    return hashlib.sha256(in_package(relative).read_bytes()).hexdigest()


def object_from_pairs(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, f"Duplicate JSON key: {key}")
        value[key] = item
    return value


def parse_json(data):
    def reject_constant(constant):
        raise ValueError(f"Invalid JSON constant: {constant}")

    return json.loads(data, object_pairs_hook=object_from_pairs, parse_constant=reject_constant)


def load(relative):
    return parse_json(in_package(relative).read_text(encoding="utf-8"))


def instant(text):
    value = datetime.fromisoformat(text)
    require(value.utcoffset() is not None, f"Missing timezone: {text}")
    return value


def cents(amount):
    """Interpret only the project baseline's ASCII grammar."""
    negative = amount.startswith("-")
    whole, dot, fraction = (amount[1:] if negative else amount).partition(".")
    if not dot or not (1 <= len(whole) <= 12 and len(fraction) == 2):
        return None
    if any(digit < "0" or digit > "9" for digit in whole + fraction):
        return None
    unsigned = int(whole) * 100 + int(fraction)
    return -unsigned if negative else unsigned


def expected_from_project(args):
    if len(args) != 2:
        return 2, {"error": "INVALID_AMOUNT"}
    ledger, clearing = map(cents, args)
    if ledger is None or clearing is None:
        return 2, {"error": "INVALID_AMOUNT"}
    delta = ledger - clearing
    units, remaining_cents = divmod(abs(delta), 100)
    sign = "-" if delta < 0 else ""
    return 0, {"difference": f"{sign}{units}.{remaining_cents:02d}", "manual_review": abs(delta) > 10}


def same_values(actual, expected):
    return (
        type(actual) is dict
        and actual.keys() == expected.keys()
        and all(type(actual[key]) is type(value) and actual[key] == value for key, value in expected.items())
    )


def index(items, field, label):
    mapping = {item[field]: item for item in items}
    require(len(mapping) == len(items), f"Duplicate {label}")
    require(all(type(key) is str and key for key in mapping), f"Invalid {label}")
    return mapping


def review():
    baseline_path, plan_path = "baseline.json", "plan.json"
    results_path, defects_path = "results.json", "defects.json"
    receipt_path = "evidence/run.json"
    baseline, plan = load(baseline_path), load(plan_path)
    producer, defects, receipt = load(results_path), load(defects_path), load(receipt_path)
    require(baseline["schema_version"] == 1 and type(baseline["schema_version"]) is int, "Baseline version")
    require(baseline["profile"] == "jrt-0364-2026" and baseline["scope"] and baseline["release_rule"], "Baseline scope")
    sources = index(baseline["sources"], "id", "baseline source ID")
    requirements = index(baseline["requirements"], "id", "baseline requirement ID")
    for source in sources.values():
        require(source["kind"] in {"standard", "informative", "project"} and source["reference"], "Baseline source")
    for req in requirements.values():
        require(req["source_ids"] and set(req["source_ids"]) <= sources.keys() and req["criterion"], req["id"])
        require(req["disposition"] == "required" or (req["disposition"] == "not_applicable" and req["reason"]), req["id"])

    raw_path = receipt["raw_output"]["path"]
    rows = [
        parse_json(line)
        for line in in_package(raw_path).read_text(encoding="utf-8").split("\n")
        if line
    ]
    checks = index(plan["checks"], "id", "frozen check ID")
    claimed = index(producer["checks"], "id", "producer check ID")
    traces = index(rows, "check_id", "raw check ID")
    require(list(checks) == list(traces) == list(claimed), "Check sets or trace order disagree")
    required = {req_id for req_id, item in requirements.items() if item["disposition"] == "required"}

    candidate = plan["candidate"]
    baseline_hash, plan_hash, raw_hash = (digest(path) for path in (baseline_path, plan_path, raw_path))
    for path, sha in (baseline["source_files"] | plan["design_review"]).items():
        require(digest(path) == sha, f"Frozen dependency digest: {path}")
    require(baseline_hash == plan["baseline_sha256"] == receipt["baseline_sha256"] == producer["baseline_sha256"], "Baseline binding")
    require(plan_hash == receipt["plan_sha256"] == producer["plan_sha256"] and plan["id"] == receipt["plan_id"], "Plan binding")
    require(candidate["id"] == producer["candidate_id"] and all(receipt["candidate"][key] == value for key, value in candidate.items()), "Candidate identity binding")
    require(digest(candidate["path"]) == candidate["sha256"] == receipt["candidate"]["sha256_after"], "Candidate bytes binding")
    require(digest(receipt["tool"]["script"]) == receipt["tool"]["script_sha256"], "Runner bytes binding")
    require(raw_hash == receipt["raw_output"]["sha256"], "Raw trace bytes binding")

    target, environment = plan["environment"], receipt["environment"]
    platform_keys = ("system", "architecture", "interpreter_version", "python_implementation")
    require(all(environment[key] == target[key] for key in platform_keys), "Target platform mismatch")
    require(receipt["tool"]["python_version"].startswith(target["interpreter_version"] + " "), "Interpreter version mismatch")
    require(receipt["tool"]["platform"].startswith("macOS-") and "-arm64-" in receipt["tool"]["platform"], "Platform label mismatch")
    run_cwd = PurePosixPath(environment["cwd_at_run"])
    require(run_cwd.is_absolute() and run_cwd.name.startswith("rcn-001-"), "Temporary directory record")
    require(environment["sanitized_environment"] == {
        **target["environment_values"], "PATH": target["path_values"], "HOME": str(run_cwd / "home")
    } and target["isolated_HOME"] is True, "Sanitized environment mismatch")
    prefix = [
        receipt["tool"]["sandbox_wrapper"], "-p", target["sandbox_profile"],
        receipt["tool"]["python_executable"], "-B", receipt["candidate"]["resolved_path_at_run"]
    ]
    require(environment["invocation_prefix"] == prefix, "Invocation prefix mismatch")
    require(PurePosixPath(prefix[-1]).is_absolute() and prefix[-1].endswith("/" + candidate["path"]), "Original runtime candidate path")
    freeze = instant(plan["freeze"]["at"])
    start, end = instant(receipt["started_at"]), instant(receipt["ended_at"])
    require(plan["freeze"]["basis"] and receipt["actor"] and freeze < start < end, "Freeze or run time record")
    probe = receipt["isolation_probe"]
    probe_at = instant(probe["started_at"])
    require(start <= probe_at < end and probe["argv"][:-2] == prefix[:-1] and probe["argv"][-2] == "-c", "Isolation probe binding")
    require(probe["returncode"] == 0 and base64.b64decode(probe["stdout_base64"], validate=True) in {
        b"IPv4 bind denied: 1\n", b"IPv4 bind denied: 13\n"
    } and base64.b64decode(probe["stderr_base64"], validate=True) == b"", "Isolation probe outcome")

    covered, independent = Counter(), []
    prev = probe_at
    valid = passed = 0
    for line, (check_id, check) in enumerate(checks.items(), start=1):
        row, reported = traces[check_id], claimed[check_id]
        require(check["requirement_ids"] and set(check["requirement_ids"]) <= required, f"Unexpected requirement for {check_id}")
        require(all(check[key] for key in ("method", "preconditions", "operation", "expected", "evidence_required", "role")), f"Missing frozen content for {check_id}")
        args = check["operation"]["args"]
        require(row["run_id"] == receipt["run_id"] and row["argv"] == prefix + args, f"Run or input mismatch for {check_id}")
        row_start, row_end = instant(row["started_at"]), instant(row["ended_at"])
        require(prev <= row_start < row_end <= end, f"Out-of-order or out-of-run timestamps for {check_id}")
        require((row_end - row_start).total_seconds() <= target["process_timeout_seconds"], f"Timeout for {check_id}")
        prev = row_end
        require(row["execution_error"] is None and type(row["returncode"]) is int, f"No valid process observation for {check_id}")
        raw_stdout = base64.b64decode(row["stdout_base64"], validate=True)
        raw_stderr = base64.b64decode(row["stderr_base64"], validate=True)
        actual = parse_json(raw_stdout.decode("utf-8"))
        want_code, want_object = expected_from_project(row["argv"][len(prefix):])
        frozen = check["expected"]
        require(frozen["returncode"] == want_code and same_values(frozen["stdout_json"], want_object), f"Frozen expectation contradicts baseline for {check_id}")
        valid += 1
        status = "passed" if row["returncode"] == want_code and same_values(actual, want_object) else "failed"
        if status == "passed":
            covered.update(check["requirement_ids"])
            passed += 1
        observation = {"returncode": row["returncode"], "stdout_json": actual}
        require(reported["status"] == status and reported["observation"] == observation, f"Producer result differs for {check_id}")
        locator = f'{receipt["run_id"]}/{check_id}'
        require(reported["evidence"] == [{"path": raw_path, "sha256": raw_hash, "locator": locator}], f"Producer evidence locator differs for {check_id}")
        independent.append({
            "check_id": check_id, "raw_line": line, "locator": locator, "args": args,
            "requirement_ids": check["requirement_ids"], "expected_returncode": want_code,
            "expected_stdout_json": want_object, "observed": observation,
            "stderr_byte_count": len(raw_stderr), "status": status,
        })

    summary = {"planned": len(checks), "executed": valid, "passed": passed}
    require(all(type(value) is int for value in producer["summary"].values()) and producer["summary"] == summary, "Producer summary mismatch")
    failed = {item["check_id"] for item in independent if item["status"] == "failed"}
    defect_checks = {check_id for item in defects for check_id in item["check_ids"]}
    require(type(defects) is list and failed == defect_checks, "Producer defects mismatch")
    require(set(covered) == required or failed, "Required requirement has no verified checks")

    original_paths = {
        baseline_path, plan_path, results_path, defects_path, receipt_path, raw_path,
        candidate["path"], receipt["tool"]["script"], *baseline["source_files"], *plan["design_review"],
        "sources/standard-download.headers"
    }
    return {
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "reviewer": "Codex /root/review_reuse_reconciliation",
        "method": "Read-only parsing and independent ASCII integer-cent arithmetic from captured argv and output. Candidate and runner read only for digests.",
        "new_executions": {"candidate": 0, "project_runner": 0, "isolation_probe": 0},
        "historical_run": receipt["run_id"],
        "historical_run_actor": receipt["actor"],
        "candidate": candidate,
        "plan_id": plan["id"],
        "frozen_at": plan["freeze"]["at"],
        "historical_target": environment,
        "historical_probe_stdout": base64.b64decode(probe["stdout_base64"], validate=True).decode("ascii"),
        "original_files_sha256": {path: digest(path) for path in sorted(original_paths)},
        "producer_summary": producer["summary"],
        "review_summary": summary,
        "passing_checks_per_requirement": dict(covered),
        "checks_with_nonempty_stderr": [item["check_id"] for item in independent if item["stderr_byte_count"]],
        "checks": independent,
    }


if __name__ == "__main__":
    print(json.dumps(review(), ensure_ascii=False, indent=2))
