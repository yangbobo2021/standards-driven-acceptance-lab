"""Rerun the four reconciliation cases through the current attribution validator."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run as baseline


OLD = "4fcd41f48664f534665d146ae999f920645614b3"
SKILL = "905ece9a967809f5be93aac69601c63d43a18eda"
LAB = baseline.LAB
GENERATED = f"{baseline.CASE_DIR}/v2/generated"
SUPPORT = f"{GENERATED}/support.json"
RECEIPTS = f"{GENERATED}/receipts.json"
NEGATIVE = f"{baseline.GENERATED}/assessments/A-false-code-defect.json"
AFFIRMATIVE = {"test_expectation": "test_expectation", "code_defect": "code_defect",
               "attribution_evidence_missing": "evidence_gap"}
OUTPUT = {"output": "/stdout", "output_json_pointer": "/manual_review"}


def archived(root, name):
    raw = subprocess.check_output(["git", "show", f"{OLD}:{name}"], cwd=LAB)
    baseline.require((LAB / name).read_bytes() == raw, f"changed frozen source: {name}")
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_bytes(raw)
    return raw


def diagnose(frozen):
    cases = frozen["cases"]
    inputs = frozen["inputs"]
    candidates = frozen["candidates"]
    threshold = frozen["requirement"]["threshold_cents"]
    first = {key: inputs[key] for key in cases["A"]["assertions"]}
    receipts = {key: baseline.capture(key, source, first) for key, source in candidates.items()}
    receipts["unbound"] = baseline.isolate_unbound(receipts["prior"])
    receipts["fixed-recheck"] = baseline.capture("fixed-recheck", candidates["fixed"], inputs)
    receipts["bound-recheck"] = baseline.capture("bound-recheck", candidates["prior"], first)

    def assess(case):
        return baseline.assess(case, receipts[case["receipt"]], inputs, candidates[case["candidate"]], threshold)

    outcomes = {key: assess(case) for key, case in cases.items()}
    baseline.require(outcomes == {key: assess(cases[key]) for key in reversed(cases)}, "finding changes on reversal")
    for key, expected in frozen["expected"].items():
        baseline.require(all(outcomes[key][field] == value for field, value in expected.items()), f"case {key} changed")
    baseline.require(outcomes["C"]["vectors"]["neg-equal"]["test_passed"], "missing masking control")

    approved = {key: {"requirement": "REQ-02", "basis": frozen["requirement"]["source"], "inputs": amounts,
                      "expected": abs(baseline.cents(amounts[0]) - baseline.cents(amounts[1])) > threshold, **OUTPUT}
                for key, amounts in inputs.items()}
    corrected = {key: entry["expected"] for key, entry in approved.items()}
    retests = {
        "A-assertion-fixed": {**cases["A"], "assertions": cases["B"]["assertions"]},
        "B-code-fixed": {"candidate": "fixed", "receipt": "fixed-recheck", "assertions": corrected},
        "C-only-assertion-fixed": cases["B"], "C-only-code-fixed": cases["A"],
        "C-both-fixed": {"candidate": "fixed", "receipt": "fixed-recheck", "assertions": corrected},
        "D-new-bound-run": {**cases["D"], "receipt": "bound-recheck"},
    }
    retest = {key: assess(case) for key, case in retests.items()}
    baseline.require([row["findings"] for row in retest.values()] == [[], [], ["code_defect"], ["test_expectation"],
                      [], ["code_defect"]], "incorrect retest closure")
    return receipts, outcomes, retest, approved


def linked_evidence(frozen, outcomes, retest, receipts, approved):
    assertions = {key: {vector: {**approved[vector], "expected": expected}
                        for vector, expected in case["assertions"].items()} for key, case in frozen["cases"].items()}
    diagnoses = {}
    for name, outcome in (("prior", outcomes["B"]), ("bound-recheck", retest["D-new-bound-run"])):
        receipt = receipts[name]
        vector = outcome["vectors"]["neg-equal"]["code_witness"]
        diagnoses[name] = {**vector, "candidate": receipt["source"]["sha256"], "run_id": receipt["run_id"],
                           "requirement": "REQ-02", "inputs": approved["neg-equal"]["inputs"],
                           "code": vector["source"], "evidence": [vector["source"], f"{RECEIPTS}#/fixed"]}
    fixed = receipts["fixed"]
    code = f"{fixed['source']['file']}#L14-L18"
    diagnoses["false-fixed"] = {"candidate": fixed["source"]["sha256"], "run_id": fixed["run_id"],
                                "requirement": "REQ-02", "inputs": approved["neg-equal"]["inputs"], "code": code,
                                "evidence": [f"{baseline.CASES}#/cases/A/assertions/neg-equal"],
                                "fixture": "Deliberately misleading index for the negative control."}
    return {"approved": approved, "assertions": assertions, "diagnostics": diagnoses}


def attribution(receipt, code, witness):
    return {"approved": f"{SUPPORT}#/approved/neg-equal",
            "execution": {"receipt": f"{RECEIPTS}#/{receipt}", "run_id": "/run_id", "candidate": "/source/sha256",
                          "candidate_artifact": "/source/file", "observation": "/vectors/neg-equal", "inputs": "/inputs",
                          **OUTPUT},
            "cause": {"code": code, "witness": f"{SUPPORT}#/diagnostics/{witness}",
                      "reason": "按已绑定原件诊断触发值与实现计算的关系。"}}


def current_record(key, case, outcome, frozen):
    source = frozen["candidates"][case["candidate"]]
    report = baseline.formal_record(key, case, outcome, source, frozen["requirement"]["source"])
    report["schema_version"] = 2
    report["scope"]["candidate"] = source["sha256"]
    assertion = f"{SUPPORT}#/assertions/{key}/neg-equal"
    approved = f"{SUPPORT}#/approved/neg-equal"
    receipt = f"{RECEIPTS}#/{case['receipt']}"
    report["scope_review"]["sources"].append(approved)
    report["scope_review"]["obligations"][1]["reference"] = assertion
    for check in report["checks"]:
        check["evidence"][1] = assertion if check["requirement"].endswith("-assertion") else receipt
    for found, fact in zip(report["findings"], outcome["findings"]):
        found["category"] = AFFIRMATIVE[fact]
        if fact == "test_expectation":
            found["attribution"] = {"approved": approved, "assertion": assertion}
        elif fact == "code_defect":
            found["attribution"] = attribution(case["receipt"], found["location"], case["receipt"])
        else:
            found["location"] = f"{receipt}/source"
            found["evidence"] = [receipt]
    return report


def controls(reports, old, frozen, support):
    false = deepcopy(old)
    false["schema_version"] = 2
    false["scope"]["candidate"] = frozen["candidates"]["fixed"]["sha256"]
    false["scope_review"]["sources"].append(f"{SUPPORT}#/approved/neg-equal")
    false["findings"][0].update(category="code_defect", attribution=attribution(
        "fixed", support["diagnostics"]["false-fixed"]["code"], "false-fixed"))
    good = reports["B"]
    variants = {"A-false-v2": (false, "/attribution/execution/output", "raw output matches the approved expectation")}
    for name, part, field, replacement, evidence in (
        ("B-unapproved", None, "approved", f"{SUPPORT}#/approved/pos-equal", "/attribution/approved"),
        ("B-missing-witness", "cause", "witness", None, "/attribution/cause/witness"),
        ("B-wrong-run", "cause", "witness", f"{SUPPORT}#/diagnostics/bound-recheck", "/attribution/cause/witness"),
        ("B-wrong-candidate", "execution", "receipt", f"{RECEIPTS}#/fixed", "/attribution/execution"),
        ("B-unbound", "execution", "receipt", f"{RECEIPTS}#/unbound", "/attribution/execution"),
        ("B-wrong-trigger", "execution", "observation", "/vectors/pos-equal", "/attribution/execution"),
        ("B-wrong-output", "execution", "output_json_pointer", "/difference", "/attribution/execution"),
        ("B-wrong-artifact", "execution", "receipt", f"{RECEIPTS}#/mismatched-artifact", "/attribution/execution"),
    ):
        altered = deepcopy(good)
        claim = altered["findings"][0]["attribution"]
        (claim if part is None else claim[part])[field] = replacement
        variants[name] = (altered, evidence, {
            "B-unapproved": "link this frozen expectation", "B-missing-witness": "provide a linked diagnostic",
            "B-wrong-run": "bind the diagnostic", "B-wrong-candidate": "actual execution receipt for scope.candidate",
            "B-unbound": "identified execution", "B-wrong-trigger": "approved trigger inputs",
            "B-wrong-output": "same raw output field", "B-wrong-artifact": "does not match the candidate SHA-256",
        }[name])
    altered = deepcopy(reports["A"])
    right = f"{SUPPORT}#/assertions/B/neg-equal"
    altered["scope_review"]["obligations"][1]["reference"] = right
    altered["findings"][0]["attribution"]["assertion"] = right
    variants["A-correct-assertion"] = (altered, "/attribution/assertion", "assertion agrees with the approved expectation")
    altered = deepcopy(reports["C"])
    altered["findings"].pop(0)
    variants["C-missing-test-finding"] = (altered, "/findings", "missing fail finding for 'REQ-02-assertion'")
    return variants


def review(skill, root, name, *, historical=False):
    args = ["--historical-v1"] if historical else []
    proc = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root),
                           "--record", name, *args], capture_output=True, text=True, timeout=5, check=False)
    return {"accepted": proc.returncode == 0, "diagnostic": (proc.stdout or proc.stderr).strip()}


def run(skill, root):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "profiles", "references"], cwd=skill)
    baseline.require(head == SKILL and not dirty, "use the frozen Skill commit")
    frozen = json.loads(archived(root, baseline.CASES))
    for name in (baseline.DESIGN, frozen["requirement"]["source"].split("#")[0], f"{baseline.GENERATED}/receipts.json",
                 *(item["file"] for item in frozen["candidates"].values())):
        archived(root, name)
    old = json.loads(archived(root, NEGATIVE))
    receipts, outcomes, retest, approved = diagnose(frozen)
    support = linked_evidence(frozen, outcomes, retest, receipts, approved)
    destination = root / GENERATED
    (destination / "assessments").mkdir(parents=True)
    baseline.write(root / SUPPORT, support)
    tested_receipts = deepcopy(receipts)
    artifact_control = deepcopy(receipts["prior"])
    artifact_control["source"]["file"] = frozen["candidates"]["fixed"]["file"]
    tested_receipts["mismatched-artifact"] = artifact_control
    baseline.write(root / RECEIPTS, tested_receipts)
    reports = {key: current_record(key, case, outcomes[key], frozen) for key, case in frozen["cases"].items()}
    variants = controls(reports, old, frozen, support)
    reports["B-behavior-only"] = deepcopy(reports["B"])
    finding = reports["B-behavior-only"]["findings"][0]
    finding.update(category="behavior_violation", observed="原始输出违反批准预期，代码致因仍待查。",
                   fix="保留受控原件，取得能解释该输出的隔离诊断或代码追踪。")
    del finding["attribution"]["cause"]
    results = {}
    for key in (*reports, *variants):
        report = reports[key] if key in reports else variants[key][0]
        report["case_id"] = key
        reference = f"{GENERATED}/assessments/{key}.json"
        baseline.write(root / reference, report)
        results[key] = review(skill, root, reference)
        baseline.require(results[key]["accepted"] == (key in reports), f"unexpected validator disposition: {results[key]}")
        if key in variants:
            baseline.require(all(text in results[key]["diagnostic"] for text in variants[key][1:]), results[key])
    results["A-original"] = review(skill, root, NEGATIVE)
    results["A-original-archive"] = review(skill, root, NEGATIVE, historical=True)
    baseline.require(not results["A-original"]["accepted"] and "/findings/0/category" in results["A-original"]["diagnostic"]
                     and results["A-original-archive"]["accepted"] and "attribution unchecked" in
                     results["A-original-archive"]["diagnostic"], "v1 archive escaped current validation")
    baseline.write(destination / "results.json", {"skill_commit": SKILL, "baseline_commit": OLD,
                   "initial": outcomes, "retest": retest, "validation": results})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    baseline.require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        run(args.skill.resolve(), root)
        shutil.copytree(root / GENERATED, args.output)
