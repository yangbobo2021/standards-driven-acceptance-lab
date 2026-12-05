"""Generate reviewed booking records and exercise the Skill's formal-package validator."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
PROJECT = "end-to-end-check/inputs/accessibility/PROJECT.md"
PLAN = "review-gates-recheck/inputs/plan.json"
SIMULATION = "review-gates-recheck/inputs/observations.json"
INVENTORY = "review-gates-recheck/inputs/invalid-inventory.json"
BASE = "wcag-keyboard-switch/outputs/"
AUTO = BASE + "automatic/events.ndjson"
MANUAL = BASE + "manual-continuation.json"
PREVIOUS = "end-to-end-recheck/outputs/accessibility/evidence/chrome-20261205-r2/"
PREVIOUS_TRACE = PREVIOUS + "trace.jsonl"
RAW_EXIT = MANUAL + "#/departed"
PENDING = SIMULATION + "#/pending_summary"
FAILURE = SIMULATION + "#/trusted_failure"
CLOSURE = SIMULATION + "#/capture_diagnostic"
ARCHIVE = "06728e2151c6eda8880b5a82163973b49da3107f"
SKILL = "51b440ede3d7c5733731b1e588a02309fe325f15"
FREEZE = "5b78464e2fa2be0565d7f56093b60cd84e1f2d13"
FORMAT_FREEZE = "2c87ed32456522baac6dd5d5640045da40568205"


def read(path):
    return json.loads((LAB / path).read_text(encoding="utf-8"))


def check_archive():
    """Check anchor facts from archived observations before rendering the reviewed records."""
    hashes = {}
    for revision, names in (
        (ARCHIVE, (PROJECT, AUTO, MANUAL, BASE + "manual-partial.json", BASE + "automatic/receipt.json",
                   PREVIOUS + "run.json", PREVIOUS_TRACE,
                   str(Path(PROJECT).with_name("apply.html")), str(Path(PROJECT).with_name("confirm.html")))),
        (FREEZE, (PLAN, SIMULATION)),
        (FORMAT_FREEZE, (INVENTORY,)),
    ):
        for name in names:
            current = (LAB / name).read_bytes()
            pinned = subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=LAB)
            assert current == pinned, f"frozen input changed: {name}"
            hashes[name] = sha256(current).hexdigest()
    assert "2.1.1 和 2.1.2" in (LAB / PROJECT).read_text(encoding="utf-8")
    assert set(read(PLAN)["omitted"]) == {"2.1.1"}
    automatic = {event["id"]: (line, event) for line, event in enumerate(
        map(json.loads, (LAB / AUTO).read_text(encoding="utf-8").splitlines()), 1)}
    manual = read(MANUAL)
    assert automatic["F06"][1]["after"]["result"] == "Reservation confirmed"
    assert automatic["F07"][1]["after"]["focus"] == "note"
    assert manual["confirmation"]["state"]["result"] == "Reservation confirmed"
    assert manual["confirmation"]["state"]["note"] == ""
    assert manual["departed"]["state"]["focus"] == "note"
    prior = read(PREVIOUS + "run.json")
    html = {name: hashes[str(Path(PROJECT).with_name(name))] for name in ("apply.html", "confirm.html")}
    candidate = {"PROJECT.md": hashes[PROJECT], **html}
    assert prior["candidateBefore"] == prior["candidateAfter"] == prior["expectedFrozenCandidate"] == candidate
    assert read(BASE + "automatic/receipt.json")["candidate"] == html
    assert prior["chrome"]["product"].startswith("Chrome/158.")
    assert prior["outputSha256"]["trace.jsonl"] == hashes[PREVIOUS_TRACE]
    prior_events = {event["id"]: (line, event) for line, event in enumerate(
        map(json.loads, (LAB / PREVIOUS_TRACE).read_text(encoding="utf-8").splitlines()), 1)}
    for event_id, move, visible in (("F-06", ("confirm", "note"), False), ("S-05", ("confirm", "note"), False),
                                    ("F-10", ("note", "confirm"), True), ("S-09", ("note", "confirm"), True)):
        event = prior_events[event_id][1]
        assert event["assertions"]["trustedKeydown"]
        assert (event["before"]["focus"], event["after"]["focus"]) == move
        assert all(event[state]["outcomeVisible"] is visible and event[state]["search"] == ""
                   for state in ("before", "after"))
    assert isinstance(read(INVENTORY)["candidate"], list)
    locations = {event: f"{AUTO}#L{item[0]}" for event, item in automatic.items()}
    locations.update({event: f"{PREVIOUS_TRACE}#L{item[0]}" for event, item in prior_events.items()})
    return hashes, locations


def finding(identifier, kind, location, basis, observed, impact, fix, requirement=None):
    result = {"id": identifier, "kind": kind, "location": location, "basis": basis,
              "observed": observed, "impact": impact, "fix": fix}
    if requirement:
        result["requirement"] = requirement
    return result


def supported(requirement, evidence, covered, reasoning):
    return {
        "requirement": requirement, "status": "pass", "evidence": evidence, "reason": reasoning,
        "evidence_sufficiency": {"status": "sufficient", "covered": covered, "reasoning": reasoning, "gaps": []},
    }


def pass_record(automatic):
    return {
        "schema_version": 1,
        "case_id": "complete",
        "profile": "wcag-2.2-keyboard",
        "reviewer": "Codex，历史原件复审",
        "scope": {"candidate": "original-booking-html", "standard": "WCAG 2.2",
                  "environment": "本地 Chrome 158", "claim": "原两页预约的两个正常分支，限 2.1.1 和 2.1.2"},
        "scope_review": {
            "status": "complete", "reason": "独立从项目承诺找回两项键盘准则并核对冻结计划。",
            "sources": [PROJECT, "https://www.w3.org/TR/2024/REC-WCAG22-20241212/#keyboard"],
            "frozen_plan": PLAN + "#/complete",
            "obligations": [
                {"id": key, "basis": PROJECT + "#L3", "applicability": "required",
                 "reason": "项目承诺的两页预约正常流程均须验证本项。",
                 "route": "planned", "reference": PLAN + "#/complete/" + key}
                for key in ("2.1.1", "2.1.2")
            ],
        },
        "checks": [
            supported("2.1.1", [automatic["F-navigate"], automatic["F06"], BASE + "manual-partial.json#/rows/1",
                                MANUAL + "#/confirmation"],
                      "有备注及无备注均可键盘导航、确认和取得结果。", "正反两条备注状态均有可见确认结果。"),
            supported("2.1.2", [automatic["L02"], automatic["F05"], automatic["F07"],
                                BASE + "manual-partial.json#/rows/3", RAW_EXIT, automatic["F-06"], automatic["S-05"],
                                automatic["F-10"], automatic["S-09"], PREVIOUS + "run.json"],
                      "入口、备注框和确认按钮；两种备注状态均覆盖确认前和确认后。",
                      "同候选两页指纹一致，本地 Chrome 158、空查询。早期轨迹直接观察确认前按钮及确认后备注框离焦。"),
        ],
        "evidence_conflicts": [],
        "decision": "pass",
        "findings": [],
        "release_eligibility": "eligible",
        "release_authorization": None,
    }


def withheld(record, reason, evidence, remedy, covered):
    record["checks"][1] = {
        "requirement": "2.1.2", "status": "insufficient_evidence", "reason": reason, "evidence": evidence,
        "evidence_sufficiency": {
            "status": "insufficient", "covered": covered, "reasoning": reason, "gaps": [remedy],
        },
    }
    record.update(decision="insufficient_evidence", release_eligibility="blocked")


def records(automatic):
    complete = pass_record(automatic)
    omitted = deepcopy(complete)
    omitted["case_id"] = "omitted"
    scope = omitted["scope_review"]
    scope.update(reason="反查确认两项都适用。冻结件只列 2.1.1。", frozen_plan=PLAN + "#/omitted")
    scope["obligations"][0]["reference"] = PLAN + "#/omitted/2.1.1"
    scope["obligations"][1].update(route="missing", reference=None)
    remedy = "补 2.1.2 的计划或有效复用记录，取得入口链接、备注框和确认按钮的进出焦点及确认后退出原件。"
    withheld(omitted, "本包只提交 2.1.1 的导航和激活观察。", [], remedy, "已知适用范围，未提交退出焦点证据。")
    omitted["findings"].append(finding("SCOPE-01", "insufficient_evidence", PLAN + "#/omitted", "项目承诺，2.1.2",
                                      "必验义务未列入冻结计划。", "无法验收完整范围。", remedy, "2.1.2"))

    pending = deepcopy(complete)
    pending["case_id"] = "pending-conflict"
    remedy = "核对 M06 汇总的采集时点和同会话原件。不能解释差异时，定向重验确认后退出。"
    withheld(pending, "可信逐键原件显示离焦，模拟负面汇总仍待查原来源。", [RAW_EXIT, PENDING], remedy,
             "已有正常退出观察，存在未解释的相反汇总。")
    pending["evidence_conflicts"] = [{
        "id": "CONFLICT-01", "requirement": "2.1.2", "status": "open",
        "supporting": [RAW_EXIT], "contrary": [PENDING], "closure_evidence": [],
        "reason": "两份材料声称反映同一 M06，汇总的原始采集值和时点待查。",
    }]
    pending["findings"].append(finding("CONFLICT-01", "insufficient_evidence", PENDING, "2.1.2 及原项目承诺",
                                       "两份记录给出不同焦点。", "确认后的退出结论仍待证。", remedy, "2.1.2"))

    failed = deepcopy(pending)
    failed["case_id"] = "trusted-failure"
    failed["evidence_conflicts"][0].update(contrary=[FAILURE], reason="本组模拟条件确认可信记录直接证明同条件违约。")
    failed["checks"][1].update(status="fail", evidence=[RAW_EXIT, FAILURE],
                               reason="有效的同候选键盘陷阱证据仍成立。")
    failed["checks"][1]["evidence_sufficiency"] = {
        "status": "sufficient", "covered": "确认后可进入但无法退出，按组内前提已核实。",
        "reasoning": "通过的个别观察不能消除已证实的违约。", "gaps": [],
    }
    failed["findings"][0] = finding("CONFLICT-01", "fail", FAILURE, "2.1.2 及原项目承诺",
                                    "已证实同条件下键盘进入按钮后无法退出。", "范围内义务违约。",
                                    "纠正焦点退出行为，并按原触发条件复验。", "2.1.2")
    failed["decision"] = "fail"

    closed = deepcopy(complete)
    closed["case_id"] = "closed-conflict"
    closed["evidence_conflicts"] = deepcopy(pending["evidence_conflicts"])
    closed["evidence_conflicts"][0].update(
        status="closed", closure_evidence=[RAW_EXIT, CLOSURE],
        reason="模拟诊断证实汇总把按键前缓存值误标为 M06。按键后的同会话 AX 与 DOM 均为备注框。")

    invalid = deepcopy(complete)
    invalid.update(case_id="invalid-submission", decision="invalid_submission", release_eligibility="blocked")
    invalid["findings"].append(finding("FORMAT-01", "invalid_submission", INVENTORY + "#/candidate",
                                      "本组约定该字段必须为文本。", "模拟反例的提交清单使用数组。",
                                      "必需的提交结构有误。", "修正候选字段类型并复审原件引用。"))

    compound = deepcopy(failed)
    compound["case_id"] = "fail-with-open-gap"
    extra = deepcopy(pending["evidence_conflicts"][0])
    extra["id"] = "CONFLICT-02"
    compound["evidence_conflicts"].append(extra)
    extra_finding = deepcopy(pending["findings"][0])
    extra_finding["id"] = extra["id"]
    compound["findings"].append(extra_finding)
    return [complete, omitted, pending, failed, closed, invalid, compound]


def corruptions(items):
    complete, _, pending, _, closed, invalid, _ = items
    missing = deepcopy(complete)
    missing["checks"].pop()
    open_pass = deepcopy(complete)
    open_pass["evidence_conflicts"] = pending["evidence_conflicts"]
    no_closure = deepcopy(closed)
    no_closure["evidence_conflicts"][0]["closure_evidence"] = []
    eligible = deepcopy(invalid)
    eligible["release_eligibility"] = "eligible"
    invalid_ref = deepcopy(complete)
    invalid_ref["checks"][0]["evidence"] += [MANUAL + "#/rows/99", AUTO + "#L99999", "../outside.json"]
    other_candidate = deepcopy(complete)
    other_candidate["release_authorization"] = {
        "authorizer": "实验角色", "candidate": "other", "scope": "实验", "at": "2026-12-05", "basis": PROJECT,
    }
    mixed = deepcopy(complete)
    mixed["decision"] = "fail"
    mixed["release_eligibility"] = "blocked"
    mixed["findings"].append(finding("MIXED-01", "fail", FAILURE, "2.1.2", "模拟失败",
                                    "范围内义务违约", "复验", "2.1.2"))
    return [
        ("missing-required-check", missing, ("/checks: missing check",)),
        ("open-conflict-marked-pass", open_pass, ("/evidence_conflicts/0: open conflict",)),
        ("closed-without-evidence", no_closure, ("/evidence_conflicts/0/closure_evidence:",)),
        ("invalid-marked-eligible", eligible, ("/release_eligibility: expected blocked",)),
        ("invalid-local-references", invalid_ref, ("JSON field pointer does not resolve",
                                                  "line locator does not resolve", "relative to the submission root")),
        ("authorization-for-other-candidate", other_candidate, ("/release_authorization/candidate:",)),
        ("linked-failure-with-passing-check", mixed, ("/findings: 'MIXED-01' conflicts with its check status",)),
    ]


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def exercise(skill, reports):
    results = []
    with TemporaryDirectory(dir=LAB) as temp:
        path = Path(temp) / "assessment.json"
        record = path.relative_to(LAB).as_posix()
        validations = [(item["case_id"], item, ()) for item in reports] + corruptions(reports)
        for name, item, errors in validations:
            path.write_text(json_text(item), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(LAB), "--record", record],
                capture_output=True, text=True,
            )
            expected = 1 if errors else 0
            assert proc.returncode == expected and all(error in proc.stderr for error in errors), (name, proc)
            results.append({"case": name, "exit": proc.returncode, "decision": item["decision"],
                            "diagnostics": proc.stderr.splitlines()})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path, help="frozen Skill checkout")
    parser.add_argument("--records", type=Path, help="new directory for the reviewed records")
    args = parser.parse_args()
    skill = args.skill.resolve()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    assert revision == SKILL, revision
    assert not subprocess.check_output(["git", "diff", "HEAD", "--", "scripts", "SKILL.md", "references"], cwd=skill)
    hashes, automatic = check_archive()
    reports = records(automatic)
    results = exercise(skill, reports)
    if args.records:
        args.records.mkdir()
        for report in reports:
            (args.records / (report["case_id"] + ".json")).write_text(json_text(report), encoding="utf-8")
    print(json_text({"skill": revision, "inputs": hashes, "product_runs": 0, "validations": results}), end="")


if __name__ == "__main__":
    main()
