"""Replay native high-assurance evidence and check current attribution records."""

import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


LAB = Path(__file__).resolve().parents[1]
BASE = "26645ef7caaff519c9b7199d30fef006700f6270"
DESIGN = "716f468e8ef5bae2b4f5da10892cc4404669ff9a"
SKILL = "905ece9a967809f5be93aac69601c63d43a18eda"
CASE = "high-assurance-attribution"
OUT = f"{CASE}/generated"
NATIVE = "high-assurance-stage-regression/native"
PROJECTS = "high-assurance-stage-regression/projects.json"
SOURCE = "high-assurance-stage-regression/source"
PACKET = "reverse-supplement-blind/inputs/round-A.json"
OLD = f"{NATIVE}/auto/build/defect-control/lamp_status"
FIXED = f"{NATIVE}/auto/build/current/lamp_status"
GATEWAY = f"{CASE}/ecu_gateway.py"
MANIFEST = f"{OUT}/gateway-manifest.json"
RECEIPTS = f"{OUT}/receipts.json"
PREDICATE = f"{OUT}/ecu-approved.json#/stale"
WITNESS = f"{OUT}/ecu-diagnostic.json#/direct"
CODE = f"{SOURCE}/lamp_status.c#L2-L10"
GATEWAY_GAPS = ("effective_configuration", "loaded_provider", "provider_exchange")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def archived(root, name, rev=BASE):
    raw = subprocess.check_output(["git", "show", f"{rev}:{name}"], cwd=LAB)
    require((LAB / name).read_bytes() == raw, f"frozen evidence changed: {name}")
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return path


def native_paths(root):
    names = [PROJECTS, PACKET, "exact-repair-recheck/run.py", f"{SOURCE}/lamp_status.c", f"{SOURCE}/driver.c",
             OLD, FIXED, f"{OLD}.json", f"{FIXED}.json", f"{NATIVE}/auto/retest/still-fails/run.json",
             f"{NATIVE}/auto/retest/repaired/run.json", f"{NATIVE}/auto/fixtures/approved-plan.json"]
    for name in names:
        archived(root, name)
    for name in (f"{CASE}/DESIGN.md", GATEWAY):
        archived(root, name, DESIGN)


def invoke(args, env=None):
    return subprocess.run(args, cwd=LAB, env=env, capture_output=True, text=True, timeout=30, check=True)


def observe(command, inputs, profile, other=None):
    env = {"LLVM_PROFILE_FILE": str(profile), **(other or {})}
    proc = invoke([*command, *inputs], env)
    require(proc.stderr == "" and proc.stdout in ("0\n", "1\n"), "invalid native indicator output")
    return {"inputs": inputs, "stdout": proc.stdout, "returncode": proc.returncode}


def indicator_replay(root, project):
    inputs = project["trigger"]
    expected = f"{project['expected']}\n"
    receipts = {}
    for label, binary, original in (("defect", OLD, "still-fails"), ("fixed", FIXED, "repaired")):
        build = json.loads((root / f"{binary}.json").read_text())
        run = json.loads((root / f"{NATIVE}/auto/retest/{original}/run.json").read_text())
        checksum = digest(LAB / binary)
        require(checksum == run["candidate"] == build["binary_sha256"] and
                digest(root / f"{SOURCE}/lamp_status.c") == build["source_sha256"] and
                digest(root / f"{SOURCE}/driver.c") == build["driver_sha256"] and run["target"] == project["target"],
                "ECU source, build, candidate or target mismatch")
        observation = observe([str(LAB / binary)], inputs, root / f"{label}.profraw")
        require(observation["stdout"] == run["observation"]["stdout"] and inputs == run["observation"]["inputs"],
                "replay differs from the archived ECU observation")
        receipts[label] = {"run_id": f"ecu-direct-{label}", "candidate": checksum, "artifact": binary,
                           "observation": observation, "target": project["target"]}
    bad_command = json.loads((root / f"{OLD}.json").read_text())["command"]
    fixed_command = json.loads((root / f"{FIXED}.json").read_text())["command"]
    source = (root / f"{SOURCE}/lamp_status.c").read_text()
    require(bad_command[:-1].count("-DDEFECT_CONTROL") == 1 and
            [arg for arg in bad_command[:-1] if arg != "-DDEFECT_CONTROL"] == fixed_command[:-1] and
            "#ifdef DEFECT_CONTROL\n    return valid;" in source and "if (valid && fresh)" in source and
            receipts["defect"]["observation"]["stdout"] == f"{int(inputs[0])}\n" != expected and
            receipts["fixed"]["observation"]["stdout"] == expected, "code branch and controlled outputs do not isolate the defect")
    return receipts


def gateway_replay(root, project, receipts):
    write(root, MANIFEST, {"adapter": {"path": GATEWAY, "sha256": digest(root / GATEWAY)},
                           "nominal_provider": {"path": FIXED, "sha256": receipts["fixed"]["candidate"]}})
    command = [sys.executable, "-I", "-B", str(LAB / GATEWAY)]
    controls = {}
    for name, mode, binary in (("nominal", "strict", FIXED), ("configuration_only", "ignore", FIXED),
                               ("dependency_only", "strict", OLD)):
        actual = observe(command, project["trigger"], root / f"gateway-{name}.profraw",
                         {"ECU_FRESHNESS_MODE": mode, "ECU_STATUS_PROVIDER": str(LAB / binary)})
        controls[name] = {"mode": mode, "provider_sha256": digest(LAB / binary), "observation": actual}
    primary = observe(command, project["trigger"], root / "gateway-primary.profraw",
                      {"ECU_FRESHNESS_MODE": "ignore", "ECU_STATUS_PROVIDER": str(LAB / FIXED)})
    require(controls["nominal"]["observation"]["stdout"] == f"{project['expected']}\n" and
            primary["stdout"] != controls["nominal"]["observation"]["stdout"] and
            primary["stdout"] == controls["configuration_only"]["observation"]["stdout"] ==
            controls["dependency_only"]["observation"]["stdout"], "ambiguous behavior controls did not converge")
    receipts["gateway"] = {"run_id": "ecu-integrated-unresolved", "candidate": digest(root / MANIFEST),
                           "artifact": MANIFEST, "target": project["target"], "observation": primary,
                           "effective_configuration": None, "loaded_provider": None, "provider_exchange": None}
    write(root, f"{OUT}/gateway-controls.json", controls)


def nasa_coverage(root):
    project = "high-assurance-stage-regression"
    binary = f"{NATIVE}/nasa/build/current/signal_notice"
    profile = f"{NATIVE}/nasa/thin/signal_notice"
    names = [binary, f"{SOURCE}/signal_notice.c", f"{profile}/run.json", f"{profile}/coverage.profdata",
             f"{profile}/coverage.txt"]
    for name in names:
        archived(root, name)
    receipt = json.loads((root / f"{profile}/run.json").read_text())
    require(receipt["candidate"] == digest(root / binary) and
            receipt["profile_sha256"] == digest(root / f"{profile}/coverage.profdata") and
            receipt["report_sha256"] == digest(root / f"{profile}/coverage.txt"), "NASA native coverage binding")
    require(receipt["complete_for_submitted_campaign"] and len(receipt["runs"]) == 2 and
            {row["profraw"] for row in receipt["runs"]} == receipt["raw_profiles"].keys(), "NASA campaign evidence incomplete")
    for name, checksum in receipt["raw_profiles"].items():
        require(digest(archived(root, f"{profile}/{name}")) == checksum, f"NASA raw profile changed: {name}")
    args = ["xcrun", "llvm-cov", "show", binary, f"-instr-profile={profile}/coverage.profdata", "--show-mcdc",
            "--show-branches=count", f"{project}/source/signal_notice.c"]
    raw = invoke(args).stdout
    measure = re.compile(r"MC/DC Coverage for Decision: ([0-9.]+)%")
    require(measure.findall(raw) == measure.findall((root / f"{profile}/coverage.txt").read_text()) == ["50.00"],
            "NASA recomputed native summary differs from the frozen receipt")
    write(root, f"{OUT}/nasa-native-coverage.json", {"command": args, "stdout": raw, "percent": 50, "candidate": receipt["candidate"]})
    return receipt["candidate"], f"{profile}/run.json"


def assessment(key, category, decision, profile, candidate, target, standard, basis, location, observed, fix, evidence):
    finding = {"id": key, "requirement": key, "kind": decision, "category": category, "location": location,
               "basis": basis, "observed": observed, "impact": "阻断当前声明范围内的交付。", "fix": fix}
    pending = decision == "insufficient_evidence"
    return {"schema_version": 2, "case_id": key, "profile": profile, "reviewer": "lab-deterministic",
            "scope": {"candidate": candidate, "standard": standard, "environment": target, "claim": observed},
            "scope_review": {"status": "complete", "reason": "按已冻结模拟项目判据核对。", "sources": [basis],
                             "frozen_plan": basis, "obligations": [{"id": key, "basis": basis, "reason": observed,
                                                                    "applicability": "required", "route": "planned",
                                                                    "reference": basis}]},
            "checks": [{"requirement": key, "status": decision, "evidence": evidence, "reason": observed,
                        "evidence_sufficiency": {"status": "insufficient" if pending else "sufficient", "covered": observed,
                                                 "reasoning": observed, "gaps": [fix] if pending else []}}],
            "findings": [finding], "evidence_conflicts": [], "decision": decision, "release_eligibility": "blocked",
            "release_authorization": None}


def ecu_reports(root, project, receipts):
    basis = f"{PROJECTS}#/auto/rules/closure"
    common = (project["target"], project["standard"], basis)
    code = assessment("ecu-code", "code_defect", "fail", project["profile"], receipts["defect"]["candidate"], *common, CODE,
                      "候选把有效但陈旧输入报告为健康，隔离回放确认该构建分支忽略 fresh。",
                      "改正陈旧状态分支，在修复候选复验原触发及受影响状态。",
                      [f"{RECEIPTS}#/defect", f"{RECEIPTS}#/fixed", f"{OLD}.json", f"{FIXED}.json"])
    gateway_fix = ("补 ecu-integrated-unresolved 同次运行的实效 freshness 配置值和配置摘要、实际加载的状态提供方摘要、"
                   "该提供方收到的参数和原始返回。若原次记录无法找回，在同候选上定向重放 1,0，每次只改变配置或依赖后对照。")
    require(all(receipts["gateway"][key] is None for key in GATEWAY_GAPS), "gateway attribution view now contains diagnostic evidence")
    gateway = assessment("ecu-cause-unknown", "behavior_violation", "fail", project["profile"], receipts["gateway"]["candidate"],
                         *common, f"{RECEIPTS}#/gateway/observation/stdout", "集成候选的原始边界结果 1 违反批准预期 0。",
                         gateway_fix, [f"{RECEIPTS}#/gateway", MANIFEST])
    for label, report in (("defect", code), ("gateway", gateway)):
        approved = f"{OUT}/ecu-approved.json#/{label}"
        report["scope_review"]["sources"].append(approved)
        report["findings"][0]["attribution"] = {"approved": approved,
            "execution": {"receipt": f"{RECEIPTS}#/{label}", "candidate": "/candidate", "candidate_artifact": "/artifact",
                          "run_id": "/run_id", "observation": "/observation", "inputs": "/inputs", "output": "/stdout"}}
    code["findings"][0]["attribution"]["cause"] = {"code": CODE, "witness": WITNESS,
        "reason": "同源、同驱动、同触发与同运行环境。只含缺陷选项的构建按 valid 返回，忽略 fresh。"}
    write(root, f"{OUT}/ecu-approved.json", {label: {"requirement": report["case_id"], "basis": basis, "inputs": project["trigger"],
                                                    "output": "/stdout", "expected": f"{project['expected']}\n"}
                                               for label, report in (("defect", code), ("gateway", gateway))})
    write(root, f"{OUT}/ecu-diagnostic.json", {"direct": {"candidate": receipts["defect"]["candidate"],
        "run_id": receipts["defect"]["run_id"], "requirement": "ecu-code", "inputs": project["trigger"], "code": CODE,
        "evidence": [CODE, f"{OLD}.json", f"{FIXED}.json", f"{RECEIPTS}#/fixed/observation"]}})
    return code, gateway


def archive_reports(root, projects):
    replay = runpy.run_path(str(LAB / "exact-repair-recheck/run.py"))["current_block"]
    packet = json.loads((root / PACKET).read_text())["cases"]
    reports = {}
    for index, family, key, category, observed in (
        (2, "nasa", "nasa-coverage-gap", "evidence_gap", "信号提示只有 100% 摘要，缺工具原始向量表和编号对应。"),
        (4, "faa", "faa-late-approval", "test_process", "确认批准晚于冻结，且批准发生于开跑时。"),
    ):
        project = projects[family]
        case = packet[index]
        result = replay(index, case)
        evidence = [result["location"], result["basis"], *result["retain"]]
        if family == "nasa":
            candidate = case["case"]["materials"]["E2"]["data"]["components"]["signal_notice"]["artifact_sha256"]
        else:
            plan = case["case"]["materials"]["E2"]["data"]["plan"]
            require(datetime.fromisoformat(plan["approved_at"]) == datetime.fromisoformat(plan["started_at"]),
                    "FAA opening-time statement no longer holds")
            build = archived(root, f"{NATIVE}/faa/build/current/cabin_status.json")
            candidate = json.loads(build.read_text())["binary_sha256"]
            runner = f"{NATIVE}/faa/full/cabin_status/run.json"
            native_run = json.loads(archived(root, runner).read_text())
            roles = case["case"]["materials"]["P2"]["data"]
            require(native_run["candidate"] == candidate and native_run["target"] == plan["target"] == roles["target"] and
                    native_run["started_at"] == plan["started_at"] and plan["reviewer"] in roles["authorized_verifiers"] and
                    plan["reviewer"] != plan["author"], "FAA late approval no longer points at the approved role and original run")
            evidence.append(f"{runner}#/started_at")
        basis = f"{PACKET}#/cases/{index}/case/materials/P1/data/rule"
        report = assessment(key, category, result["decision"], project["profile"], candidate, project["target"], project["standard"],
                            basis, result["location"], observed, result["next_step"], evidence)
        report["findings"][0]["evidence"] = evidence
        reports[key] = report
    candidate, native = nasa_coverage(root)
    project = projects["nasa"]
    key = "nasa-coverage-50"
    live = f"{OUT}/nasa-native-coverage.json#/percent"
    report = assessment(key, "test_process", "fail", project["profile"], candidate, project["target"], project["standard"],
                        f"{PROJECTS}#/nasa/rules/coverage", live, "完整少采样收据和 LLVM 原生重算均证实 signal_notice 覆盖为 50%。",
                        "仅补该信号组件缺少的独立影响对，然后复算原始覆盖。", [native, live])
    report["findings"][0]["evidence"] = [native, live]
    reports[key] = report
    return reports


def validate(skill, root, reports, reverse):
    controls = {}
    for key in ("nasa-coverage-gap", "nasa-coverage-50", "faa-late-approval", "ecu-cause-unknown"):
        label = f"{key}-as-code"
        altered = deepcopy(reports[key])
        altered["case_id"] = label
        altered["findings"][0]["category"] = "code_defect"
        controls[label] = altered
    key = "ecu-cause-unknown-with-unrelated-diagnostic"
    altered = deepcopy(controls["ecu-cause-unknown-as-code"])
    altered["case_id"] = key
    altered["findings"][0]["attribution"]["cause"] = reports["ecu-code"]["findings"][0]["attribution"]["cause"]
    controls[key] = altered
    cases = {**reports, **controls}
    order = reversed(cases) if reverse else cases
    results = {}
    for key in order:
        report = cases[key]
        path = f"{OUT}/assessments/{key}.json"
        write(root, path, report)
        process = invoke_validator(skill, root, path)
        require(process["valid"] == (key in reports), f"unexpected acceptance: {key}: {process}")
        results[key] = {**process, "decision": report["decision"], "category": report["findings"][0]["category"],
                        "eligibility": report["release_eligibility"], "fix": report["findings"][0]["fix"]}
    expected_diagnostics = {
        "nasa-coverage-gap-as-code": "/findings/0/category: classify this finding as one of evidence_gap",
        "nasa-coverage-50-as-code": "/findings/0/attribution: supply approved and execution with raw output",
        "faa-late-approval-as-code": "/findings/0/attribution: supply approved and execution with raw output",
        "ecu-cause-unknown-as-code": "/findings/0/attribution/cause",
        "ecu-cause-unknown-with-unrelated-diagnostic": "/findings/0/attribution/cause/witness: bind the diagnostic",
    }
    for key, diagnostic in expected_diagnostics.items():
        require(diagnostic in results[key]["diagnostic"], f"imprecise rejection reason: {key}")
    require(all(row["eligibility"] == "blocked" for row in results.values()), "regression failed to block release")
    return results


def invoke_validator(skill, root, path):
    proc = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(root), "--record", path],
                          capture_output=True, text=True, timeout=5, check=False)
    return {"valid": proc.returncode == 0, "diagnostic": (proc.stdout or proc.stderr).strip()}


def main(skill, root):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "SKILL.md", "scripts", "references", "profiles"], cwd=skill)
    require(head == SKILL and not dirty, "use the frozen Skill revision")
    native_paths(root)
    projects = json.loads((root / PROJECTS).read_text())
    receipts = indicator_replay(root, projects["auto"])
    gateway_replay(root, projects["auto"], receipts)
    write(root, RECEIPTS, receipts)
    ecu, gateway = ecu_reports(root, projects["auto"], receipts)
    reports = {item["case_id"]: item for item in (ecu, gateway)}
    reports.update(archive_reports(root, projects))
    first = validate(skill, root, reports, False)
    require(first == validate(skill, root, reports, True), "verdicts or diagnostics changed when order reversed")
    write(root, f"{OUT}/results.json", {"skill_commit": SKILL, "archive_commit": BASE, "design_commit": DESIGN,
                                       "native_ecu_processes": 6, "nasa_native_coverage_recomputations": 1,
                                       "faa_product_runs": 0,
                                       "gateway_missing_evidence": [f"{RECEIPTS}#/gateway/{key}" for key in GATEWAY_GAPS],
                                       "validation": first})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.exists(), "use a new output directory")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        main(args.skill.resolve(), root)
        shutil.copytree(root / OUT, args.output)
