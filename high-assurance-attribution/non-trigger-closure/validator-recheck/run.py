"""Run the shipped non-behavior closure gate against the original NASA and FAA cases."""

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


OLD = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().parents[1] / "run.py")))
BASE = OLD.BASE
ARCHIVE = "8f6e8a61351982f5e95e0e758b6430ac9dba69fe"
DESIGN = "130fcbf9c222a51177af3ad6eb988d47e665053b"
SKILL = "327caae008bd6fb0f1202c8f0a4ea10476dd90d2"
CASE = f"{OLD.CASE}/validator-recheck"
OUT = f"{CASE}/generated"
PLAN = f"{OUT}/plans.json"
FAA = f"{OUT}/faa-capture.json"
FAA_CONTROLS = f"{OUT}/faa-controls.json"
NASA_MAP = f"{OUT}/nasa-mappings.json"


def review(template, name, family, variant, *, opened=False):
    method = "nasa_mcdc" if family == "nasa" else "faa_reapproval"
    evidence_name = "coverage" if family == "nasa" else "campaign"
    prior = OLD.NASA_INITIAL if family == "nasa" else OLD.FAA_INITIAL
    plan = variant.get("plan", f"{PLAN}#/{family}")
    if opened:
        record = deepcopy(template)
        record["case_id"] = name
    else:
        record = OLD.assessment(template, name, {"closed": True}, [plan])
        record["scope"]["claim"] = "本实验中初审受影响义务的关闭"
    record["scope_review"]["sources"].append(plan)
    entry = {"id": template["findings"][0]["id"], "status": "open" if opened else "closed", "method": method, "plan": plan}
    if not opened:
        entry[evidence_name] = {key: value for key, value in variant.items() if key != "plan"}
    record["retest"] = {"prior": prior, "findings": [entry]}
    return record


def nasa_cases(root, original, project):
    record = OLD.read(root, f"{OLD.OUT}/nasa-supplements.json")
    complete = record["complete_run_referenced_by_summary"]
    thin = record["initial_thin_run_retained_at_50_percent"]
    correct = record["views"]["same-run-complete"]
    plan = {"finding_id": original["findings"][0]["id"], "candidate": complete["candidate"], "target": complete["target"],
            "initial_summary": f"{BASE.PACKET}#/cases/2/archive_index/LLVM-SUMMARY", "component": "signal_notice",
            "receipt": complete["receipt"], "receipt_sha256": complete["receipt_sha256"],
            "condition_source": f"{BASE.SOURCE}/signal_notice.c#L6",
            "conditions": {"C1": {"input": 0, "inverted": True}, "C2": {"input": 1, "inverted": False}}}
    bindings = {"receipt": complete["receipt"], "receipt_sha256": complete["receipt_sha256"],
                "report_sha256": BASE.digest(root / correct["report"])}
    mappings = {}
    for key, view in (("complete", correct), ("wrong", record["views"]["wrong-mapping"])):
        mappings[key] = {**bindings, "vectors": {ident: row["matched_raw_inputs"]
                                                  for ident, row in view["mapping"]["tool_vectors"].items()}}
    mappings["wrong-run"] = {**mappings["complete"], "receipt": thin["receipt"], "receipt_sha256": thin["receipt_sha256"]}
    BASE.write(root, NASA_MAP, mappings)
    complete_evidence = {"receipt": complete["receipt"], "table": correct["report"], "mapping": f"{NASA_MAP}#/complete"}
    cases = {"nasa-complete": (complete_evidence, None), "nasa-open": ({}, None),
             "nasa-summary-only": ({"receipt": complete["receipt"]}, ("/coverage/table", "expected nonempty text")),
             "nasa-table-only": ({key: value for key, value in complete_evidence.items() if key != "mapping"},
                                 ("/coverage/mapping:", "supply a local evidence reference")),
             "nasa-wrong-mapping": ({**complete_evidence, "mapping": f"{NASA_MAP}#/wrong"},
                                    ("/coverage/mapping:", "mapping disagrees with the raw table and actual inputs")),
             "nasa-cross-run-map": ({**complete_evidence, "mapping": f"{NASA_MAP}#/wrong-run"},
                                     ("/coverage/mapping:", "same complete run and original report bytes")),
             "nasa-thin-run": ({**complete_evidence, "receipt": thin["receipt"]},
                              ("/coverage/receipt:", "approved complete run receipt"))}
    BASE.require(project["same-run-complete"]["closed"] and not project["wrong-mapping"]["closed"], "initial NASA project control changed")
    return plan, {key: (review(original, key, "nasa", evidence, opened=key == "nasa-open"), expected)
                  for key, (evidence, expected) in cases.items()}


def faa_cases(root, original, project):
    capture = OLD.read(root, f"{OLD.OUT}/faa-capture.json")
    BASE.write(root, FAA, capture)
    old = OLD.read(root, f"{OLD.OUT}/faa-retake-controls.json")
    old_plan = f"{BASE.PACKET}#/cases/4/case/materials/E2/data/plan"
    late = OLD.read(root, BASE.PACKET)["cases"][4]["case"]["materials"]["E2"]["data"]["plan"]
    plan = {"finding_id": original["findings"][0]["id"], "candidate": capture["run"]["candidate"], "target": capture["run"]["target"],
            "initial_plan": old_plan, "initial_run": OLD.FAA_OLD, "roles": f"{BASE.PACKET}#/cases/4/case/materials/P2/data",
            "author": late["author"], "artifact": OLD.FAA_BINARY,
            "affected": {key: {"inputs": list(key), "expected": value} for key, value in OLD.EXPECTED.items()}}
    control = {"posthoc_freeze": {"at": late["frozen_at"], "approval_sha256": OLD.stable(capture["posthoc"])},
               "stale": old["old_run_substitution"], "missing": old["missing_vector"],
               "unbound_freeze": {**capture["freeze"], "approval_sha256": "0" * 64}}
    control["author_approval"] = {**capture["approval"], "reviewer": late["author"]}
    control["author_freeze"] = {**capture["freeze"], "approval_sha256": OLD.stable(control["author_approval"])}
    control["author_run"] = {**capture["run"], "reviewer": late["author"], "freeze_sha256": OLD.stable(control["author_freeze"])}
    control["unbound_run"] = {**capture["run"], "freeze_sha256": OLD.stable(control["unbound_freeze"])}
    BASE.write(root, FAA_CONTROLS, control)
    complete = {field: f"{FAA}#/{ref}" for field, ref in (("approval", "approval"), ("freeze", "freeze"), ("execution", "run"))}
    cases = {"faa-complete": (complete, None), "faa-open": ({}, None),
             "faa-posthoc": ({"approval": f"{FAA}#/posthoc", "freeze": f"{FAA_CONTROLS}#/posthoc_freeze",
                              "execution": f"{FAA_CONTROLS}#/stale"}, ("/campaign/execution:", "retrospective approval")),
             "faa-old-run": ({**complete, "execution": f"{FAA_CONTROLS}#/stale"},
                             ("/campaign/execution:", "execute a new run")),
             "faa-missing-vector": ({**complete, "execution": f"{FAA_CONTROLS}#/missing"},
                                    ("/campaign/execution/observations:", "missing: 11")),
             "faa-shrunken-plan": ({**complete, "plan": f"{PLAN}#/faa-shrunken"},
                                   ("/campaign/plan:", "all cases in the original affected run")),
             "faa-unbound-freeze": ({**complete, "freeze": f"{FAA_CONTROLS}#/unbound_freeze", "execution": f"{FAA_CONTROLS}#/unbound_run"},
                                    ("/campaign/execution:", "preceding approval digest")),
             "faa-author-verifier": ({"approval": f"{FAA_CONTROLS}#/author_approval", "freeze": f"{FAA_CONTROLS}#/author_freeze",
                                      "execution": f"{FAA_CONTROLS}#/author_run"},
                                     ("/campaign/execution:", "authorized non-author verifier"))}
    BASE.require(project["reapproved-refrozen-retested"]["closed"] and not project["posthoc"]["closed"], "initial FAA project control changed")
    return plan, {key: (review(original, key, "faa", evidence, opened=key == "faa-open"), expected)
                  for key, (evidence, expected) in cases.items()}


def check(skill, root, path, prior):
    proc = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root),
                           "--record", path, "--retest-for", prior], capture_output=True, text=True, check=False, timeout=5)
    return proc.returncode, (proc.stdout or proc.stderr).strip()


def validate(skill, root, cases, reverse=False):
    outcomes = {}
    for name in reversed(cases) if reverse else cases:
        record, expected = cases[name]
        path = f"{OUT}/assessments/{name}.json"
        BASE.write(root, path, record)
        code, message = check(skill, root, path, OLD.NASA_INITIAL if name.startswith("nasa") else OLD.FAA_INITIAL)
        BASE.require(code == (1 if expected else 0) and (not expected or all(part in message for part in expected)),
                     f"unexpected disposition for {name}: {message}")
        outcomes[name] = {"accepted": code == 0, "decision": record["decision"], "diagnostic": message}
    return outcomes


def main(skill, root, replay):
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "profiles", "references"], cwd=skill)
    BASE.require(actual == SKILL and not dirty, "use the frozen Skill revision")
    BASE.archived(root, f"{CASE}/DESIGN.md", DESIGN)
    for path in (BASE.PACKET, OLD.HANDOFF, OLD.NASA_INITIAL, OLD.FAA_INITIAL):
        BASE.archived(root, path, ARCHIVE)
    packet = {row["id"]: row for row in OLD.read(root, BASE.PACKET)["cases"]}
    nasa = OLD.nasa_recheck(root, packet)
    faa = OLD.faa_recheck(root, packet, replay)
    nasa_plan, nasa_reports = nasa_cases(root, OLD.read(root, OLD.NASA_INITIAL), nasa)
    faa_plan, faa_reports = faa_cases(root, OLD.read(root, OLD.FAA_INITIAL), faa)
    smaller = {key: row for key, row in faa_plan["affected"].items() if key != "11"}
    BASE.write(root, PLAN, {"nasa": nasa_plan, "faa": faa_plan, "faa-shrunken": {**faa_plan, "affected": smaller}})
    cases = {**nasa_reports, **faa_reports}
    results = validate(skill, root, cases)
    BASE.require(results == validate(skill, root, cases, True), "different result when order reversed")

    # Run the exact historical JSON and the exact historical evidence it referenced.
    for filename in ("nasa-supplements.json", "faa-capture.json"):
        BASE.archived(root, f"{OLD.OUT}/{filename}", ARCHIVE)
    for family, initial in (("nasa", OLD.NASA_INITIAL), ("faa", OLD.FAA_INITIAL)):
        path = f"{OLD.OUT}/assessments/{family}-format-only-false-pass.json"
        BASE.archived(root, path, ARCHIVE)
        code, message = check(skill, root, path, initial)
        BASE.require(code == 1 and "/retest: expected an object" in message, f"historical false pass escaped: {message}")
        results[f"{family}-original-format-only"] = {"accepted": False, "decision": "pass", "diagnostic": message}
    BASE.write(root, f"{OUT}/results.json", {"skill_commit": SKILL, "archive_commit": ARCHIVE, "design_commit": DESIGN,
                                           "validator": results, "project_controls": {"nasa": nasa, "faa": faa}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--faa-capture", type=Path, help="regrade a saved capture rather than executing the original binary")
    args = parser.parse_args()
    BASE.require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        main(args.skill.resolve(), root, args.faa_capture)
        shutil.copytree(root / OUT, args.output)
