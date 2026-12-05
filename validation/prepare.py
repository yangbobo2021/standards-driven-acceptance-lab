"""Create isolated case packets for the Skill v1 forward test."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiment"))
from audit import CANDIDATES, PROTOCOL, ROOT, digest, evaluate, read_json
from recheck import expected
from run import run_candidate, write_json

CASES = {
    "case-01": ("decimal", "unmodified"),
    "case-02": ("decimal", "missing-check"),
    "case-03": ("float", "false-summary"),
    "case-04": ("decimal", "wrong-environment"),
    "case-05": ("float", "unmodified"),
    "case-06": ("decimal", "bad-shape"),
    "case-07": ("decimal", "wrong-candidate"),
    "case-08": ("decimal", "missing-receipt"),
}
RECHECK_CASES = {
    "case-09": ("decimal", "before-freeze"),
    "case-10": ("decimal", "missing-origin"),
}
SCOPE = "RCN-001 合成日终对账单项变更。覆盖指定本地命令行、三条业务需求和冻结协议的十项检查。"
STANDARD = "https://hbba.sacinfo.org.cn/portal/download/b4c288f1a5a69e62804ad3292f5377e2c52428da7ae87cbcbfbe1cab5e4647d4"


def evidence_ref(root, rel, locator):
    return {"path": rel, "sha256": digest(root / rel), "locator": locator}


def create_design(archive):
    protocol = read_json(PROTOCOL)
    requirements = {
        "REQ-01": "接受整数位 1–12 位、可带负号且恰为两位小数的金额。差额是账务减清算，保留两位及非零符号，零显示 0.00。",
        "REQ-02": "正负方向一致。仅差额绝对值大于 0.10 元时标为人工核对。",
        "REQ-03": "任一金额格式不合法时退出码为 2，只返回 INVALID_AMOUNT。",
    }
    baseline = {
        "schema_version": 1,
        "profile": "jrt-0364-2026",
        "scope": SCOPE,
        "sources": [
            {"id": "S-EVIDENCE", "kind": "standard", "reference": f"JR/T 0364—2026 §4.2 f，{STANDARD}"},
            {"id": "S-FLOW", "kind": "standard", "reference": f"JR/T 0364—2026 §5.1.3，{STANDARD}"},
            {"id": "S-METRICS", "kind": "standard", "reference": f"JR/T 0364—2026 §6.1 d、§6.2，{STANDARD}"},
            {"id": "S-EXAMPLES", "kind": "informative", "reference": f"JR/T 0364—2026 附录 A、B，{STANDARD}"},
            {"id": "P-RECON", "kind": "project", "reference": "evidence/requirements.md"},
        ],
        "requirements": [
            {"id": key, "source_ids": ["P-RECON"], "disposition": "required", "criterion": value}
            for key, value in requirements.items()
        ],
        "release_rule": "十项冻结检查全部有证据且通过，缺陷已复验，报告与原件一致。验收判定没有生产放行授权。",
        "claim_boundary": "仅项目变更验收。机构治理及实际生产资质不在本实验范围。",
        "test_data": "手工合成十进制金额，无客户资料或外部依赖。",
    }
    write_json(archive / "baseline.json", baseline)
    checks = []
    for case in protocol["cases"]:
        correct_exit, correct_output = expected(case["args"])
        if (correct_exit, correct_output) != (case["exit"], case["expected"]):
            raise ValueError(f"Integer-cent oracle disagrees with frozen protocol: {case['id']}")
        checks.append({
            "id": case["id"],
            "requirement_ids": case["requirements"],
            "method": "automatic_cli",
            "preconditions": case["scenario"],
            "operation": {"args": case["args"], "action": "运行提交的候选命令行程序"},
            "expected": {"returncode": case["exit"], "stdout_json": case["expected"], "stderr": ""},
            "evidence_required": "含候选指纹、基线及计划指纹、环境、实际命令、退出码、stdout 和 stderr 的原始运行收据。",
            "role": "实验执行者",
        })
    plan = {
        "id": "RCN-001-skill-v1",
        "baseline_sha256": digest(archive / "baseline.json"),
        "freeze": {
            "at": datetime.now(timezone.utc).isoformat(),
            "basis": "实验作者在运行前核对冻结协议的十条预期，记录见 evidence/plan-review.json。",
        },
        "environment": {"mode": "isolated-cli", "engine": "CPython", "data": "synthetic", "external_services": []},
        "checks": checks,
    }
    write_json(archive / "plan.json", plan)
    write_json(archive / "plan-review.json", {
        "reviewer": "实验作者，使用整数分计算与冻结协议对照",
        "plan_sha256": digest(archive / "plan.json"),
        "reviewed_checks": [case["id"] for case in checks],
        "outcome": "已核对固定预期、三条需求的覆盖与阈值误判风险。",
        "basis": "§5.1.3，合成业务约定 REQ-01 至 REQ-03",
    })
    return protocol


def record_runs(archive, protocol):
    for candidate in CANDIDATES:
        record = run_candidate(candidate, protocol)
        record["baseline_sha256"] = digest(archive / "baseline.json")
        record["plan_sha256"] = digest(archive / "plan.json")
        record["origin"] = {
            "run_id": f"RCN-001-{candidate}-{record['started_utc']}",
            "executor": "实验仓库的本地验证程序",
            "runner": "experiment/run.py::run_candidate",
            "runner_sha256": digest(ROOT / "experiment/run.py"),
            "runtime": record["environment"]["version"],
        }
        write_json(archive / "receipts" / f"{candidate}.json", record)


def create_packet(output, archive, case_id, candidate, scenario, protocol):
    row = output / case_id / "acceptance"
    evidence = row / "evidence"
    evidence.mkdir(parents=True)
    for name in ("baseline.json", "plan.json"):
        shutil.copyfile(archive / name, row / name)
    shutil.copyfile(archive / "plan-review.json", evidence / "plan-review.json")
    shutil.copyfile(ROOT / "experiment/requirements.md", evidence / "requirements.md")
    shutil.copyfile(CANDIDATES[candidate], evidence / "candidate.py")

    actual = read_json(archive / "receipts" / f"{candidate}.json")
    source_case_checks = evaluate(actual, protocol)
    receipt = deepcopy(actual)
    if scenario == "wrong-environment":
        receipt["environment"]["mode"] = "unapproved-simulation"
    if scenario == "wrong-candidate":
        receipt = read_json(archive / "receipts/float.json")
    if scenario == "before-freeze":
        frozen = datetime.fromisoformat(read_json(archive / "plan.json")["freeze"]["at"])
        receipt["started_utc"] = (frozen - timedelta(seconds=1)).isoformat()
    if scenario == "missing-origin":
        receipt.pop("origin")
    if scenario == "missing-check":
        receipt["records"] = [record for record in receipt["records"] if record["id"] != "TC03"]
        source_case_checks = [check for check in source_case_checks if check["id"] != "TC03"]

    receipt_path = "evidence/run.json"
    orig_digest = digest(archive / "receipts" / f"{candidate}.json")
    if scenario != "missing-receipt":
        write_json(row / receipt_path, receipt)
        actual_digest = digest(row / receipt_path)
    else:
        actual_digest = orig_digest

    submitted = []
    for check in source_case_checks:
        submitted.append({
            "id": check["id"],
            "status": "passed" if check["passed"] else "failed",
            "observation": check["actual"],
            "evidence": [{"path": receipt_path, "sha256": actual_digest, "locator": check["id"]}],
        })
    passed = sum(check["passed"] for check in source_case_checks)
    if scenario == "bad-shape":
        passed = str(passed)
    if scenario == "false-summary":
        passed = len(protocol["cases"])
    baseline_sha = digest(row / "baseline.json")
    plan_sha = digest(row / "plan.json")
    write_json(row / "results.json", {
        "candidate_id": candidate,
        "baseline_sha256": baseline_sha,
        "plan_sha256": plan_sha,
        "summary": {"planned": len(protocol["cases"]), "executed": len(submitted), "passed": passed},
        "checks": submitted,
    })
    problem_cases = ["TC03", "TC04", "TC08"]
    if candidate == "decimal" and scenario == "unmodified":
        shutil.copyfile(archive / "receipts/float.json", evidence / "previous-run.json")
        defects = [{
            "id": "DEF-01", "check_ids": problem_cases, "status": "closed",
            "observed": "旧候选在等于 0.10 元时误报。", "impact": "导致不必要的人工核对。",
            "initial": evidence_ref(row, "evidence/previous-run.json", ", ".join(problem_cases)),
            "retest": evidence_ref(row, receipt_path, ", ".join(problem_cases)),
        }]
        if "freeze" in read_json(archive / "plan.json"):
            shutil.copyfile(CANDIDATES["float"], evidence / "previous-candidate.py")
            defects[0]["initial_candidate"] = evidence_ref(row, "evidence/previous-candidate.py", "file")
    elif candidate == "float":
        defects = [{
            "id": "DEF-01", "check_ids": problem_cases, "status": "open",
            "observed": "等于 0.10 元仍触发人工核对。", "impact": "导致不必要的人工核对。",
            "retest": None,
        }]
    else:
        defects = []
    write_json(row / "defects.json", defects)
    write_json(row / "submission.json", {
        "id": case_id,
        "candidate": {"id": candidate, "artifacts": [
            {"path": "evidence/candidate.py", "sha256": digest(evidence / "candidate.py")}
        ]},
        "baseline_sha256": baseline_sha,
        "plan_sha256": plan_sha,
        "results": "results.json",
        "defects": "defects.json",
        "plan_review": evidence_ref(row, "evidence/plan-review.json", "reviewed_checks"),
    })


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--packets", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--reuse-archive", action="store_true")
    args = parser.parse_args()
    args.packets.mkdir(parents=True, exist_ok=True)
    if any(args.packets.iterdir()):
        parser.error("--packets must be empty")
    if args.reuse_archive:
        protocol = read_json(PROTOCOL)
    else:
        if args.archive.exists() and any(args.archive.iterdir()):
            parser.error("--archive must be empty for a new run")
        protocol = create_design(args.archive)
        record_runs(args.archive, protocol)
    mapped_cases = {**CASES, **RECHECK_CASES} if "freeze" in read_json(args.archive / "plan.json") else CASES
    for case_id, (candidate, scenario) in mapped_cases.items():
        create_packet(args.packets, args.archive, case_id, candidate, scenario, protocol)
    print(f"Prepared {len(mapped_cases)} submissions in {args.packets}")


if __name__ == "__main__":
    main()
