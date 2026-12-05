"""Run the exact frozen CLI cases, save process originals, and optionally issue the primary submission."""

import argparse
import datetime as dt
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def score(expected, returncode, stdout):
    failures = []
    if returncode != expected["exit_code"]:
        failures.append("exit_code")
    try:
        body = json.loads(stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, failures + ["stdout:utf8-json"]
    if not isinstance(body, dict):
        return body, failures + ["stdout:json-object"]
    for key, value in expected["json_fields"].items():
        if type(body.get(key)) is not type(value) or body[key] != value:
            failures.append(f"stdout:{key}")
    for key in expected["absent_json_fields"]:
        if key in body:
            failures.append(f"stdout:unexpected:{key}")
    return body, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--dest", required=True, type=Path, help="New directory that will receive run originals")
    parser.add_argument("--scratch", required=True, type=Path)
    parser.add_argument("--record-primary", action="store_true")
    options = parser.parse_args()
    package = options.package.resolve(strict=True)
    dest = options.dest.resolve()
    scratch = options.scratch.resolve(strict=True)
    if options.record_primary:
        dest.relative_to(package / "evidence")
    baseline_file = package / "baseline.json"
    plan_file = package / "plan.json"
    baseline_hash = digest(baseline_file)
    plan_hash = digest(plan_file)
    plan = read_json(plan_file)
    candidate = plan["candidate"]
    candidate_file = (package / candidate["path"]).resolve(strict=True)
    candidate_file.relative_to(package)
    if baseline_hash != plan["baseline_sha256"] or digest(candidate_file) != candidate["sha256"]:
        raise SystemExit("Frozen baseline or candidate hash mismatch")
    if options.record_primary:
        for name in ("results.json", "defects.json", "submission.json"):
            if (package / name).exists():
                raise SystemExit(f"Original submission already exists: {name}")
    runtime = Path(sys.executable).resolve(strict=True)
    time_started = now()
    if dt.datetime.fromisoformat(time_started) <= dt.datetime.fromisoformat(plan["freeze"]["at"]):
        raise SystemExit("Run start must be after plan freeze")
    environment = {"LANG": "C", "LC_ALL": "C", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    dest.mkdir()
    run_id = f"RCN-001-{uuid.uuid4()}"
    actor = "Codex /root/e2e_finance（本地实验）" if options.record_primary else "local replay via run_plan.py"
    checks = []
    defects = []

    def path_for_report(path):
        if options.record_primary:
            return path.relative_to(package).as_posix()
        return path.relative_to(dest).as_posix()

    for check in plan["checks"]:
        check_id = check["id"]
        check_dest = dest / check_id
        check_dest.mkdir()
        operation = check["operation"]
        command = [str(runtime), *operation["argv"][1:]]
        with tempfile.TemporaryDirectory(prefix=f"{check_id}-", dir=scratch) as folder:
            working = Path(folder)
            working_candidate = working / "compare.py"
            shutil.copyfile(candidate_file, working_candidate)
            before_hash = digest(working_candidate)
            if before_hash != candidate["sha256"]:
                raise SystemExit(f"Wrong candidate staged for {check_id}")
            started = now()
            failure = None
            try:
                result = subprocess.run(
                    command, cwd=working, env=environment, stdin=subprocess.DEVNULL, capture_output=True,
                    timeout=operation["timeout_seconds"], check=False,
                )
                returncode, stdout, stderr = result.returncode, result.stdout, result.stderr
            except subprocess.TimeoutExpired as error:
                failure = "timeout"
                returncode, stdout, stderr = None, error.stdout or b"", error.stderr or b""
            stopped = now()
            after_hash = digest(working_candidate)
            observed_files = sorted(path.name for path in working.iterdir())

        stdout_file, stderr_file, receipt_file = (
            check_dest / "stdout.raw", check_dest / "stderr.raw", check_dest / "receipt.json"
        )
        stdout_file.write_bytes(stdout)
        stderr_file.write_bytes(stderr)
        write_json(receipt_file, {
            "run_id": run_id, "check_id": check_id, "run_started_at": time_started, "started_at": started,
            "finished_at": stopped, "executor": actor,
            "tool": {"executable": str(runtime), "version": platform.python_version(),
                     "implementation": platform.python_implementation(), "runner_sha256": digest(Path(__file__))},
            "candidate_id": candidate["id"], "candidate_path": candidate["path"],
            "candidate_sha256_before": before_hash, "candidate_sha256_after": after_hash,
            "baseline_sha256": baseline_hash, "plan_sha256": plan_hash,
            "environment": {"platform": platform.platform(), "work_directory": str(working), "process_env": environment,
                            "work_directory_entries_after": observed_files},
            "argv": command, "inputs": operation["argv"][3:], "timeout_seconds": operation["timeout_seconds"],
            "returncode": returncode, "runner_error": failure,
            "stdout": {"file": stdout_file.name, "bytes": len(stdout), "sha256": digest(stdout_file)},
            "stderr": {"file": stderr_file.name, "bytes": len(stderr), "sha256": digest(stderr_file)},
        })
        body, failures = score(check["expected"], returncode, stdout)
        if after_hash != before_hash:
            failures.append("candidate_changed")
        status = "not_run" if failure else ("failed" if failures else "passed")
        checks.append({
            "id": check_id, "status": status,
            "observation": {"exit_code": returncode, "parsed_stdout": body, "assertion_failures": failures,
                            "runner_error": failure},
            "evidence": [
                {"path": path_for_report(path), "sha256": digest(path), "locator": f"{run_id}/{check_id}/{path.name}"}
                for path in (receipt_file, stdout_file, stderr_file)
            ],
        })
        if status == "failed":
            defects.append({"id": f"D-{check_id}", "check_ids": [check_id], "status": "open",
                            "observed": failures, "impact": check["requirement_ids"], "retest": None})

    summary = {
        "planned": len(plan["checks"]),
        "executed": sum(check["status"] != "not_run" for check in checks),
        "passed": sum(check["status"] == "passed" for check in checks),
    }
    target = package if options.record_primary else dest
    write_json(target / "results.json", {
        "candidate_id": candidate["id"], "baseline_sha256": baseline_hash, "plan_sha256": plan_hash,
        "summary": summary, "checks": checks,
    })
    write_json(target / "defects.json", defects)
    if options.record_primary:
        write_json(package / "submission.json", {
            "id": "RCN-001-submission-local-v1",
            "candidate": {"id": candidate["id"], "artifacts": [{"path": candidate["path"], "sha256": candidate["sha256"]}]},
            "baseline_sha256": baseline_hash, "plan_sha256": plan_hash,
            "results": "results.json", "defects": "defects.json",
            "pre_execution_review": plan["freeze"]["pre_execution_review"], "run_id": run_id,
        })
    print(json.dumps({"run_id": run_id, **summary}, ensure_ascii=False))
    return int(summary["passed"] != summary["planned"])


if __name__ == "__main__":
    raise SystemExit(main())
