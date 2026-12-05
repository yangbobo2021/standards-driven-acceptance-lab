"""Exercise both NASA closure methods against a single project assessment."""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace


BASE = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().parents[1] / "run.py")))
ARCHIVE = "47081ad1d5b4e618d0d7f39cb70e73755a428afc"
DESIGN = "b175e1889e7ba38942a316d71d0b6d1f421a170f"
SKILL = "327caae008bd6fb0f1202c8f0a4ea10476dd90d2"
CASE = "high-assurance-attribution/nasa-mixed-closure"
OUT = f"{CASE}/generated"
GATEWAY = f"{CASE}/payload_gateway.py"
MANIFEST = f"{OUT}/manifest.json"
INITIAL = f"{OUT}/initial.json"
RUNS = f"{OUT}/signal-runs.json"
SUPPLEMENTS = f"{OUT}/signal-supplements.json"
PLANS = f"{OUT}/plans.json"
APPROVED = f"{OUT}/approved.json#/signal-original"
SUMMARY = f"{OUT}/thermal-summary.json#/thermal"
MAP = f"{OUT}/thermal-mappings.json"
THERMAL = f"{BASE.NATIVE}/nasa/build/current/thermal_notice"
BUG = f"{BASE.NATIVE}/nasa/build/defect-control/signal_notice"
FIXED = f"{BASE.NATIVE}/nasa/build/current/signal_notice"
COVERAGE, CODE = "nasa-thermal-coverage", "nasa-signal-defect"
CODE_LOCATION = f"{BASE.SOURCE}/signal_notice.c#L2-L10"
PREDICATE = f"{BASE.PROJECTS}#/nasa/rules/closure"
COVERAGE_BASIS = f"{BASE.PROJECTS}#/nasa/rules/coverage"
STATES = {"00": "0\n", "01": "1\n", "10": "0\n", "11": "0\n"}
THERMAL_STATES = {**dict.fromkeys(STATES, "0\n"), "11": "1\n"}


def read(root, name):
    return json.loads((root / name).read_text(encoding="utf-8"))


def asset(root, name):
    return {"artifact": name, "sha256": BASE.digest(root / name)}


def invoke(root, component, version, vector, profile):
    args = [sys.executable, "-I", "-B", str(root / GATEWAY), str(root / MANIFEST), component, version]
    return BASE.observe(args, list(vector), profile)


def thermal_path(batch):
    return f"{OUT}/thermal/{batch}"


def capture(root, project):
    manifest = {"target": project["target"], "gateway_sha256": BASE.digest(root / GATEWAY),
                "components": {"thermal_notice": {"nominal": asset(root, THERMAL)},
                               "signal_notice": {"defect": asset(root, BUG), "repaired": asset(root, FIXED)}}}
    BASE.write(root, MANIFEST, manifest)
    candidate = BASE.digest(root / MANIFEST)
    for label in ("primary", "other"):
        path = thermal_path(label)
        folder = root / path
        folder.mkdir(parents=True)
        started = datetime.now(timezone.utc).isoformat()
        rows = []
        for vector, expected in THERMAL_STATES.items():
            filename = f"{vector}.profraw"
            observation = invoke(root, "thermal_notice", "nominal", vector, folder / filename)
            BASE.require(observation["stdout"] == expected, f"wrong raw thermal observation {vector}")
            rows.append({**observation, "value": int(observation["stdout"]), "profraw": filename})
        merged = folder / "coverage.profdata"
        BASE.invoke(["xcrun", "llvm-profdata", "merge", "-sparse", *(str(folder / row["profraw"]) for row in rows), "-o", str(merged)])
        report = BASE.invoke(["xcrun", "llvm-cov", "show", THERMAL, f"-instr-profile={merged}", "--show-mcdc",
                              "--show-branches=count", f"{BASE.SOURCE}/thermal_notice.c"]).stdout
        (folder / "coverage.txt").write_text(report, encoding="utf-8")
        BASE.write(root, f"{path}/run.json", {"candidate": candidate, "target": project["target"], "component": "thermal_notice",
            "component_sha256": manifest["components"]["thermal_notice"]["nominal"]["sha256"], "run_id": f"thermal-{label}",
            "started_at": started, "runs": rows, "complete_for_submitted_campaign": True,
            "report_sha256": BASE.digest(folder / "coverage.txt"), "profile_sha256": BASE.digest(merged),
            "raw_profiles": {row["profraw"]: BASE.digest(folder / row["profraw"]) for row in rows}})

    runs = {}
    for name, version, binary, vector, expected in (("defect", "defect", BUG, "11", "1\n"),
        ("other-defect", "defect", BUG, "11", "1\n"),
        *((f"fixed-{bits}", "repaired", FIXED, bits, value) for bits, value in STATES.items())):
        observed = invoke(root, "signal_notice", version, vector, root / f"{name}.profraw")
        BASE.require(observed["stdout"] == expected, f"wrong signal observation: {name}")
        runs[name] = {"candidate": candidate, "artifact": MANIFEST, "target": project["target"], "verifier": project["verifier"],
                      "run_id": f"signal-{name}", "component_binary": asset(root, binary), "observation": observed}
    BASE.write(root, RUNS, runs)


def native_proof(root):
    candidate = BASE.digest(root / MANIFEST)
    runs = read(root, RUNS)
    plans, mapping = {}, {}
    for label in ("primary", "other"):
        source = thermal_path(label)
        path = f"{source}/run.json"
        receipt = read(root, path)
        BASE.require(receipt["candidate"] == candidate and receipt["component_sha256"] == BASE.digest(root / THERMAL) and
                     receipt["profile_sha256"] == BASE.digest(root / f"{source}/coverage.profdata") and
                     receipt["report_sha256"] == BASE.digest(root / f"{source}/coverage.txt") and
                     all(BASE.digest(root / source / name) == digest for name, digest in receipt["raw_profiles"].items()),
                     "thermal component or coverage artifact changed")
        plans[label] = {"receipt": path, "receipt_sha256": BASE.digest(root / path)}
        mapping[label] = {**plans[label], "report_sha256": receipt["report_sha256"], "vectors": {"1": ["00", "01"], "2": ["10"], "3": ["11"]}}
    primary = read(root, plans["primary"]["receipt"])
    other = read(root, plans["other"]["receipt"])
    BASE.require(primary["started_at"] != other["started_at"] and primary["runs"] == other["runs"] and
                 runs["defect"]["observation"] == runs["other-defect"]["observation"] and
                 runs["defect"]["component_binary"] == runs["other-defect"]["component_binary"], "wrong-run control must match observation and version")
    BASE.write(root, MAP, mapping)

    bad, fixed = (read(root, f"{name}.json") for name in (BUG, FIXED))
    code = (root / f"{BASE.SOURCE}/signal_notice.c").read_text()
    BASE.require(all(row["source_sha256"] == BASE.digest(root / f"{BASE.SOURCE}/signal_notice.c") and
                     row["driver_sha256"] == BASE.digest(root / f"{BASE.SOURCE}/driver.c") for row in (bad, fixed)) and
                 bad["binary_sha256"] == runs["defect"]["component_binary"]["sha256"] and
                 fixed["binary_sha256"] == runs["fixed-11"]["component_binary"]["sha256"] and
                 bad["command"][:-1].count("-DDEFECT_CONTROL") == 1 and
                 [arg for arg in bad["command"][:-1] if arg != "-DDEFECT_CONTROL"] == fixed["command"][:-1] and
                 "#ifdef DEFECT_CONTROL\n    return enabled;" in code and "if (!valid && enabled)" in code and
                 runs["defect"]["observation"]["stdout"] == "1\n" and runs["fixed-11"]["observation"]["stdout"] == "0\n",
                 "original defect and fixed source are not isolated by this proof")
    source = runs["defect"]
    BASE.write(root, f"{OUT}/signal-diagnostic.json", {"direct": {"candidate": candidate, "run_id": source["run_id"],
        "requirement": CODE, "inputs": ["1", "1"], "code": CODE_LOCATION,
        "evidence": [CODE_LOCATION, f"{BUG}.json", f"{FIXED}.json", f"{RUNS}#/fixed-11/observation"]}})
    supplements = {key: {"signal_binary": {"kind": "signal_binary", "payload": receipt["component_binary"],
                    "binding": {**{field: receipt[field] for field in ("candidate", "run_id", "target", "verifier")},
                                "receipt": f"{RUNS}#/{key}", "observation": "/observation", "receipt_sha256": BASE.digest(root / RUNS)}}}
                   for key, receipt in runs.items()}
    BASE.write(root, SUPPLEMENTS, supplements)
    return candidate, plans["primary"]


def execution(run):
    return {"receipt": f"{RUNS}#/{run}", "candidate": "/candidate", "candidate_artifact": "/artifact", "run_id": "/run_id",
            "target": "/target", "verifier": "/verifier", "observation": "/observation", "inputs": "/inputs", "output": "/stdout"}


def bound_run(run, supplement=None):
    return {"execution": execution(run), "supplements": {"signal_binary": f"{SUPPLEMENTS}#/{supplement or run}/signal_binary"}}


def initial_report(root, project, candidate):
    BASE.write(root, f"{OUT}/thermal-summary.json", {"thermal": {"component": "thermal_notice", "observed_inputs": list(STATES),
        "summary_percent": 100, "has_original_vector_table": False, "has_number_mapping": False}})
    BASE.write(root, f"{OUT}/approved.json", {"signal-original": {"requirement": CODE, "basis": PREDICATE,
        "inputs": list("11"), "output": "/stdout", "expected": "0\n"}})
    common = (project["profile"], candidate, project["target"], project["standard"])
    coverage = BASE.assessment(COVERAGE, "evidence_gap", "insufficient_evidence", *common, COVERAGE_BASIS, SUMMARY,
        "热组件只有 100% 摘要。", "补同一完整运行的原表和向量编号对应。", [SUMMARY])
    coverage["findings"][0]["evidence"] = [SUMMARY]
    code = BASE.assessment(CODE, "code_defect", "fail", *common, PREDICATE, CODE_LOCATION,
        "原信号组件的缺陷构建在 11 输出 1，确认忽略有效输入条件。", "用修复组件复验原触发和受影响状态。",
        [f"{RUNS}#/defect", f"{OUT}/signal-diagnostic.json#/direct"])
    code["findings"][0]["attribution"] = {"approved": APPROVED, "execution": execution("defect"), "cause": {
        "code": CODE_LOCATION, "reason": "原缺陷分支只按 enabled 返回，修复后判断 !valid 与 enabled。",
        "witness": f"{OUT}/signal-diagnostic.json#/direct"}}
    initial = coverage
    initial["case_id"] = "nasa-mixed-initial"
    initial["scope"]["claim"] = "热组件覆盖证据与信号组件触发在同一集成候选下分别受审。"
    initial["scope_review"]["sources"].extend([PREDICATE, APPROVED])
    initial["scope_review"]["obligations"].extend(code["scope_review"]["obligations"])
    initial["checks"].extend(code["checks"])
    initial["findings"].extend(code["findings"])
    initial["decision"] = "fail"
    BASE.write(root, INITIAL, initial)
    return initial


def record(initial, name, coverage, code):
    report = deepcopy(initial)
    report["case_id"] = name
    report["scope_review"]["sources"].extend([f"{PLANS}#/coverage", f"{PLANS}#/code"])
    report["retest"] = {"prior": INITIAL, "findings": [coverage, code]}
    closed = {item["id"] for item in (coverage, code) if item["status"] == "closed"}
    for check in report["checks"]:
        if check["requirement"] in closed:
            evidence = list(coverage["coverage"].values()) if check["requirement"] == COVERAGE else [
                item["execution"]["receipt"] for item in code["runs"].values()]
            check.update(status="pass", evidence=evidence, reason="该项的关闭原件均已验证。", evidence_sufficiency={
                "status": "sufficient", "covered": "本轮关闭范围", "reasoning": "由关闭记录中选定的原始证据支持。", "gaps": []})
    report["findings"] = [item for item in report["findings"] if item["id"] not in closed]
    report["decision"] = "fail" if CODE not in closed else ("insufficient_evidence" if COVERAGE not in closed else "pass")
    report["release_eligibility"] = "eligible" if report["decision"] == "pass" else "blocked"
    return report


def build_cases(root, project, candidate, thermal, initial):
    plans = {"coverage": {"finding_id": COVERAGE, "candidate": candidate, "target": project["target"], "component": "thermal_notice",
                             "initial_summary": SUMMARY, **thermal, "condition_source": f"{BASE.SOURCE}/thermal_notice.c#L3",
                             "conditions": {"C1": {"input": 0, "inverted": False}, "C2": {"input": 1, "inverted": False}}},
             "code": {"finding_id": CODE, "fixed_candidate": candidate, "target": project["target"], "original_target": "/target",
                      "diagnostic_supplements": ["signal_binary"], "retest_supplements": ["signal_binary"],
                      "versions": {"signal_binary": BASE.digest(root / FIXED)},
                      "scenarios": {"original" if bits == "11" else bits: {"inputs": list(bits), "expected": expected}
                                    for bits, expected in STATES.items()}}}
    BASE.write(root, PLANS, plans)
    c_open = {"id": COVERAGE, "status": "open", "method": "nasa_mcdc", "plan": f"{PLANS}#/coverage"}
    b_open = {"id": CODE, "status": "open", "plan": f"{PLANS}#/code"}
    c = {**c_open, "status": "closed", "coverage": {"receipt": thermal["receipt"], "table": f"{thermal_path('primary')}/coverage.txt",
                                                    "mapping": f"{MAP}#/primary"}}
    b = {**b_open, "status": "closed", "diagnosis": bound_run("defect"),
         "runs": {"original" if bits == "11" else bits: bound_run(f"fixed-{bits}") for bits in STATES}}
    wrong_coverage = {**c, "coverage": {**c["coverage"], "mapping": f"{MAP}#/other"}}
    wrong_code = {**b, "diagnosis": bound_run("defect", "other-defect")}
    fixtures = {name: (record(initial, name, first, second), error) for name, first, second, error in (
        ("coverage-only", c, b_open, ()), ("code-only", c_open, b, ()), ("both", c, b, ()),
        ("wrong-coverage-run", wrong_coverage, b, ("/coverage/mapping:", "same complete run")),
        ("wrong-code-run", c, wrong_code, ("/diagnosis/supplements/signal_binary:", "this run: run_id, receipt")),
    )}
    omitted = record(initial, "omit-original-finding", c, b)
    omitted["retest"]["findings"].pop(0)
    fixtures["omit-original-finding"] = omitted, ("/retest/findings:", f"missing original findings: {COVERAGE}")
    false_complete = record(initial, "open-as-pass", c, b)
    false_complete["retest"]["findings"][1] = b_open
    fixtures["open-as-pass"] = false_complete, ("/status:", "an open finding must block its check")
    before, after = (fixtures[key][0] for key in ("coverage-only", "both"))
    BASE.require(before["retest"]["findings"][0] == after["retest"]["findings"][0] and before["checks"][0] == after["checks"][0],
                 "valid closed coverage was changed during code closure")
    before = fixtures["code-only"][0]
    BASE.require(before["retest"]["findings"][1] == after["retest"]["findings"][1] and before["checks"][1] == after["checks"][1],
                 "valid closed code finding was changed during coverage closure")
    return fixtures


def validate(skill, root, cases, reverse=False):
    results = {}
    for label in reversed(cases) if reverse else cases:
        doc, expected = cases[label]
        path = f"{OUT}/assessments/{label}.json"
        BASE.write(root, path, doc)
        process = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root), "--record", path,
                                  "--retest-for", INITIAL], capture_output=True, text=True, timeout=5, check=False)
        diagnostic = (process.stdout or process.stderr).strip()
        BASE.require(process.returncode == (1 if expected else 0) and all(text in diagnostic for text in expected),
                     f"unexpected disposition for {label}: {diagnostic}")
        accepted = process.returncode == 0
        results[label] = {"accepted": accepted, "submitted_decision": doc["decision"],
                          "submitted_eligibility": doc["release_eligibility"],
                          "effective_eligibility": doc["release_eligibility"] if accepted else "blocked",
                          "submitted_findings": {entry["id"]: entry["status"] for entry in doc["retest"]["findings"]},
                          "diagnostic": diagnostic}
    return results


def main(skill, root, evidence):
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "profiles", "references"], cwd=skill)
    BASE.require(actual == SKILL and not dirty, "use the frozen Skill revision")
    for path in (BASE.PROJECTS, THERMAL, BUG, FIXED, f"{BUG}.json", f"{FIXED}.json", *(
            f"{BASE.SOURCE}/{name}.c" for name in ("driver", "signal_notice", "thermal_notice"))):
        BASE.archived(root, path, ARCHIVE)
    for path in (GATEWAY, f"{CASE}/DESIGN.md"):
        BASE.archived(root, path, DESIGN)
    project = read(root, BASE.PROJECTS)["nasa"]
    if evidence:
        (root / OUT).mkdir(parents=True)
        for name in ("manifest.json", "signal-runs.json"):
            shutil.copyfile(evidence / name, root / OUT / name)
        shutil.copytree(evidence / "thermal", root / OUT / "thermal")
    else:
        capture(root, project)
    candidate, thermal = native_proof(root)
    initial = initial_report(root, project, candidate)
    baseline = BASE.invoke_validator(skill, root, INITIAL)
    BASE.require(baseline["valid"], baseline["diagnostic"])
    cases = build_cases(root, project, candidate, thermal, initial)
    results = validate(skill, root, cases)
    BASE.require(results == validate(skill, root, cases, True) and
                 [name for name, row in results.items() if row["effective_eligibility"] == "eligible"] == ["both"],
                 "order dependence or premature eligibility")
    BASE.write(root, f"{OUT}/results.json", {"skill_commit": SKILL, "archive_commit": ARCHIVE, "design_commit": DESIGN,
                                           "initial_validation": baseline, "closure_validation": results})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, help="regrade saved native evidence instead of executing the simulator")
    args = parser.parse_args()
    BASE.require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        main(args.skill.resolve(), root, args.evidence)
        shutil.copytree(root / OUT, args.output)
