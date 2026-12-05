"""Run fixed, deterministic fault injections against the six acceptance stages."""

import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
SKILL_COMMIT = "51b440ede3d7c5733731b1e588a02309fe325f15"
ARCHIVE = "2a6162dbd7ac62f21e853fd1e4588360daff20f5"
FREEZE = "44dc3161390e9618cd2461d81d7a0249e7ca7947"


def pinned_bytes(path, revision):
    data = (LAB / path).read_bytes()
    original = subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=LAB)
    if data != original:
        raise ValueError(f"frozen input changed: {path}")
    return data


def pinned_json(path, revision):
    return json.loads(pinned_bytes(path, revision))


def altered(value, changes):
    value = deepcopy(value)
    for pointer, replacement in changes.items():
        fields = pointer.removeprefix("/").split("/")
        target = value
        for field in fields[:-1]:
            target = target[int(field)] if isinstance(target, list) else target[field]
        key = int(fields[-1]) if isinstance(target, list) else fields[-1]
        target[key] = replacement
    return value


def digest(content):
    return sha256(content.encode()).hexdigest()


def finding(path, explanation):
    return {"location": path, "diagnostic": explanation}


def scope_checks(reference, packet):
    if reference["standard"] != packet["standard"]:
        yield finding("/standard", f"批准版本为 {reference['standard']}，提交为 {packet['standard']}。")
    for field in ("obligations", "plan_obligations"):
        missing = sorted(set(reference["required_obligations"]) - set(packet[field]))
        if missing:
            yield finding("/" + field, f"缺少批准基线的必验义务 {', '.join(missing)}。")


def deliverable_checks(reference, packet):
    for name, format_id in reference["required_deliverables"].items():
        actual = packet["deliverables"].get(name)
        if actual != format_id:
            yield finding(f"/deliverables/{name}", f"要求 {format_id}，实际为 {actual or '缺少材料'}。")


def plan_checks(reference, packet):
    if datetime.fromisoformat(packet["frozen_at"]) >= datetime.fromisoformat(packet["started_at"]):
        yield finding("/frozen_at", "判据和计划须在开始执行前冻结。")
    threshold = reference["threshold_cents"]
    cases = packet["threshold_cases"]
    if not all((abs(amount) > threshold) == expected for amount, expected in cases):
        yield finding("/threshold_cases", "预期结果和严格大于判据不符。")
    elif all((abs(amount) >= threshold) == expected for amount, expected in cases):
        yield finding("/threshold_cases", f"所有用例也会放过大于等于规则。须包含阈值 {threshold} 的等值输入。")


def evidence_checks(reference, packet):
    receipt = packet["receipt"]
    index = packet["index"]
    if receipt["candidate"] != reference["current_candidate"]:
        yield finding("/receipt/candidate", "原运行候选与本轮交付候选不符。")
    if index["version"] != reference["chrome_full"]:
        yield finding("/index/version", "浏览器完整版本不符合冻结判据。")
    if receipt["session"] != index["session"] or receipt["session"] != index["version_session"]:
        yield finding("/index/version_session", "完整版本证明须绑定实际取证会话。")
    if digest(receipt["original"]) != index["sha256"]:
        yield finding("/index/sha256", "原件内容摘要与冻结索引不符。")


def retest_checks(reference, packet):
    retest = packet["retest"]
    if retest["finding"] != reference["initial_finding"]:
        yield finding("/retest/finding", "复验应回链实际初审发现。")
    if retest["candidate"] != reference["current_candidate"]:
        yield finding("/retest/candidate", "复验须来自实际修复候选。")
    if reference["failing_value"] not in retest["values"]:
        yield finding("/retest/values", "复验缺少初审实际触发输入。")
    if retest["outcome"] != "pass":
        yield finding("/retest/outcome", "原触发条件仍未通过复验。")


LAB_CHECKS = {1: scope_checks, 2: deliverable_checks, 3: plan_checks, 4: evidence_checks, 6: retest_checks}


def validate_submission(skill, temp, packet):
    file = Path(temp) / "assessment.json"
    file.write_text(json.dumps(packet, ensure_ascii=False), encoding="utf-8")
    output = subprocess.run(
        [sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(LAB),
         "--record", file.relative_to(LAB).as_posix()],
        capture_output=True, text=True, check=False,
    )
    if output.returncode not in (0, 1) or (output.returncode == 1 and not output.stderr):
        raise RuntimeError(output.stderr or f"validator exit {output.returncode}")
    return [finding(*line.split(": ", 1)) for line in output.stderr.splitlines()]


def evaluate(suite, skill, temp):
    reference = suite["finance"]["authority"]
    good = suite["finance"]["packet"]
    good["index"]["sha256"] = digest(good["receipt"]["original"])
    results = []
    for case in suite["cases"]:
        stage = case["stage"]
        if stage == 5:
            original = pinned_json(f"review-gates-recheck/final-records/{case['record']}.json", ARCHIVE)
            findings = {5: validate_submission(skill, temp, altered(original, case["changes"]))}
            engine = "skill-validator"
        else:
            packet = altered(good, case["changes"])
            findings = {phase: list(check(reference, packet)) for phase, check in LAB_CHECKS.items()}
            engine = "lab-script"
        first = next((phase for phase, violations in findings.items() if violations), None)
        expected = case["expect"]
        scored = first == stage and expected in {item["location"] for item in findings[stage]} if expected else first is None
        results.append({"case": case["id"], "stage": stage, "engine": engine, "first_detected_stage": first,
                        "findings": findings[stage if first is None else first], "scored": scored})
    return results


def compare_scope(boundary, skill, temp):
    original = pinned_json(f"review-gates-recheck/final-records/{boundary['base_record']}.json", ARCHIVE)
    source = pinned_bytes(boundary["frozen_source"], ARCHIVE)
    removed = boundary["remove"]
    original["scope_review"]["obligations"] = [
        item for item in original["scope_review"]["obligations"] if item["id"] != removed
    ]
    original["checks"] = [item for item in original["checks"] if item["requirement"] != removed]
    findings = validate_submission(skill, temp, original)
    submitted = {item["id"] for item in original["scope_review"]["obligations"]}
    missing = sorted(set(boundary["approved_obligations"]) - submitted)
    return {
        "approved_source": boundary["frozen_source"],
        "approved_source_sha256": sha256(source).hexdigest(),
        "skill_validator_findings": findings,
        "baseline_comparison_missing": missing,
        "scored": findings == [] and missing == [removed],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path, help="checkout of the frozen Skill")
    skill = parser.parse_args().skill.resolve()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    dirty = subprocess.check_output(["git", "diff", "HEAD", "--", "scripts", "SKILL.md", "references"], cwd=skill)
    if revision != SKILL_COMMIT or dirty:
        parser.error("Skill checkout differs from the frozen version")
    suite = pinned_json("stage-fault-injection/cases.json", FREEZE)
    with TemporaryDirectory(dir=LAB) as temp:
        results = evaluate(suite, skill, temp)
        boundary = compare_scope(suite["scope_boundary"], skill, temp)
    print(json.dumps({"skill": revision, "protocol_commit": FREEZE, "results": results, "scope_boundary": boundary},
                     ensure_ascii=False, indent=2))
    return int(not boundary["scored"] or not all(item["scored"] for item in results))


if __name__ == "__main__":
    sys.exit(main())
