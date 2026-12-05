"""Fixed RCN-001 experiment scoring. This is not a general acceptance engine."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment/protocol.json"
PROFILE = ROOT / "profiles/jrt-0364-2026.json"
CANDIDATES = {
    "float": ROOT / "experiment/candidates/float_compare.py",
    "decimal": ROOT / "experiment/candidates/decimal_compare.py",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_optional_json(path):
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def evaluate(run, protocol):
    """Recompute the case verdicts against the frozen expected outputs."""
    checks = []
    for case, record in zip(protocol["cases"], run["records"], strict=True):
        try:
            actual = json.loads(record["stdout"])
        except ValueError:
            actual = None
        passed = (
            record["returncode"] == case["exit"]
            and not record["stderr"]
            and json.dumps(actual, sort_keys=True) == json.dumps(case["expected"], sort_keys=True)
        )
        checks.append({"id": case["id"], "passed": passed, "actual": actual})
    return checks


def finding(control, location, observed, fix, disposition):
    return {
        "control": control,
        "location": location,
        "observed": observed,
        "fix": fix,
        "disposition": disposition,
    }


def audit(packet_path, evidence_root):
    profile = read_json(PROFILE)
    protocol = read_json(PROTOCOL)
    packet = load_optional_json(packet_path)
    location = packet_path.relative_to(evidence_root).as_posix()
    findings = []
    checks = []

    def add(control, detail, observed, fix, disposition):
        item = finding(control, detail, observed, fix, disposition)
        item["basis"] = profile["controls"][control]["source"]
        findings.append(item)

    def result(decision):
        return {"packet": location, "decision": decision, "findings": findings, "checks": checks}

    if not isinstance(packet, dict):
        add("P01", location, "提交清单不能解析为 JSON 对象。", "提交有效的 JSON 清单。", "invalid_submission")
        return result("invalid_submission")

    report = packet.get("report")
    candidate = packet.get("candidate")
    if (
        packet.get("profile") != profile["profile"]
        or candidate not in tuple(CANDIDATES)
        or not isinstance(report, dict)
        or any(type(report.get(key)) is not int for key in ("planned", "passed"))
    ):
        add("P01", f"{location}#report", "配置、候选或报告计数字段不符合格式。", "按样例填写配置标识、候选名和两个整数计数。", "invalid_submission")
        return result("invalid_submission")

    receipt_ref = packet.get("receipt")
    if not isinstance(receipt_ref, str) or receipt_ref not in {
        "receipts/float.json", "receipts/decimal.json",
        "challenge-receipts/wrong-environment.json", "challenge-receipts/missing-case.json",
    }:
        add("P02", f"{location}#receipt", "缺少可定位的原始执行收据。", "补交本候选的原始收据，并在清单引用。", "insufficient_evidence")
        return result("insufficient_evidence")

    run = load_optional_json(evidence_root / receipt_ref)
    if not isinstance(run, dict):
        add("P02", receipt_ref, "收据不可读取。", "补交可解析且可定位的原始收据。", "insufficient_evidence")
        return result("insufficient_evidence")

    if run.get("candidate") != candidate or run.get("candidate_sha256") != digest(CANDIDATES[candidate]):
        add("P02", f"{receipt_ref}#candidate_sha256", f"声明候选为 {candidate}，收据标记为 {run.get('candidate')}，候选标识或指纹不符。", "引用本候选收据。没有同版记录时重跑本候选。", "insufficient_evidence")
    if run.get("protocol_sha256") != digest(PROTOCOL) or run.get("profile_sha256") != digest(PROFILE):
        add("P02", receipt_ref, "用例基线或验收配置指纹不符。", "使用冻结协议及配置取得新收据。", "insufficient_evidence")

    environment = run.get("environment")
    required = protocol["environment"]
    version = environment.get("version") if isinstance(environment, dict) else None
    if (
        not isinstance(environment, dict)
        or environment.get("mode") != required["mode"]
        or environment.get("engine") != required["engine"]
        or not isinstance(version, list) or len(version) < 2
        or any(type(part) is not int for part in version)
        or version < required["minimum_python"]
    ):
        add("P02", f"{receipt_ref}#environment", "收据环境不符合冻结协议。", "在协议要求的隔离命令行环境执行并留存环境与结果。", "insufficient_evidence")

    records = run.get("records")
    cases = protocol["cases"]
    if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
        add("P03", f"{receipt_ref}#records", "收据未提供有效的逐项记录。", "补齐逐用例原始记录。", "insufficient_evidence")
    elif [item.get("id") for item in records] != [case["id"] for case in cases]:
        missing = [case["id"] for case in cases if case["id"] not in [item.get("id") for item in records]]
        add("P03", f"{receipt_ref}#records", f"冻结用例与收据的编号或顺序不一致，缺失编号为 {missing}。", "补齐缺失用例的原始记录并核对全集，沿用仍有效的记录。", "insufficient_evidence")
    else:
        for case, record in zip(cases, records, strict=True):
            expected_command = ["python3", "-B", CANDIDATES[candidate].relative_to(ROOT).as_posix(), *case["args"]]
            if (
                record.get("command") != expected_command
                or type(record.get("returncode")) is not int
                or not all(isinstance(record.get(key), str) for key in ("stdout", "stderr"))
            ):
                add("P03", f"{receipt_ref}#{case['id']}", "输入命令或实际输出字段无法与协议对应。", "补交包含命令、退出码、stdout、stderr 的原始记录。", "insufficient_evidence")

    if findings:
        return result("insufficient_evidence")

    checks.extend(evaluate(run, protocol))
    passed = sum(item["passed"] for item in checks)
    failed = len(checks) - passed
    if report != {"planned": len(cases), "passed": passed}:
        add("P04", f"{location}#report", f"报告记录 {report}，由原始记录重算为计划 {len(cases)}、通过 {passed}。", "按实际运行重新生成报告，保留不通过的用例与缺陷记录。", "invalid_submission")
    for item, case in zip(checks, cases, strict=True):
        if not item["passed"]:
            add("P03", f"{receipt_ref}#{case['id']}", f"{case['requirements']} 预期 {case['expected']}，实际 {item['actual']}。", f"检查 {case['scenario']} 的金额及人工核对判定，修正后用同一协议复验。", "product_fail")

    gate = profile["decision"]
    if len(cases) != gate["planned_cases"]:
        add("P03", "experiment/protocol.json#cases", "协议用例分母与配置不一致。", "按冻结配置对齐协议分母。", "insufficient_evidence")
        return result("insufficient_evidence")
    if passed < gate["required_passes"] or failed > gate["required_product_failures"]:
        return result("product_fail")
    if findings:
        return result("invalid_submission")
    return result("pass")
