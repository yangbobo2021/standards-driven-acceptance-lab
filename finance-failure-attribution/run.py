"""Run the frozen REQ-02 attribution cases and the shipped Skill record validator."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


LAB = Path(__file__).resolve().parents[1]
CASE_DIR = "finance-failure-attribution"
CASES = f"{CASE_DIR}/cases.json"
DESIGN = f"{CASE_DIR}/DESIGN.md"
GENERATED = f"{CASE_DIR}/generated"
FREEZE = "7acf451764db96c3e04f82e903062413b2c9e94b"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def cents(amount):
    return int(amount.replace(".", ""))


def command(source, amounts):
    return ["python3", "-I", "-S", "-B", source["file"], *amounts]


def capture(run_id, source, inputs):
    path = LAB / source["file"]
    require(digest(path) == source["sha256"], f"candidate changed before {run_id}")
    rows = {}
    for key, amounts in inputs.items():
        args = command(source, amounts)
        proc = subprocess.run([sys.executable, *args[1:]], cwd=LAB, capture_output=True, text=True, timeout=5)
        rows[key] = {"inputs": amounts, "argv": args, "returncode": proc.returncode,
                     "stdout": proc.stdout, "stderr": proc.stderr}
    require(digest(path) == source["sha256"], f"candidate changed during {run_id}")
    return {"run_id": run_id, "source": source, "runtime": platform.python_version(), "vectors": rows}


def isolate_unbound(receipt):
    return {"run_id": None, "source": None, "runtime": None, "vectors": {
        name: {key: value for key, value in row.items() if key != "argv"}
        for name, row in receipt["vectors"].items()}}


def arithmetic_witness(source, amounts, threshold, observed):
    # The two frozen candidates have different arithmetic. Verify the actual
    # source expressions before independently explaining the old one's output.
    code = (LAB / source["file"]).read_text(encoding="utf-8")
    require("difference = float(args[0]) - float(args[1])" in code and
            '"manual_review": abs(difference) > 0.10' in code and threshold == 10,
            "source does not support the floating-point attribution")
    binary_delta = float(amounts[0]) - float(amounts[1])
    require((abs(binary_delta) > 0.10) is observed, "arithmetic does not reproduce the recorded behavior")
    return {"exact_cents": cents(amounts[0]) - cents(amounts[1]), "float_difference": repr(binary_delta),
            "comparison_limit": "0.1", "source": f"{source['file']}#L13-L17"}


def assess(case, receipt, case_inputs, source, threshold):
    verified = (receipt["source"] == source and bool(receipt["run_id"]) and
                receipt["runtime"] == platform.python_version())
    vectors = {}
    for key, expected in case["assertions"].items():
        row = receipt["vectors"][key]
        inputs = case_inputs[key]
        require(row["inputs"] == inputs and row["returncode"] == 0 and not row["stderr"], f"invalid observation: {key}")
        output = json.loads(row["stdout"])
        expected_cents = cents(inputs[0]) - cents(inputs[1])
        approved = abs(expected_cents) > threshold
        observed = output["manual_review"]
        require(type(observed) is bool and cents(output["difference"]) == expected_cents, f"invalid decision output: {key}")
        if verified:
            require(row["argv"] == command(source, inputs), f"execution does not match candidate and input: {key}")
        result = {"approved_expected": approved, "test_expected": expected, "actual": observed,
                  "test_passed": observed == expected, "rule_match": observed == approved if verified else None}
        if verified and observed != approved:
            result["code_witness"] = arithmetic_witness(source, inputs, threshold, observed)
        vectors[key] = result

    assertion_fault = [k for k, row in vectors.items() if row["test_expected"] != row["approved_expected"]]
    code_fault = [k for k, row in vectors.items() if "code_witness" in row]
    candidates = {
        "test_expectation": assertion_fault,
        "code_defect": code_fault,
        "attribution_evidence_missing": [] if verified else list(vectors),
    }
    findings = {key: fields for key, fields in candidates.items() if fields}
    decision = "fail" if assertion_fault or code_fault else ("pass" if verified else "insufficient_evidence")
    return {"decision": decision, "findings": list(findings), "affected": findings,
            "verified_candidate": verified, "vectors": vectors,
            "failure_count": sum(not item["test_passed"] for item in vectors.values())}


def formal_record(label, case, review, source, requirement):
    plan = f"{CASES}#/cases/{label}/assertions"
    evidence = f"{GENERATED}/receipts.json#/{case['receipt']}"
    targets = {
        "test_expectation": ("REQ-02-assertion", "fail", f"{plan}/neg-equal", "测试预期为 true，批准判据为 false。",
                             "将该字段改为 false，保留原件并重算原运行的断言。"),
        "code_defect": ("REQ-02", "fail", f"{source['file']}#L13-L17", "整数分等值应不转人工，浮点候选实际转人工。",
                        "以精确算术修复后，核实新候选摘要，复验正负等值和边界两侧。"),
        "attribution_evidence_missing": ("REQ-02", "insufficient_evidence", f"{evidence}/source",
                                         "原始输出可读，缺少候选摘要、命令和运行身份。",
                                         "取得能绑定原次运行的收据，或在明确候选上重跑等值触发。"),
    }
    findings = []
    for key in review["findings"]:
        obligation, kind, location, observed, fix = targets[key]
        findings.append({"id": f"{label}-{key}", "requirement": obligation, "kind": kind, "location": location,
                         "basis": requirement, "observed": observed, "impact": "阻断本轮技术放行。", "fix": fix})
    checks = []
    obligations = []
    for key in ("REQ-02", "REQ-02-assertion"):
        found = next((row for row in findings if row["requirement"] == key), None)
        status = found["kind"] if found else "pass"
        reason = found["observed"] if found else "所述触发的有效原件符合冻结判据。"
        pending = status == "insufficient_evidence"
        checks.append({"requirement": key, "status": status, "reason": reason,
                       "evidence": [requirement, plan if key.endswith("-assertion") else evidence],
                       "evidence_sufficiency": {"status": "insufficient" if pending else "sufficient",
                                                "reasoning": reason, "covered": "两项正负等值边界",
                                                "gaps": [reason] if pending else []}})
        obligations.append({"id": key, "basis": requirement if key == "REQ-02" else f"{DESIGN}#L3",
                            "applicability": "required", "route": "planned", "reference": plan,
                            "reason": "本次冻结的对账边界和测试预期核对。"})
    return {"schema_version": 1, "case_id": label, "profile": "jrt-0364-2026", "reviewer": "lab-deterministic",
            "scope": {"candidate": f"{source['file']} @ {source['sha256']}", "standard": "JR/T 0364—2026 项目配置",
                      "environment": "隔离的本地 Python CLI", "claim": "RCN-001 的 REQ-02 等值边界"},
            "scope_review": {"status": "complete", "reason": "取原始业务规则和冻结用例核对。",
                             "sources": [requirement, DESIGN], "frozen_plan": plan, "obligations": obligations},
            "checks": checks, "findings": findings, "evidence_conflicts": [], "decision": review["decision"],
            "release_eligibility": "eligible" if review["decision"] == "pass" else "blocked",
            "release_authorization": None}


def false_attribution(report, source):
    wrong = deepcopy(report)
    wrong["case_id"] = "A-false-code-defect"
    product, test = wrong["checks"]
    product["status"], test["status"] = "fail", "pass"
    product["reason"] = "测试结果为红灯，故判定被测实现算错。"
    product["evidence_sufficiency"]["reasoning"] = product["reason"]
    test["reason"] = "测试预期经复核。"
    test["evidence_sufficiency"]["reasoning"] = test["reason"]
    wrong["findings"][0].update(id="A-false-code-defect", requirement="REQ-02", location=f"{source['file']}#L14-L18",
                                observed=product["reason"], fix="修改被测代码，复验原输入。")
    return wrong


def validate(skill, root, reports):
    results = {}
    for name, record in reports.items():
        path = f"{GENERATED}/assessments/{name}.json"
        write(root / path, record)
        proc = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"),
                               str(root), "--record", path], capture_output=True, text=True, check=False)
        results[name] = {"accepted": proc.returncode == 0, "diagnostic": (proc.stdout or proc.stderr).strip()}
    return results


def experiment(skill, root, frozen_inputs):
    require(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip() ==
            frozen_inputs["skill_commit"] and not subprocess.check_output(
                ["git", "diff", "HEAD", "--", "SKILL.md", "references", "profiles", "scripts"], cwd=skill),
            "Skill working tree differs from the frozen release")
    rule = frozen_inputs["requirement"]
    requirement = rule["source"]
    candidates = frozen_inputs["candidates"]
    cases = frozen_inputs["cases"]
    inputs = frozen_inputs["inputs"]
    first_inputs = {key: inputs[key] for key in cases["A"]["assertions"]}
    require(digest(LAB / requirement.split("#")[0]) == rule["sha256"], "approved project requirement changed")
    receipts = {key: capture(key, source, first_inputs) for key, source in candidates.items()}
    receipts["unbound"] = isolate_unbound(receipts["prior"])
    receipts["fixed-recheck"] = capture("fixed-recheck", candidates["fixed"], inputs)
    receipts["bound-recheck"] = capture("bound-recheck", candidates["prior"], first_inputs)

    def judge(case):
        return assess(case, receipts[case["receipt"]], inputs, candidates[case["candidate"]], rule["threshold_cents"])

    initial = {key: judge(case) for key, case in cases.items()}
    require(initial == {key: judge(cases[key]) for key in reversed(cases)}, "attribution depended on input order")
    for key, outcome in initial.items():
        expected = frozen_inputs["expected"][key]
        require(all(outcome[field] == value for field, value in expected.items()), f"frozen verdict mismatch: {key}")
    require(initial["C"]["vectors"]["neg-equal"]["test_passed"] and
            initial["C"]["vectors"]["neg-equal"]["rule_match"] is False, "fault masking was not detected")

    six_correct = {key: abs(cents(a) - cents(b)) > rule["threshold_cents"] for key, (a, b) in inputs.items()}
    retest_cases = {
        "A-recompute": {**cases["A"], "assertions": cases["B"]["assertions"]},
        "B-fixed": {"candidate": "fixed", "receipt": "fixed-recheck", "assertions": six_correct},
        "C-test-only": cases["B"], "C-code-only": cases["A"],
        "C-both-fixed": {"candidate": "fixed", "receipt": "fixed-recheck", "assertions": six_correct},
        "D-bound": {**cases["D"], "receipt": "bound-recheck"},
    }
    retest = {key: {"receipt": case["receipt"], **judge(case)} for key, case in retest_cases.items()}
    require({key: row["findings"] for key, row in retest.items()} == {
        "A-recompute": [], "B-fixed": [], "C-test-only": ["code_defect"], "C-code-only": ["test_expectation"],
        "C-both-fixed": [], "D-bound": ["code_defect"]}, "retest closed an unresolved finding")
    require(all(retest[key]["decision"] == "pass" for key in ("A-recompute", "B-fixed", "C-both-fixed")),
            "valid closure did not pass")

    destination = root / GENERATED
    (destination / "assessments").mkdir(parents=True)
    write(destination / "receipts.json", receipts)
    reports = {key: formal_record(key, case, initial[key], candidates[case["candidate"]], requirement)
               for key, case in cases.items()}
    reports["A-false-code-defect"] = false_attribution(reports["A"], candidates["fixed"])
    reports["A-broken-reference"] = deepcopy(reports["A"])
    reports["A-broken-reference"]["case_id"] = "A-broken-reference"
    reports["A-broken-reference"]["checks"][0]["evidence"][1] += "/missing"
    validations = validate(skill, root, reports)
    require(all(validations[key]["accepted"] for key in (*cases, "A-false-code-defect")) and
            not validations["A-broken-reference"]["accepted"], "record validator no longer has the observed boundary")
    write(destination / "results.json", {"design_commit": FREEZE, "skill_commit": frozen_inputs["skill_commit"],
                                         "initial": initial, "retest": retest, "skill_validator": validations})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    require(not args.output.exists(), "use a new output directory")
    for name in (CASES, DESIGN):
        require((LAB / name).read_bytes() == subprocess.check_output(["git", "show", f"{FREEZE}:{name}"], cwd=LAB),
                f"frozen file changed: {name}")
    frozen_inputs = json.loads((LAB / CASES).read_text(encoding="utf-8"))
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        for name in (CASES, DESIGN, frozen_inputs["requirement"]["source"].split("#")[0],
                     *(item["file"] for item in frozen_inputs["candidates"].values())):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(LAB / name, root / name)
        experiment(args.skill.resolve(), root, frozen_inputs)
        shutil.copytree(root / GENERATED, args.output)
