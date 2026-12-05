"""Compile and execute the synthetic status indicators, keeping native proof artifacts."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
FOLDER = HERE.name
FREEZE = "d1fb660e5f9ecb71593fdec255af855c5fbec8a0"
FULL = [list(bits) for bits in product("01", repeat=2)]
THIN = {"lamp_status": [["0", "0"], ["1", "1"]], "cabin_status": [["1", "1"]],
        "thermal_notice": FULL, "signal_notice": [["0", "1"], ["1", "0"]]}


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def frozen(name):
    path = HERE / name
    original = subprocess.check_output(["git", "show", f"{FREEZE}:{FOLDER}/{name}"], cwd=LAB)
    require(path.read_bytes() == original, f"freeze mismatch: {name}")
    return path


def call(args, env=None):
    return subprocess.run(args, env=env, text=True, capture_output=True, check=True, timeout=30)


def compile_program(output, component, variant):
    root = output / "build" / variant
    root.mkdir(parents=True, exist_ok=True)
    binary = root / component
    source = frozen(f"source/{component}.c")
    driver = frozen("source/driver.c")
    args = ["xcrun", "clang", "-O0", "-g", "-fprofile-instr-generate", "-fcoverage-mapping", "-fcoverage-mcdc",
            *(["-DDEFECT_CONTROL"] if variant == "defect-control" else []), str(driver), str(source), "-o", str(binary)]
    proc = call(args)
    receipt = {"compiled_at": utc(), "command": args, "stderr": proc.stderr, "binary_sha256": digest(binary),
               "source_sha256": digest(source), "driver_sha256": digest(driver)}
    save(root / f"{component}.json", receipt)
    return binary, receipt["binary_sha256"]


def observe(output, binary, inputs, number):
    where = output / f"{number}.profraw"
    proc = call([str(binary), *inputs], {**os.environ, "LLVM_PROFILE_FILE": str(where)})
    require(proc.returncode == 0 and proc.stderr == "" and proc.stdout.strip() in ("0", "1"), "invalid indicator result")
    return {"inputs": inputs, "value": int(proc.stdout), "stdout": proc.stdout, "at": utc(), "profraw": where.name}


def coverage_run(output, binary, component, vectors, target, build_sha):
    output.mkdir(parents=True)
    started_at = utc()
    runs = [observe(output, binary, inputs, number) for number, inputs in enumerate(vectors, 1)]
    merged = output / "coverage.profdata"
    call(["xcrun", "llvm-profdata", "merge", "-sparse", *(str(output / row["profraw"]) for row in runs),
          "-o", str(merged)])
    args = ["xcrun", "llvm-cov", "show", str(binary), f"-instr-profile={merged}", "--show-mcdc",
            "--show-branches=count", str(HERE / "source" / f"{component}.c")]
    raw = call(args).stdout
    report = output / "coverage.txt"
    report.write_text(raw, encoding="utf-8")
    save(output / "run.json", {"target": target, "component": component, "candidate": build_sha,
         "started_at": started_at, "runs": runs, "complete_for_submitted_campaign": True, "coverage_command": args,
         "report_sha256": digest(report), "profile_sha256": digest(merged),
         "raw_profiles": {item["profraw"]: digest(output / item["profraw"]) for item in runs}})


def collect_family(output, family, project):
    target = project["target"]
    component = project["trigger_component"]
    inputs = project["trigger"]
    approved_at = utc()
    plan = {"target": target, "author": project["author"], "reviewer": project["verifier"],
            "approved_at": approved_at, "frozen_at": utc(), "identity_source": "合成项目授权记录"}
    scope = {key: project[key] for key in ("authority", "target", "level", "components")}
    save(output / "fixtures/approved-plan.json", plan)
    save(output / "fixtures/approved-scope.json", scope)
    for label, items in (("full", project["items"]), ("incomplete", project["items"][:-1])):
        for item in items:
            save(output / "fixtures/delivered" / label / (item + ".json"),
                 {"document_type": item, "target": target, "authority": project["authority"],
                  "reference": f"{FOLDER}/projects.json#/{family}", "synthetic": True})

    build = {name: compile_program(output, name, "current") for name in project["components"]}
    fault, old_sha = compile_program(output, component, "defect-control")
    fault_path = output / "retest/initial"
    fault_path.mkdir(parents=True)
    initial = {"finding": family.upper() + "-TRIGGER", "target": target, "component": component,
               "candidate": old_sha, "observation": observe(fault_path, fault, inputs, 1)}
    require(initial["observation"]["value"] != project["expected"], "defect control did not expose original issue")
    initial["recorded_at"] = utc()
    save(fault_path / "finding.json", initial)

    for campaign in ("full", "thin"):
        for name, (binary, checksum) in build.items():
            coverage_run(output / campaign / name, binary, name, FULL if campaign == "full" else THIN[name], target, checksum)

    for label, (binary, checksum) in (("repaired", build[component]), ("still-fails", (fault, old_sha))):
        where = output / "retest" / label
        where.mkdir()
        accepted = {"role": "合成候选选择", "target": target, "candidate": checksum,
                    "finding": initial["finding"], "initial_sha256": digest(fault_path / "finding.json")}
        save(where / "accepted-candidate.json", accepted)
        result = {"target": target, "candidate": checksum, "component": component, "reviewer": plan["reviewer"],
                  "finding": initial["finding"], "initial_sha256": accepted["initial_sha256"],
                  "started_at": utc(), "observation": observe(where, binary, inputs, 1)}
        save(where / "run.json", result)
    first_run = min(json.loads((output / "full" / name / "run.json").read_text())["started_at"] for name in build)
    save(output / "fixtures/independence.json", {
        "reviewer_record": {**plan, "started_at": first_run},
        "self_review": {**plan, "reviewer": plan["author"], "started_at": first_run},
        "unknown_reviewer": {**plan, "reviewer": None, "started_at": first_run},
        "late_review": {**plan, "approved_at": first_run, "started_at": first_run},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new evidence directory")
    output = parser.parse_args().output.resolve()
    inputs = [frozen(name) for name in ("projects.json", "matrix.json", "expected.json", "source/driver.c")]
    projects = json.loads(inputs[0].read_text(encoding="utf-8"))
    output.mkdir()
    save(output / "capture.json", {"fixture_commit": FREEZE, "started_at": utc(),
         "operator": "Codex 本机确定性实验；批准对象及独立角色字段均为合成输入",
         "tools": {name: call(["xcrun", name, "--version"]).stdout for name in ("clang", "llvm-cov", "llvm-profdata")},
         "inputs": {path.name: digest(path) for path in inputs}})
    for family, project in projects.items():
        collect_family(output / family, family, project)


if __name__ == "__main__":
    main()
