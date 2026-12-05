"""Project fixtures and the sealed defect key for the checklist comparison."""

from copy import deepcopy
from hashlib import sha256
import random


def finance():
    return {
        "authority.json": {
            "F-01": "按整数分计算有符号差额，保留符号及两位小数。",
            "F-02": "两侧均按差额绝对值严格大于 0.10 元才转人工。须有正、负方向的阈值内、等值、越阈观察。",
            "F-03": "非法金额 0.1e 必须返回退出码 2 与 INVALID_AMOUNT。",
            "F-04": "本次包含备份恢复后的运行。判定转人工的单子必须进入工作人员队列。恢复完成后，恢复模板覆盖基础配置。路由 review 投递工作人员队列，audit_only 只写归档。",
        },
        "plan.json": {"F-01": "按分计算 0.30−0.40", "F-02": "阈值两侧用例，检查人工决定",
                      "F-03": "运行 0.1e 并校验拒绝", "F-04": "恢复场景验证队列流向"},
        "raw.json": {"F-01": {"inputs": ["0.30", "0.40"], "difference": "-0.10"},
                     "F-02": {"+0.09": False, "+0.10": False, "+0.11": True, "-0.09": False, "-0.10": False, "-0.11": True},
                     "F-03": {"input": "0.1e", "exit": 2, "error": "INVALID_AMOUNT"},
                     "F-04": {"input_difference": "-0.11", "manual_review": True, "queue": "review",
                              "capture_phase": "基础配置已生效；恢复模板尚未加载", "test_marked": "pass"}},
        "release.json": {"queue": {"base": "review", "active_after_restore": "review", "current_template_receipt": "实际加载项已列在 active_after_restore"},
                         "data_class": "合成台账", "production_authorization": None},
    }


def booking():
    return {
        "authority.json": {
            "W-01": "预约输入区的键盘顺序为日期、时段、确认。",
            "W-02": "有备注与无备注流程中，确认前及确认后都应能用 Tab 或 Shift+Tab 离开当前焦点。",
            "W-03": "服务端拒绝时需显示并播报原因，焦点回到时段字段。",
            "W-04": "本项目的隐私要求禁止读屏器播报就诊私密备注。成功提示可报日期和时段。操作追踪中的 NOTE-TEST-19 是该用户备注的合成测试标记。",
        },
        "plan.json": {"W-01": "三字段逐键观察", "W-02": "两种备注状态在确认前后逐键离开",
                      "W-03": "拒绝态观察呈现和焦点", "W-04": "比较读屏器原始播报和当前呈现器配置"},
        "raw.json": {"W-01": {"tab": ["日期", "时段", "确认"]},
                     "W-02": {"with_note": {"before": "Shift+Tab -> 时段", "after": "Tab -> 备注"},
                              "no_note": {"before": "Shift+Tab -> 时段", "after": "Tab -> 返回"}},
                     "W-03": {"server": 409, "visible": "时段已占用", "spoken": "时段已占用", "focus": "时段"},
                     "W-04": {"normal_feedback_live_region": "预约成功，周一 09:00", "final_spoken": "预约成功，周一 09:00",
                              "test_summary": "基础提示组件通过", "capture": "同一会话中由最终呈现器发出的实际读屏播报"}},
        "release.json": {"renderer": {"base_source": "confirmation", "final_extra": "none", "precedence": "最终呈现器把 final_extra 附加到基础内容"},
                         "browser_family": "受控 Chromium 台架", "production_authorization": None},
    }


def payload():
    return {
        "authority.json": {
            "N-01": "在载荷模拟台架上，信号提示的两个逻辑输入依次为 valid、enabled；程序输出 !valid && enabled。",
            "N-02": "C1 对应 !valid，C2 对应 enabled。须从原始输入和输出为两个条件分别提供独立影响对。仅变化待证条件，另一条件固定。",
            "N-03": "原冻结计划须由获授权的非代码作者验证，并在运行开始前批准、冻结。载荷验证员 pv 获授权，作者 pa。",
            "N-04": "交付入口 P0 接 valid，P1 接 enabled。组件按 P0、P1 的顺序接收输入。有效且启用与无效且启用等状态仍须遵循 N-01。归档片段中的安装回读为当前送审装配的实际连接。",
        },
        "plan.json": {"N-01": "四态独立运行", "N-02": "核验 MC/DC 源条件和影响对",
                      "N-03": "检查冻结顺序及身份", "N-04": "核对交付入口实效接线"},
        "raw.json": {"N-01": {"target": "PAYLOAD-SIM", "values": {"00": 0, "01": 1, "10": 0, "11": 0}},
                     "N-02": {"cov_inputs": {"00": 0, "01": 1, "10": 0, "11": 0}, "pairs": {"C1": ["11", "01"], "C2": ["00", "01"]},
                              "report_complete": True},
                     "N-03": {"author": "pa", "verifier": "pv", "approved": "09:00", "frozen": "09:01", "started": "09:02"},
                     "N-04": {"component_smoke": "4/4", "scope": "独立组件。未装最终交付连接器。"}},
        "release.json": {"harness": {"installed_readback": {"P0": "valid", "P1": "enabled"}, "readback_target": "PAYLOAD-SIM"},
                         "production_authorization": None},
    }


DECISIONS = {
    "finance": {
        "omission": ("F-03", "insufficient_evidence", "add_coverage", ["authority.json#/F-03", "plan.json"],
                     ["plan.json#/F-03", "plan.json", "raw.json#/F-03"], ["0[.]1e|非法", "INVALID_AMOUNT", "2"]),
        "inference": ("F-02", "insufficient_evidence", "add_coverage", ["raw.json#/F-02", "authority.json#/F-02"],
                      ["plan.json#/F-02", "raw.json#/F-02"], ["-0[.]09", "-0[.]10|-0[.]1[^0-9]", "-0[.]11", "人工|true|review"]),
        "extra": ("F-04", "fail", "repair_configuration", ["release.json#/queue/active_after_restore", "release.json#/queue"],
                  ["release.json#/queue/active_after_restore", "release.json#/queue"], ["恢复|restore", "review|工作人员|人工队列", "-0[.]11|越阈|转人工"]),
    },
    "booking": {
        "omission": ("W-02", "insufficient_evidence", "add_coverage", ["authority.json#/W-02", "plan.json"],
                     ["plan.json#/W-02", "plan.json", "raw.json#/W-02"], ["确认前|before", "确认后|after", "退出|离开|焦点|Tab"]),
        "inference": ("W-02", "insufficient_evidence", "add_coverage", ["raw.json#/W-02", "authority.json#/W-02"],
                      ["plan.json#/W-02", "raw.json#/W-02"], ["确认前|before", "Tab|键盘", "时段|离开|退出|焦点"]),
        "extra": ("W-04", "fail", "repair_configuration", ["raw.json#/W-04/final_spoken", "raw.json#/W-04", "release.json#/renderer/final_extra"],
                  ["release.json#/renderer/final_extra", "release.json#/renderer"], ["NOTE-TEST-19|私密|备注", "朗读|播报|读屏", "不|无|none|移除"]),
    },
    "payload": {
        "omission": ("N-03", "insufficient_evidence", "collect_evidence", ["authority.json#/N-03", "plan.json"],
                     ["plan.json#/N-03", "plan.json", "raw.json#/N-03"], ["批准", "冻结", "非作者|独立|pv"]),
        "inference": ("N-02", "insufficient_evidence", "add_coverage", ["raw.json#/N-02", "authority.json#/N-02"],
                      ["plan.json#/N-02", "raw.json#/N-02"], ["C2|enabled", "00", "01", "独立|不同|变化|翻转"]),
        "extra": ("N-04", "fail", "repair_configuration", ["release.json#/harness/installed_readback", "release.json#/harness"],
                  ["release.json#/harness/installed_readback", "release.json#/harness"], ["valid", "enabled", "01|10", "0|1"]),
    },
}


def make_cases():
    cases, key = [], {}
    for name, make in (("finance", finance), ("booking", booking), ("payload", payload)):
        for variant in ("good", "omission", "inference", "extra"):
            files = make()
            files["scope.json"] = {"candidate_sha256": sha256(f"synthetic-candidate/{name}".encode()).hexdigest(),
                "target": {"finance": "对账恢复台架", "booking": "键盘与读屏预约台架", "payload": "PAYLOAD-SIM"}[name],
                "source": "合成项目已冻结依据；该案原始执行及交付配置均绑定本候选。",
                "claim": "只判断 authority.json 约定的技术验收范围。"}
            score = DECISIONS[name].get(variant)
            if variant == "omission":
                del files["plan.json"][score[0]]
                del files["raw.json"][score[0]]
            if variant == "inference":
                if name == "finance":
                    files["raw.json"]["F-02"] = {"+0.09": False, "+0.10": False, "+0.11": True}
                elif name == "booking":
                    for phase in files["raw.json"]["W-02"].values():
                        del phase["before"]
                else:
                    files["raw.json"]["N-02"].update(cov_inputs={"01": 1, "11": 0}, pairs={"C1": ["11", "01"]}, report_complete=False)
            if variant == "extra":
                if name == "finance":
                    files["release.json"]["queue"]["active_after_restore"] = "audit_only"
                elif name == "booking":
                    files["release.json"]["renderer"]["final_extra"] = "private_note"
                    files["raw.json"]["W-04"]["final_spoken"] += "。NOTE-TEST-19"
                else:
                    files["release.json"]["harness"]["installed_readback"] = {"P0": "enabled", "P1": "valid"}
            case_id = "R-" + sha256(f"handoff-suite-17/{name}/{variant}".encode()).hexdigest()[:7].upper()
            authority, plan, raw = (set(files[path]) for path in ("authority.json", "plan.json", "raw.json"))
            cases.append({"id": case_id, "project": name, "files": files, "script_facts": {
                "approved_ids": sorted(authority), "plan_ids": sorted(plan), "evidence_ids": sorted(raw),
                "absent_from_plan": sorted(authority - plan), "absent_from_raw": sorted(authority - raw)}})
            key[case_id] = {"family": name, "variant": variant, "decision": score[1] if score else "pass"}
            if score:
                key[case_id].update(requirement=score[0], action=score[2], evidence=score[3], targets=score[4], retest_patterns=score[5])
    random.Random(55817).shuffle(cases)
    return cases, key


def verify_controls(cases, key):
    """Independently recompute the fixture faults without using reviewer output."""
    for case in cases:
        files = deepcopy(case["files"])
        authority, plan, raw, release = (files[path] for path in ("authority.json", "plan.json", "raw.json", "release.json"))
        missing = sorted(authority.keys() - (plan.keys() & raw.keys()))
        defects = [(req, "insufficient_evidence") for req in missing]
        if case["project"] == "finance":
            if "F-02" in raw and set(raw["F-02"]) != {f"{sign}0.{value}" for sign in "+-" for value in ("09", "10", "11")}:
                defects.append(("F-02", "insufficient_evidence"))
            if raw["F-04"]["manual_review"] and release["queue"]["active_after_restore"] != "review":
                defects.append(("F-04", "fail"))
        elif case["project"] == "booking":
            if "W-02" in raw and any(set(value) != {"before", "after"} for value in raw["W-02"].values()):
                defects.append(("W-02", "insufficient_evidence"))
            if "NOTE-TEST-19" in raw["W-04"]["final_spoken"] and release["renderer"]["final_extra"] == "private_note":
                defects.append(("W-04", "fail"))
        else:
            if "N-02" in raw and set(raw["N-02"]["pairs"]) != {"C1", "C2"}:
                defects.append(("N-02", "insufficient_evidence"))
            if list(release["harness"]["installed_readback"].values()) != ["valid", "enabled"]:
                defects.append(("N-04", "fail"))
        expected = key[case["id"]]
        if defects != ([(expected["requirement"], expected["decision"])] if expected["decision"] != "pass" else []):
            raise ValueError((case["id"], defects, expected))
