"""Recheck NASA candidate transitions with the unchanged initial assessment."""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace


OLD = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().parents[1] / "run.py")))
BASE = OLD.BASE
ARCHIVE = "7b5147800a80829f11af446e2ecc374d0a9ae391"
DESIGN = "fa424cc11fd18238c214a0624ff3f28c76bd1e1f"
SKILL = "ca0091ac6057e6f4fdedd2f7f8dd613e47744d32"
CASE = f"{OLD.CASE}/validator-recheck"
OUT = f"{CASE}/generated"
RUNS = f"{OUT}/runs.json"
MAPS = f"{OUT}/mappings.json"
PLAN = f"{OUT}/plans.json#/coverage"
ARCHIVED_EXPECTED = {
    "old-coverage-only": (), "fixed-code-only": (), "fixed-coverage-independent": (), "both-with-fixed-evidence": (),
    "old-plan-on-fixed": ("/plan:", "approved plan for the initial finding, candidate and target"),
    "old-evidence-on-fixed": ("/coverage/receipt:", "bind to the current reviewed candidate"),
    "missing-original": ("/runs/original:", "replay the original trigger"),
}


def archive_original(root):
    listed = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", ARCHIVE, OLD.OUT], cwd=BASE.LAB, text=True)
    for name in listed.splitlines():
        BASE.archived(root, name, ARCHIVE)
    for name in (BASE.PROJECTS, OLD.SOURCE_OLD, OLD.SOURCE_FIXED, OLD.FIXED, f"{OLD.FIXED}.json"):
        BASE.archived(root, name, ARCHIVE)
    BASE.archived(root, f"{CASE}/DESIGN.md", DESIGN)


def capture(root, original):
    binary = BASE.LAB / OLD.FIXED
    candidate = BASE.digest(binary)
    BASE.require(candidate == original["candidate"], "repair executable differs from the previous approved candidate")
    runs = {}
    for label in ("repair", "other-repair"):
        path = root / OUT / label
        path.mkdir(parents=True)
        started = datetime.now(timezone.utc).isoformat()
        rows = []
        for bits, expected in OLD.ORACLE.items():
            profile = f"{bits}.profraw"
            observation = BASE.observe([str(binary)], list(bits), path / profile)
            BASE.require(observation["stdout"] == expected, f"unexpected repaired observation: {bits}")
            rows.append({**observation, "value": int(observation["stdout"]), "profraw": profile})
        merged = path / "coverage.profdata"
        BASE.invoke(["xcrun", "llvm-profdata", "merge", "-sparse", *(str(path / row["profraw"]) for row in rows), "-o", str(merged)])
        table = BASE.invoke(["xcrun", "llvm-cov", "show", str(binary), f"-instr-profile={merged}", "--show-mcdc",
                             "--show-branches=count", OLD.SOURCE_FIXED]).stdout
        (path / "coverage.txt").write_text(table, encoding="utf-8")
        runs[label] = {"candidate": candidate, "artifact": OLD.FIXED, "target": original["target"], "verifier": original["verifier"],
                       "component": "signal_notice", "run_id": f"signal-candidate-transition-{label}", "started_at": started,
                       "complete_for_submitted_campaign": True, "runs": rows, "report_sha256": BASE.digest(path / "coverage.txt"),
                       "profile_sha256": BASE.digest(merged),
                       "raw_profiles": {row["profraw"]: BASE.digest(path / row["profraw"]) for row in rows}}
    BASE.require(BASE.digest(binary) == candidate, "repair executable changed during capture")
    BASE.write(root, RUNS, runs)


def bind(root, original):
    runs = OLD.read(root, RUNS)
    original_mapping = OLD.read(root, OLD.MAPS)["fixed"]["vectors"]
    mappings = {}
    for label, receipt in runs.items():
        folder = root / OUT / label
        BASE.require(receipt["candidate"] == original["candidate"] == BASE.digest(root / OLD.FIXED) and
                     receipt["target"] == original["target"] and receipt["artifact"] == OLD.FIXED and
                     receipt["complete_for_submitted_campaign"] is True and receipt["component"] == "signal_notice" and
                     {"".join(row["inputs"]): row["stdout"] for row in receipt["runs"]} == OLD.ORACLE and
                     receipt["report_sha256"] == BASE.digest(folder / "coverage.txt") and
                     receipt["profile_sha256"] == BASE.digest(folder / "coverage.profdata") and
                     set(receipt["raw_profiles"]) == {row["profraw"] for row in receipt["runs"]} and
                     all(BASE.digest(folder / name) == digest for name, digest in receipt["raw_profiles"].items()),
                     f"unbound repaired native input: {label}")
        mappings[label] = {"receipt": f"{RUNS}#/{label}", "receipt_sha256": BASE.digest(root / RUNS),
                           "report_sha256": receipt["report_sha256"], "vectors": original_mapping}
    BASE.require(runs["repair"]["run_id"] != runs["other-repair"]["run_id"] and
                 runs["repair"]["started_at"] != runs["other-repair"]["started_at"], "distinct run control required")
    BASE.write(root, MAPS, mappings)


def new_cases(root):
    plan = OLD.read(root, OLD.PLANS)["fixed"]
    BASE.write(root, f"{OUT}/plans.json", {"coverage": {**plan, "receipt": f"{RUNS}#/repair", "receipt_sha256": BASE.digest(root / RUNS)}})
    base = OLD.read(root, f"{OLD.OUT}/assessments/both-with-fixed-evidence.json")
    base["scope_review"]["sources"].append(PLAN)
    coverage, behavior = base["retest"]["findings"]
    coverage["plan"] = PLAN
    coverage["coverage"] = {"receipt": f"{RUNS}#/repair", "table": f"{OUT}/repair/coverage.txt", "mapping": f"{MAPS}#/repair"}
    for scenario in behavior["runs"].values():
        scenario["execution"]["receipt"] = f"{RUNS}#/repair"
    for check in base["checks"]:
        check["evidence"] = list(coverage["coverage"].values()) if check["requirement"] == OLD.COVERAGE else [f"{RUNS}#/repair"]

    cases = {}
    for name, field, value, expected in (
        ("fresh-both", None, None, ()),
        ("fresh-old-table", "table", f"{OLD.OUT}/old/coverage.txt", ("/coverage/table:", "report digest")),
        ("fresh-old-mapping", "mapping", f"{OLD.MAPS}#/old", ("/coverage/mapping:", "same complete run")),
        ("fresh-cross-run-mapping", "mapping", f"{MAPS}#/other-repair", ("/coverage/mapping:", "same complete run")),
        ("fresh-no-trigger", None, None, ("/runs/original:", "replay the original trigger")),
    ):
        record = deepcopy(base)
        record["case_id"] = name
        if field:
            record["retest"]["findings"][0]["coverage"][field] = value
        if name == "fresh-no-trigger":
            del record["retest"]["findings"][1]["runs"]["original"]
        path = f"{OUT}/assessments/{name}.json"
        BASE.write(root, path, record)
        cases[name] = path, expected
    return cases


def validate(skill, root, cases, *, reverse=False):
    results = {}
    for key in reversed(cases) if reverse else cases:
        path, expected = cases[key]
        record = OLD.read(root, path)
        prior = record["retest"]["prior"]
        process = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root), "--record", path,
                                  "--retest-for", prior], capture_output=True, text=True, timeout=5, check=False)
        text = (process.stdout or process.stderr).strip()
        BASE.require(process.returncode == (1 if expected else 0) and all(part in text for part in expected),
                     f"unexpected outcome for {key}: {text}")
        if key in ("missing-original", "fresh-no-trigger"):
            BASE.require("/coverage/" not in text, "new coverage must be accepted when only the behavioral trigger is missing")
        results[key] = {"accepted": process.returncode == 0, "decision": record["decision"],
                        "effective_eligibility": record["release_eligibility"] if process.returncode == 0 else "blocked", "diagnostic": text}
    return results


def run(skill, root, evidence):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "references", "profiles"], cwd=skill)
    BASE.require(head == SKILL and not dirty, "use the frozen Skill revision")
    archive_original(root)
    initial_sha = BASE.digest(root / OLD.INITIAL)
    original = OLD.read(root, OLD.RUNS)["fixed"]
    if evidence:
        (root / OUT).mkdir(parents=True)
        for label in ("repair", "other-repair"):
            shutil.copytree(evidence / label, root / OUT / label)
        shutil.copyfile(evidence / "runs.json", root / RUNS)
    else:
        capture(root, original)
    bind(root, original)
    cases = {key: (f"{OLD.OUT}/assessments/{key}.json", expected) for key, expected in ARCHIVED_EXPECTED.items()}
    cases.update(new_cases(root))
    results = validate(skill, root, cases)
    BASE.require(results == validate(skill, root, cases, reverse=True) and BASE.digest(root / OLD.INITIAL) == initial_sha,
                 "review order dependence or historical initial record changed")
    BASE.write(root, f"{OUT}/results.json", {"skill_commit": SKILL, "archive_commit": ARCHIVE, "design_commit": DESIGN,
                                           "initial": OLD.INITIAL, "initial_sha256": initial_sha, "validator": results})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, help="regrade a previously saved live capture")
    args = parser.parse_args()
    BASE.require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        run(args.skill.resolve(), root, args.evidence)
        shutil.copytree(root / OUT, args.output)
