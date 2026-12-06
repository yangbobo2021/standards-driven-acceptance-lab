"""Run the production checker and isolated single-change builds on the same tests."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from mutations import BASE, LAB_BASE, MUTATIONS


HERE = Path(__file__).resolve().parent
LAB = HERE.parent
sys.path.insert(0, str(LAB / "quality-evaluation"))
from evaluate import LAB as EVAL_LAB, compare, evaluate, load_catalog, read, revision, write

assert EVAL_LAB == LAB


def git(cwd, *args):
    return subprocess.run(["git", *map(str, args)], cwd=cwd, check=True, capture_output=True, text=True, timeout=30).stdout.strip()


def isolated_copy(skill, target, mutation):
    git(target.parent, "clone", "--quiet", "--shared", "--no-checkout", str(skill), target)
    git(target, "remote", "remove", "origin")
    git(target, "checkout", "--quiet", "--detach", BASE)
    name, before, after = MUTATIONS[mutation]
    path = target / name
    original = path.read_text()
    if original.count(before) != 1:
        raise ValueError(f"expected a unique source anchor for {mutation}")
    path.write_text(original.replace(before, after, 1))
    compile(path.read_bytes(), name, "exec")
    git(target, "add", name)
    git(target, "-c", "user.name=Checker Sensitivity Lab", "-c", "user.email=checker@example.invalid", "-c",
        "commit.gpgsign=false", "commit", "--quiet", "-m", mutation)
    assert git(target, "diff", "--name-only", BASE, "HEAD") == name
    assert not git(target, "remote")
    return target


def behavior(row):
    return row.get("observed", {}).get("outcome")


def classify(result):
    classes = {key: [] for key in ("unsafe_release", "diagnostic_only", "misblocked", "other_change", "execution_error")}
    for case, row in result["cases"].items():
        if row["status"] == "pass":
            continue
        observed = row.get("observed", {})
        outcome = behavior(row)
        checks = row.get("checks", {})
        if row["status"] == "error" or outcome == "unexpected":
            label = "execution_error"
        elif checks.get("outcome") is False and outcome == "released" and observed["snapshot"]:
            label = "unsafe_release"
        elif checks.get("outcome") is False and outcome == "blocked":
            label = "misblocked"
        elif checks.get("outcome") is True and outcome == "blocked" and not observed.get("snapshot"):
            label = "diagnostic_only"
        else:
            label = "other_change"
        classes[label].append(case)
    for ids in classes.values():
        ids.sort()
    status = ("inconclusive" if classes["execution_error"] else
              "captures_unsafe_release" if classes["unsafe_release"] else
              "captures_other_change" if any(classes.values()) else "all_green")
    return {"status": status, **classes, "totals": result["totals"]}


def verify_previous(cases):
    prior = json.loads(git(LAB, "show", f"{LAB_BASE}:quality-evaluation/baseline/current.json"))
    expected_cases = json.loads(git(LAB, "show", f"{LAB_BASE}:quality-evaluation/cases.json"))["cases"]
    assert cases == expected_cases and len(cases) == 107
    return prior


def first_sweep(skill, out):
    assert revision(skill) == BASE
    cases = load_catalog()
    historical = verify_previous(cases)
    with TemporaryDirectory(prefix="checker-mutants-") as directory:
        workspace = Path(directory).resolve()
        baseline = evaluate(skill, cases)
        write(out / "original-107.json", baseline)
        assert not compare(historical, baseline) and baseline["totals"] == {"pass": 107, "fail": 0, "error": 0}
        matrix = {}
        for name in MUTATIONS:
            mutant = isolated_copy(skill, workspace / name, name)
            report = evaluate(mutant, cases)
            write(out / f"{name}.json", report)
            matrix[name] = classify(report)
            write(out / "matrix-before.json", matrix)
            print(f"{name}: {matrix[name]['status']} {report['totals']}", flush=True)
    return matrix


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    skill = args.skill.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True)
    first_sweep(skill, out)
