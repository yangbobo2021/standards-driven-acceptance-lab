"""Run a same-component NASA closure across two native binary digests."""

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
ARCHIVE = "08e5e8d1cc49bf97bbcd984b160e9dc00dd27ae3"
DESIGN = "b80fab37690a9fad6ee25a2d1860f0d979f80d07"
SKILL = "327caae008bd6fb0f1202c8f0a4ea10476dd90d2"
CASE = "high-assurance-attribution/nasa-same-component-closure"
OUT = f"{CASE}/generated"
SOURCE_OLD = f"{CASE}/signal_notice_before.c"
SOURCE_FIXED = f"{BASE.SOURCE}/signal_notice.c"
OLD = f"{OUT}/old/signal_notice"
FIXED = f"{BASE.NATIVE}/nasa/build/current/signal_notice"
RUNS = f"{OUT}/runs.json"
MAPS = f"{OUT}/mappings.json"
PLANS = f"{OUT}/plans.json"
SUMMARY = f"{OUT}/summaries.json"
INITIAL = f"{OUT}/mixed-initial.json"
FIXED_INITIAL = f"{OUT}/fixed-coverage-initial.json"
APPROVED = f"{OUT}/approved.json#/original"
CODE, COVERAGE = "signal-behavior", "signal-coverage"
ORACLE = {"00": "0\n", "01": "1\n", "10": "0\n", "11": "0\n"}
WRONG = {"00": "0\n", "01": "0\n", "10": "0\n", "11": "1\n"}
COVERAGE_BASIS = f"{BASE.PROJECTS}#/nasa/rules/coverage"
BEHAVIOR_BASIS = f"{BASE.PROJECTS}#/nasa/rules/closure"
CANDIDATE_ERROR = ("/coverage/receipt:", "pinned complete campaign, candidate, component and target")


def read(root, name):
    return json.loads((root / name).read_text(encoding="utf-8"))


def capture(root, project):
    (root / OLD).parent.mkdir(parents=True)
    command = ["xcrun", "clang", "-O0", "-fprofile-instr-generate", "-fcoverage-mapping", "-fcoverage-mcdc",
               f"{BASE.SOURCE}/driver.c", SOURCE_OLD, "-o"]
    BASE.invoke([*command, str(root / OLD)])
    BASE.write(root, f"{OUT}/old/build.json", {"command": [*command, OLD], "candidate": BASE.digest(root / OLD),
        "source_sha256": BASE.digest(root / SOURCE_OLD), "driver_sha256": BASE.digest(root / f"{BASE.SOURCE}/driver.c")})
    runs = {}
    for label, artifact, binary, source, expected in (("old", OLD, root / OLD, SOURCE_OLD, WRONG),
                                                      ("fixed", FIXED, BASE.LAB / FIXED, SOURCE_FIXED, ORACLE)):
        path = root / OUT / label
        path.mkdir(parents=True, exist_ok=True)
        started = datetime.now(timezone.utc).isoformat()
        rows = []
        for bits, output in expected.items():
            profile = f"{bits}.profraw"
            observation = BASE.observe([str(binary)], list(bits), path / profile)
            BASE.require(observation["stdout"] == output, f"unexpected {label} candidate behavior at {bits}")
            rows.append({**observation, "value": int(observation["stdout"]), "profraw": profile})
        merged = path / "coverage.profdata"
        BASE.invoke(["xcrun", "llvm-profdata", "merge", "-sparse", *(str(path / row["profraw"]) for row in rows), "-o", str(merged)])
        table = BASE.invoke(["xcrun", "llvm-cov", "show", str(binary), f"-instr-profile={merged}", "--show-mcdc",
                             "--show-branches=count", source]).stdout
        (path / "coverage.txt").write_text(table, encoding="utf-8")
        runs[label] = {"candidate": BASE.digest(binary), "artifact": artifact, "target": project["target"],
                       "verifier": project["verifier"], "component": "signal_notice", "run_id": f"signal-{label}-coverage",
                       "started_at": started, "complete_for_submitted_campaign": True, "runs": rows,
                       "report_sha256": BASE.digest(path / "coverage.txt"), "profile_sha256": BASE.digest(merged),
                       "raw_profiles": {row["profraw"]: BASE.digest(path / row["profraw"]) for row in rows}}
    BASE.write(root, RUNS, runs)


def verify_raw(root):
    runs = read(root, RUNS)
    before = (root / SOURCE_OLD).read_text()
    fixed = (root / SOURCE_FIXED).read_text()
    BASE.require(before.count("if (valid && enabled)") == 1 and before.replace("if (valid && enabled)", "if (!valid && enabled)") == fixed,
                 "source change is not the frozen predicate repair")
    old_build = read(root, f"{OUT}/old/build.json")
    fixed_build = read(root, f"{FIXED}.json")
    BASE.require(old_build["candidate"] == runs["old"]["candidate"] and fixed_build["binary_sha256"] == runs["fixed"]["candidate"] and
                 old_build["source_sha256"] == BASE.digest(root / SOURCE_OLD) and fixed_build["source_sha256"] == BASE.digest(root / SOURCE_FIXED) and
                 old_build["driver_sha256"] == fixed_build["driver_sha256"] == BASE.digest(root / f"{BASE.SOURCE}/driver.c") and
                 runs["old"]["candidate"] != runs["fixed"]["candidate"], "source, driver or binary identity mismatch")
    mappings = {}
    vectors = {"old": {"1": ["00", "01"], "2": ["10"], "3": ["11"]},
               "fixed": {"1": ["10", "11"], "2": ["00"], "3": ["01"]}}
    for name, expected in (("old", WRONG), ("fixed", ORACLE)):
        run = runs[name]
        path = root / OUT / name
        BASE.require(run["candidate"] == BASE.digest(root / run["artifact"]) and run["component"] == "signal_notice" and
                     run["complete_for_submitted_campaign"] is True and len(run["runs"]) == len(expected) and
                     {"".join(row["inputs"]): row["stdout"] for row in run["runs"]} == expected and
                     all(row["returncode"] == 0 and row["value"] == int(row["stdout"]) for row in run["runs"]) and
                     run["report_sha256"] == BASE.digest(path / "coverage.txt") and
                     run["profile_sha256"] == BASE.digest(path / "coverage.profdata") and
                     set(run["raw_profiles"]) == {row["profraw"] for row in run["runs"]} and
                     all(BASE.digest(path / file) == checksum for file, checksum in run["raw_profiles"].items()),
                     f"invalid archived evidence for {name}")
        mappings[name] = {"receipt": f"{RUNS}#/{name}", "receipt_sha256": BASE.digest(root / RUNS),
                          "report_sha256": run["report_sha256"], "vectors": vectors[name]}
    BASE.write(root, MAPS, mappings)
    return runs


def execution(label, bits):
    return {"receipt": f"{RUNS}#/{label}", "candidate": "/candidate", "candidate_artifact": "/artifact", "target": "/target",
            "verifier": "/verifier", "run_id": "/run_id", "observation": f"/runs/{list(ORACLE).index(bits)}",
            "inputs": "/inputs", "output": "/stdout"}


def make_priors(root, project, runs):
    priors = {}
    summaries = {name: {"component": "signal_notice", "observed_inputs": list(ORACLE), "summary_percent": 100,
                        "has_original_vector_table": False, "has_number_mapping": False} for name in runs}
    BASE.write(root, SUMMARY, summaries)
    BASE.write(root, f"{OUT}/approved.json", {"original": {"requirement": CODE, "basis": BEHAVIOR_BASIS,
        "inputs": list("11"), "output": "/stdout", "expected": "0\n"}})
    BASE.write(root, f"{OUT}/diagnostic.json", {"defect": {"candidate": runs["old"]["candidate"], "run_id": runs["old"]["run_id"],
        "requirement": CODE, "inputs": list("11"), "code": f"{SOURCE_OLD}#L6",
        "evidence": [f"{SOURCE_OLD}#L6", f"{SOURCE_FIXED}#L6", f"{OUT}/old/build.json", f"{FIXED}.json", f"{RUNS}#/fixed/runs/3"]}})
    for label, run in runs.items():
        common = (project["profile"], run["candidate"], project["target"], project["standard"])
        summary = f"{SUMMARY}#/{label}"
        prior = BASE.assessment(COVERAGE, "evidence_gap", "insufficient_evidence", *common, COVERAGE_BASIS, summary,
                               "信号组件初审只提交覆盖摘要。", "补当前候选的完整原表及编号对应。", [summary])
        prior["case_id"] = "signal-mixed-initial" if label == "old" else "signal-fixed-coverage-control-initial"
        prior["findings"][0]["evidence"] = [summary]
        if label == "old":
            bug = BASE.assessment(CODE, "code_defect", "fail", *common, BEHAVIOR_BASIS, f"{SOURCE_OLD}#L6",
                "旧候选在原触发 11 实际返回 1。", "修正 valid 判定方向，并复验原触发和相邻状态。", [f"{RUNS}#/old/runs/3"])
            bug["findings"][0]["attribution"] = {"approved": APPROVED, "execution": execution("old", "11"), "cause": {
                "code": f"{SOURCE_OLD}#L6", "reason": "valid 判定符号改变了 11 的分支结果。", "witness": f"{OUT}/diagnostic.json#/defect"}}
            prior["decision"] = "fail"
            prior["scope"]["claim"] = "旧 signal_notice 候选同时存在覆盖缺证与原触发的行为违约。"
            prior["checks"].extend(bug["checks"])
            prior["findings"].extend(bug["findings"])
            prior["scope_review"]["obligations"].extend(bug["scope_review"]["obligations"])
            prior["scope_review"]["sources"].extend([BEHAVIOR_BASIS, APPROVED])
        path = INITIAL if label == "old" else FIXED_INITIAL
        BASE.write(root, path, prior)
        priors[label] = prior
    return priors


def case_record(prior, name, candidate, entries, prior_path):
    doc = deepcopy(prior)
    doc["case_id"] = name
    doc["scope"]["candidate"] = candidate
    doc["scope"]["claim"] = ("修复后的 signal_notice 候选覆盖证据独立核验。" if prior_path == FIXED_INITIAL else
                            "signal_notice 选定覆盖义务及原触发修复在该候选的本轮复审。")
    doc["scope_review"]["sources"].extend(item["plan"] for item in entries)
    doc["retest"] = {"prior": prior_path, "findings": entries}
    closed = {item["id"] for item in entries if item["status"] == "closed"}
    for check in doc["checks"]:
        if check["requirement"] in closed:
            entry = next(item for item in entries if item["id"] == check["requirement"])
            evidence = list(entry["coverage"].values()) if check["requirement"] == COVERAGE else [
                run["execution"]["receipt"] for run in entry["runs"].values()]
            check.update(status="pass", reason="原始依据见关闭索引。", evidence=evidence, evidence_sufficiency={
                "status": "sufficient", "covered": "本轮选定范围", "reasoning": "逐件校对已有原件。", "gaps": []})
    doc["findings"] = [row for row in doc["findings"] if row["id"] not in closed]
    doc["decision"] = "fail" if any(row["kind"] == "fail" for row in doc["findings"]) else (
        "insufficient_evidence" if doc["findings"] else "pass")
    doc["release_eligibility"] = "eligible" if doc["decision"] == "pass" else "blocked"
    return doc


def build_cases(root, runs, priors):
    def plan(candidate, receipt, initial):
        return {"finding_id": COVERAGE, "candidate": runs[candidate]["candidate"], "target": runs[candidate]["target"],
                "component": "signal_notice", "initial_summary": f"{SUMMARY}#/{initial}",
                "receipt": f"{RUNS}#/{receipt}", "receipt_sha256": BASE.digest(root / RUNS),
                "condition_source": f"{SOURCE_OLD if receipt == 'old' else SOURCE_FIXED}#L6",
                "conditions": {"C1": {"input": 0, "inverted": receipt == "fixed"}, "C2": {"input": 1, "inverted": False}}}

    BASE.write(root, PLANS, {"old": plan("old", "old", "old"), "old-as-fixed": plan("fixed", "old", "old"),
        "fixed": plan("fixed", "fixed", "old"), "fixed-independently": plan("fixed", "fixed", "fixed"),
        "code": {"finding_id": CODE, "fixed_candidate": runs["fixed"]["candidate"], "target": runs["fixed"]["target"],
                 "original_target": "/target", "diagnostic_supplements": [], "retest_supplements": [], "versions": {},
                 "scenarios": {"original" if bits == "11" else bits: {"inputs": list(bits), "expected": value}
                               for bits, value in ORACLE.items()}},
        "code-before": {"finding_id": CODE, "fixed_candidate": runs["old"]["candidate"], "target": runs["old"]["target"],
                        "original_target": "/target", "diagnostic_supplements": []}})
    c_open = {"id": COVERAGE, "status": "open", "method": "nasa_mcdc", "plan": f"{PLANS}#/fixed"}
    b_open = {"id": CODE, "status": "open", "plan": f"{PLANS}#/code-before"}
    b = {"id": CODE, "status": "closed", "plan": f"{PLANS}#/code", "diagnosis": {"execution": execution("old", "11"), "supplements": {}},
         "runs": {"original" if bits == "11" else bits: {"execution": execution("fixed", bits), "supplements": {}} for bits in ORACLE}}

    def close_coverage(label, plan_id):
        return {**c_open, "status": "closed", "plan": f"{PLANS}#/{plan_id}", "coverage": {
            "receipt": f"{RUNS}#/{label}", "table": f"{OUT}/{label}/coverage.txt", "mapping": f"{MAPS}#/{label}"}}

    old = close_coverage("old", "old")
    fixed = close_coverage("fixed", "fixed")
    fixed_control = close_coverage("fixed", "fixed-independently")
    b_missing = {**b, "runs": {key: item for key, item in b["runs"].items() if key != "original"}}
    return {name: (case_record(priors[history], name, runs[current]["candidate"], entries,
             INITIAL if history == "old" else FIXED_INITIAL), error) for name, history, current, entries, error in (
        ("old-coverage-only", "old", "old", [old, b_open], ()),
        ("fixed-code-only", "old", "fixed", [c_open, b], ()),
        ("old-plan-on-fixed", "old", "fixed", [old, b], ("/plan:", "approved plan for the initial finding, candidate and target")),
        ("old-evidence-on-fixed", "old", "fixed", [close_coverage("old", "old-as-fixed"), b], CANDIDATE_ERROR),
        ("both-with-fixed-evidence", "old", "fixed", [fixed, b], CANDIDATE_ERROR),
        ("missing-original", "old", "fixed", [fixed, b_missing], ("/runs/original:", "replay the original trigger")),
        ("fixed-coverage-independent", "fixed", "fixed", [fixed_control], ()),
    )}


def validate(skill, root, cases, reverse=False):
    results = {}
    for name in reversed(cases) if reverse else cases:
        doc, expected = cases[name]
        path = f"{OUT}/assessments/{name}.json"
        BASE.write(root, path, doc)
        proc = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root), "--record", path,
                               "--retest-for", doc["retest"]["prior"]], capture_output=True, text=True, check=False, timeout=5)
        diagnostic = (proc.stdout or proc.stderr).strip()
        BASE.require(proc.returncode == (1 if expected else 0) and all(text in diagnostic for text in expected),
                     f"unexpected disposition for {name}: {diagnostic}")
        accepted = proc.returncode == 0
        results[name] = {"accepted": accepted, "submitted_decision": doc["decision"],
                         "effective_eligibility": doc["release_eligibility"] if accepted else "blocked", "diagnostic": diagnostic}
    return results


def main(skill, root, evidence):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "references", "profiles"], cwd=skill)
    BASE.require(head == SKILL and not dirty, "use the frozen Skill revision")
    for name in (BASE.PROJECTS, SOURCE_FIXED, f"{BASE.SOURCE}/driver.c", FIXED, f"{FIXED}.json"):
        BASE.archived(root, name, ARCHIVE)
    for name in (f"{CASE}/DESIGN.md", SOURCE_OLD):
        BASE.archived(root, name, DESIGN)
    project = read(root, BASE.PROJECTS)["nasa"]
    if evidence:
        (root / OUT).mkdir(parents=True)
        for label in ("old", "fixed"):
            shutil.copytree(evidence / label, root / OUT / label)
        shutil.copyfile(evidence / "runs.json", root / RUNS)
    else:
        capture(root, project)
    runs = verify_raw(root)
    priors = make_priors(root, project, runs)
    for path in (INITIAL, FIXED_INITIAL):
        status = BASE.invoke_validator(skill, root, path)
        BASE.require(status["valid"], status["diagnostic"])
    cases = build_cases(root, runs, priors)
    mixed = cases["both-with-fixed-evidence"][0]["retest"]["findings"]
    BASE.require(mixed[0]["coverage"] == cases["fixed-coverage-independent"][0]["retest"]["findings"][0]["coverage"] and
                 mixed[1] == cases["fixed-code-only"][0]["retest"]["findings"][1],
                 "mixed failure must use the exact same evidence as both positive controls")
    results = validate(skill, root, cases)
    BASE.require(results == validate(skill, root, cases, True), "results depend on validation order")
    BASE.require([key for key, row in results.items() if row["effective_eligibility"] == "eligible"] == ["fixed-coverage-independent"],
                 "mixed initial finding was released without its proper closure")
    BASE.require(len(results["both-with-fixed-evidence"]["diagnostic"].splitlines()) == 1,
                 "mixed current evidence must isolate the NASA candidate-transition restriction")
    BASE.require(results["both-with-fixed-evidence"]["diagnostic"] == results["old-evidence-on-fixed"]["diagnostic"],
                 "candidate check handled valid new evidence differently from stale evidence")
    BASE.write(root, f"{OUT}/results.json", {"skill_commit": SKILL, "archive_commit": ARCHIVE, "design_commit": DESIGN,
                                           "validator": results})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, help="regrade archived run evidence instead of executing")
    args = parser.parse_args()
    BASE.require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        main(args.skill.resolve(), root, args.evidence)
        shutil.copytree(root / OUT, args.output)
