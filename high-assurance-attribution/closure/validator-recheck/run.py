"""Replay the same ECU runs and exercise the shipped closure gate."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace


FIXTURE = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().parents[1] / "run.py")))
BASE = FIXTURE.BASE
ARCHIVE = "f72f87916a4d24fa9a3e23d10d7bd1c80d0d939d"
DESIGN = "f52a3edffa63ce2e6ce84da51fa6b781403ab917"
SKILL = "27f81d512d9f9f94fec9e916006759e0c3b14fa9"
CASE = f"{FIXTURE.CASE}/validator-recheck"
OUT = f"{CASE}/generated"
RUNS = f"{OUT}/runs.json"
SUPPLEMENTS = f"{OUT}/supplements.json"
PLAN = f"{OUT}/retest-plan.json#/ecu"
PRIMARY, OTHER = FIXTURE.PRIMARY, FIXTURE.OTHER
GREEN_OLD = "ecu-old-config-11"
KINDS = FIXTURE.KINDS


def rerecord(root, manifest, initial_output):
    candidate = BASE.digest(root / BASE.MANIFEST)
    BASE.require(BASE.digest(root / BASE.FIXED) == manifest["nominal_provider"]["sha256"] and
                 BASE.digest(root / BASE.GATEWAY) == manifest["adapter"]["sha256"], "candidate inputs changed")
    runs, supplements = {}, {}
    for label, inputs, config in [(PRIMARY, ["1", "0"], FIXTURE.BEFORE), (OTHER, ["1", "0"], FIXTURE.BEFORE),
                                  (GREEN_OLD, ["1", "1"], FIXTURE.BEFORE),
                                  *((f"ecu-fixed-{state}", list(state), FIXTURE.AFTER) for state in FIXTURE.EXPECTED)]:
        runs[label], supplements[label] = FIXTURE.collect(root, label, inputs, candidate, config)
    BASE.require(runs[PRIMARY]["observation"] == runs[OTHER]["observation"] == initial_output and
                 runs[GREEN_OLD]["observation"]["stdout"] == FIXTURE.EXPECTED["11"], "replay changed the designed controls")
    BASE.require(all(supplements[PRIMARY][kind]["payload"] == supplements[OTHER][kind]["payload"] for kind in KINDS),
                 "wrong-run control differs beyond its identity")
    BASE.write(root, RUNS, runs)
    receipt_sha = BASE.digest(root / RUNS)
    for key, values in supplements.items():
        for kind, item in values.items():
            BASE.require(item["binding"]["run_id"] == runs[key]["run_id"] and
                         item["binding"]["observation_sha256"] == FIXTURE.observation_digest(runs[key]["observation"]),
                         "cannot project an unbound native supplement")
            item["kind"] = kind
            item["binding"].update(receipt=f"{RUNS}#/{key}", observation="/observation", receipt_sha256=receipt_sha)
    BASE.write(root, SUPPLEMENTS, supplements)
    return candidate, runs


def execution(run, supplements):
    return {"execution": {"receipt": f"{RUNS}#/{run}", "candidate": "/candidate", "candidate_artifact": "/artifact",
                          "target": "/target", "verifier": "/verifier", "run_id": "/run_id", "observation": "/observation",
                          "inputs": "/inputs", "output": "/stdout"},
            "supplements": {kind: f"{SUPPLEMENTS}#/{source}/{kind}" for kind, source in supplements.items()}}


def record_phase(template, case, state, diagnosis, runs=None):
    record = deepcopy(template)
    record["case_id"] = case
    record["scope_review"]["sources"].append(PLAN)
    entry = {"id": "ecu-cause-unknown", "status": state, "plan": PLAN, "diagnosis": diagnosis}
    if runs is not None:
        entry["runs"] = runs
    record["retest"] = {"prior": FIXTURE.INITIAL, "findings": [entry]}
    return record


def scenario_reports(root, original, confirmed, closed, candidate):
    scenario_ids = {"00": "invalid-stale", "01": "invalid-fresh", "10": "original", "11": "valid-fresh"}
    BASE.write(root, f"{OUT}/retest-plan.json", {"ecu": {"finding_id": original["findings"][0]["id"], "target": FIXTURE.TARGET,
        "original_target": "/target", "fixed_candidate": candidate, "diagnostic_supplements": list(KINDS), "retest_supplements": list(KINDS),
        "versions": {"configuration": BASE.digest(root / FIXTURE.AFTER), "dependency": BASE.digest(root / BASE.FIXED)},
        "scenarios": {name: {"inputs": list(bits), "expected": FIXTURE.EXPECTED[bits]} for bits, name in scenario_ids.items()}}})
    correct = {name: execution(f"ecu-fixed-{bits}", dict.fromkeys(KINDS, f"ecu-fixed-{bits}")) for bits, name in scenario_ids.items()}
    complete = execution(PRIMARY, dict.fromkeys(KINDS, PRIMARY))
    cases = {}
    controls = {}
    cases["partial-open"] = record_phase(original, "partial-open", "open", execution(PRIMARY, {"configuration": PRIMARY}))
    cases["confirmed-open"] = record_phase(confirmed, "confirmed-open", "open", complete)
    cases["closed"] = record_phase(closed, "closed", "closed", complete, correct)
    cases["closed"]["checks"][0]["evidence"] = [PLAN, *(f"{RUNS}#/ecu-fixed-{bits}" for bits in scenario_ids)]

    for name, keys, reason in (
        ("configuration-only", ["configuration"], "missing usable same-run supplements: dependency, exchange"),
        ("dependency-only", ["dependency"], "missing usable same-run supplements: configuration, exchange"),
        ("no-call", ["configuration", "dependency"], "missing usable same-run supplements: exchange"),
    ):
        cases[name] = record_phase(cases["closed"], name, "closed", execution(PRIMARY, dict.fromkeys(keys, PRIMARY)), correct)
        controls[name] = ("/diagnosis/supplements:", reason)
    for name, source in (("wrong-run", dict.fromkeys(KINDS, OTHER)),
                         ("wrong-call", {"configuration": PRIMARY, "dependency": PRIMARY, "exchange": OTHER})):
        cases[name] = record_phase(cases["closed"], name, "closed", execution(PRIMARY, source), correct)
        controls[name] = ("/diagnosis/supplements/exchange:", "does not belong to this run: run_id, receipt")
    no_trigger = {key: value for key, value in correct.items() if key != "original"}
    for name, runs, position, reason in (
        ("no-original", no_trigger, "/runs/original:", "replay the original trigger"),
        ("wrong-trigger", {**correct, "original": correct["valid-fresh"]}, "/runs/original/execution:", "approved trigger inputs"),
        ("stale-trigger", {**correct, "original": complete}, "/runs/original/supplements/configuration:", "SHA-256 differs from the approved repair"),
        ("stale-green", {**correct, "valid-fresh": execution(GREEN_OLD, dict.fromkeys(KINDS, GREEN_OLD))},
         "/runs/valid-fresh/supplements/configuration:", "SHA-256 differs from the approved repair"),
    ):
        cases[name] = record_phase(cases["closed"], name, "closed", complete, runs)
        controls[name] = (position, reason)
    cases["no-ledger"] = deepcopy(cases["closed"])
    cases["no-ledger"]["case_id"] = "no-ledger"
    del cases["no-ledger"]["retest"]
    controls["no-ledger"] = ("/retest:", "expected an object")
    return cases, controls


def validate(skill, root, cases, controls, *, reverse=False):
    results = {}
    for key in reversed(cases) if reverse else cases:
        path = f"{OUT}/assessments/{key}.json"
        BASE.write(root, path, cases[key])
        check = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root),
                                "--record", path, "--retest-for", FIXTURE.INITIAL], capture_output=True, text=True,
                               check=False, timeout=5)
        diagnostic = (check.stdout or check.stderr).strip()
        BASE.require(check.returncode == (1 if key in controls else 0), f"unexpected disposition for {key}: {diagnostic}")
        if key in controls:
            BASE.require(all(text in diagnostic for text in controls[key]), f"missing specific rejection for {key}: {diagnostic}")
        if key == "stale-green":
            BASE.require(len(diagnostic.splitlines()) == 1, "old green configuration must fail on version alone")
        results[key] = {"accepted": check.returncode == 0, "submitted_decision": cases[key]["decision"],
                        "diagnostic": diagnostic}
    return results


def run(skill, root):
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "profiles", "references"], cwd=skill)
    BASE.require(actual == SKILL and not dirty, "use the frozen Skill revision")
    BASE.archived(root, f"{CASE}/DESIGN.md", DESIGN)
    confirmed_file = f"{FIXTURE.GEN}/assessments/complete-same-run.json"
    closed_file = f"{FIXTURE.GEN}/assessments/directed-closure.json"
    for name in (FIXTURE.INITIAL, BASE.RECEIPTS, BASE.MANIFEST, BASE.GATEWAY, BASE.FIXED, BASE.PROJECTS,
                 f"{BASE.OUT}/ecu-approved.json", FIXTURE.TRACE, FIXTURE.BEFORE, FIXTURE.AFTER,
                 FIXTURE.RX, FIXTURE.SX, f"{FIXTURE.GEN}/closure.json", confirmed_file, closed_file):
        BASE.archived(root, name, ARCHIVE)
    original, confirmed, closed = (json.loads((root / path).read_text()) for path in (FIXTURE.INITIAL, confirmed_file, closed_file))
    manifest = json.loads((root / BASE.MANIFEST).read_text())
    initial_run = json.loads((root / BASE.RECEIPTS).read_text())["gateway"]
    candidate, runs = rerecord(root, manifest, initial_run["observation"])
    BASE.require(candidate == initial_run["candidate"] == original["scope"]["candidate"], "initial candidate association changed")
    cases, controls = scenario_reports(root, original, confirmed, closed, candidate)
    first = validate(skill, root, cases, controls)
    BASE.require(first == validate(skill, root, cases, controls, reverse=True), "validator result changed in reverse")
    BASE.write(root, f"{OUT}/results.json", {"skill_commit": SKILL, "base_commit": ARCHIVE, "design_commit": DESIGN,
        "native_runs": len(runs), "results": first})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    BASE.require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        run(args.skill.resolve(), root)
        shutil.copytree(root / OUT, args.output)
