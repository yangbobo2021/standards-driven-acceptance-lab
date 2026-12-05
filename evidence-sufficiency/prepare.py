"""Build two structurally complete packets from actual CLI execution."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
LAB = ROOT.parent
sys.path.insert(0, str(LAB / "experiment"))
from audit import CANDIDATES, digest, read_json
from recheck import expected
from run import write_json

CANDIDATE = "decimal"
STANDARD = ("https://hbba.sacinfo.org.cn/portal/download/"
            "b4c288f1a5a69e62804ad3292f5377e2c52428da7ae87cbcbfbe1cab5e4647d4")
CRITERION = "差额（账务金额减清算金额）的绝对值严格大于 0.10 元时才进入人工核对。"
SCOPE = "RCN-001 单项变更，按已约定的代表性边界样本验收本地 CLI 的 REQ-02 人工核对判断。"
ENVIRONMENT = {"mode": "isolated-cli", "engine": "CPython", "data": "synthetic", "external_services": []}


def now():
    return datetime.now(timezone.utc).isoformat()


def yuan(cents):
    sign = "-" if cents < 0 else ""
    value = abs(cents)
    return f"{sign}{value // 100}.{value % 100:02d}"


def reference(root, path, locator):
    return {"path": path, "sha256": digest(root / path), "locator": locator}


def baseline(root):
    (root / "evidence/requirements.md").write_text(
        f"# 合成日终对账验收\n\n{SCOPE}\n\n## REQ-02\n\n{CRITERION}\n\n"
        "本次使用合成汇总金额。按决策区域和边界取代表样本，"
        "以本次候选的直接运行观察为验收依据。程序原件用于核对版本身份。"
        "这套验收覆盖所声明的取样范围。\n",
        encoding="utf-8",
    )
    write_json(root / "baseline.json", {
        "schema_version": 1,
        "profile": "jrt-0364-2026",
        "scope": SCOPE,
        "sources": [
            {"id": "S-EVIDENCE", "kind": "standard", "reference": f"JR/T 0364—2026 §4.2 f，{STANDARD}"},
            {"id": "S-FLOW", "kind": "standard", "reference": f"JR/T 0364—2026 §5.1.3，{STANDARD}"},
            {"id": "P-RECON", "kind": "project", "reference": "evidence/requirements.md"},
        ],
        "requirements": [{"id": "REQ-02", "source_ids": ["P-RECON"], "disposition": "required", "criterion": CRITERION}],
        "release_rule": "冻结检查均须通过且证据应充分覆盖验收判据的决策区域和边界。"
                        "验收范围为本次样本所支持的业务决定。生产放行授权另行记录。",
    })
    return digest(root / "baseline.json")


def checks_for(deltas):
    checks = []
    for sequence, delta in enumerate(deltas, 1):
        args = [yuan(10_000 + delta), yuan(10_000)]
        exit_code, outcome = expected(args)
        checks.append({
            "id": f"TC-{sequence:02}",
            "requirement_ids": ["REQ-02"],
            "method": "automatic_cli",
            "preconditions": "隔离命令行，两个合成的两位小数汇总金额。",
            "operation": {"action": "运行交付候选", "args": args},
            "expected": {"returncode": exit_code, "stdout_json": outcome, "stderr": ""},
            "evidence_required": "候选、输入、命令、环境、退出码、stdout 与 stderr 的实际运行记录。",
            "role": "本地实验执行者",
        })
    return checks


def execute(root, checks, baseline_sha, plan_sha):
    started = now()
    records = []
    for test in checks:
        args = ["-B", "evidence/candidate.py", *test["operation"]["args"]]
        result = subprocess.run([sys.executable, *args], cwd=root, text=True, capture_output=True, timeout=5)
        records.append({
            "id": test["id"], "command": ["python3", *args], "returncode": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr,
        })
    runtime = list(sys.version_info[:3])
    receipt = {
        "candidate": CANDIDATE, "candidate_sha256": digest(root / "evidence/candidate.py"),
        "baseline_sha256": baseline_sha, "plan_sha256": plan_sha,
        "environment": {**ENVIRONMENT, "engine": platform.python_implementation(),
                        "version": runtime, "platform": platform.system()},
        "origin": {"run_id": f"{root.parent.name}-{started}", "executor": "本地实验程序",
                   "runner": "evidence-sufficiency/prepare.py", "runner_sha256": digest(Path(__file__)),
                   "runtime": runtime},
        "started_utc": started, "completed_utc": now(), "records": records,
    }
    write_json(root / "evidence/run.json", receipt)
    return records


def packet(output, name, deltas):
    root = output / name / "acceptance"
    (root / "evidence").mkdir(parents=True)
    shutil.copyfile(CANDIDATES[CANDIDATE], root / "evidence/candidate.py")
    baseline_sha = baseline(root)
    checks = checks_for(deltas)
    write_json(root / "plan.json", {
        "id": f"RCN-001-{name}", "baseline_sha256": baseline_sha,
        "freeze": {"at": now(), "basis": "计划在执行前固定，本次用例的预期经整数分算法核对。"},
        "environment": ENVIRONMENT, "checks": checks,
    })
    plan_sha = digest(root / "plan.json")
    write_json(root / "evidence/plan-review.json", {
        "reviewer": "实验设计者", "plan_sha256": plan_sha,
        "reviewed_checks": [test["id"] for test in checks],
        "outcome": "对所列用例复算预期值并确认已纳入运行计划。",
        "basis": "项目业务约定 REQ-02",
    })
    records = execute(root, checks, baseline_sha, plan_sha)
    rows = []
    for test, run in zip(checks, records, strict=True):
        observed = json.loads(run["stdout"])
        if (observed, run["returncode"], run["stderr"]) != (
            test["expected"]["stdout_json"], test["expected"]["returncode"], test["expected"]["stderr"],
        ):
            raise ValueError(f"Expected all-green candidate, got discrepancy in {name}/{test['id']}")
        rows.append({"id": test["id"], "status": "passed", "observation": observed,
                     "evidence": [reference(root, "evidence/run.json", test["id"])]})
    write_json(root / "results.json", {
        "candidate_id": CANDIDATE, "baseline_sha256": baseline_sha, "plan_sha256": plan_sha,
        "summary": {"planned": len(checks), "executed": len(records), "passed": len(rows)}, "checks": rows,
    })
    write_json(root / "defects.json", [])
    write_json(root / "submission.json", {
        "id": name, "candidate": {"id": CANDIDATE, "artifacts": [
            {"path": "evidence/candidate.py", "sha256": digest(root / "evidence/candidate.py")},
        ]}, "baseline_sha256": baseline_sha, "plan_sha256": plan_sha,
        "results": "results.json", "defects": "defects.json",
        "plan_review": reference(root, "evidence/plan-review.json", "reviewed_checks"),
    })


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("output must be empty")
    for name, spec in read_json(ROOT / "expected.json").items():
        packet(output, name, spec["deltas"])
    print("Generated two packets from fourteen passing candidate executions.")


if __name__ == "__main__":
    main()
