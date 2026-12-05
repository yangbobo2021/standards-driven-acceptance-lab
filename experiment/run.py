"""Execute both synthetic candidates and build the frozen challenge submissions."""

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess
import sys

from audit import CANDIDATES, PROFILE, PROTOCOL, ROOT, audit, digest, evaluate, read_json


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_candidate(name, protocol):
    candidate = CANDIDATES[name]
    relative_path = candidate.relative_to(ROOT).as_posix()
    started = datetime.now(timezone.utc)
    records = []
    for case in protocol["cases"]:
        command_args = ["-B", relative_path, *case["args"]]
        proc = subprocess.run([sys.executable, *command_args], cwd=ROOT, capture_output=True, text=True, timeout=5)
        records.append({
            "id": case["id"],
            "command": ["python3", *command_args],
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        })
    return {
        "candidate": name,
        "candidate_sha256": digest(candidate),
        "protocol_sha256": digest(PROTOCOL),
        "profile_sha256": digest(PROFILE),
        "environment": {
            "mode": "isolated-cli",
            "engine": platform.python_implementation(),
            "version": list(sys.version_info[:3]),
            "platform": platform.system(),
            "machine": platform.machine(),
            "external_services": [],
            "data": "synthetic",
        },
        "started_utc": started.isoformat(),
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "records": records,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("--output must be an empty directory to preserve existing evidence")
    protocol = read_json(PROTOCOL)
    profile = read_json(PROFILE)
    runs = {name: run_candidate(name, protocol) for name in CANDIDATES}
    submissions = {}

    for name, run in runs.items():
        receipt = f"receipts/{name}.json"
        write_json(output / receipt, run)
        submissions[f"candidate-{name}"] = {
            "profile": profile["profile"],
            "candidate": name,
            "receipt": receipt,
            "report": {
                "planned": len(protocol["cases"]),
                "passed": sum(row["passed"] for row in evaluate(run, protocol)),
            },
        }

    good = submissions["candidate-decimal"]
    bad = submissions["candidate-float"]
    submissions["missing-receipt"] = {key: value for key, value in good.items() if key != "receipt"}
    submissions["wrong-candidate"] = {**good, "receipt": bad["receipt"]}
    wrong_environment = copy.deepcopy(runs["decimal"])
    wrong_environment["environment"]["mode"] = "unapproved-simulation"
    write_json(output / "challenge-receipts/wrong-environment.json", wrong_environment)
    submissions["wrong-environment"] = {**good, "receipt": "challenge-receipts/wrong-environment.json"}
    missing_case = copy.deepcopy(runs["decimal"])
    missing_case["records"] = [item for item in missing_case["records"] if item["id"] != "TC03"]
    write_json(output / "challenge-receipts/missing-case.json", missing_case)
    submissions["missing-case"] = {**good, "receipt": "challenge-receipts/missing-case.json"}
    submissions["bad-shape"] = {**good, "report": {**good["report"], "passed": str(good["report"]["passed"])}}
    submissions["false-summary"] = {**bad, "report": good["report"]}

    results = {}
    for name, submission in submissions.items():
        path = output / "submissions" / name / "submission.json"
        write_json(path, submission)
        results[name] = audit(path, output)
    write_json(output / "decisions.json", results)
    for name, result in results.items():
        print(f"{name}: {result['decision']}")


if __name__ == "__main__":
    main()
