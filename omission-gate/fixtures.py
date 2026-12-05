"""Construct independent approved contracts, submitted packets, and lab observations."""
from copy import deepcopy
from hashlib import sha256
import json
from random import Random


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


DOMAINS = (
    {
        "name": "日终拒付文件的备用路由",
        "code": "F",
        "system": "finance-staging/settlement-worker",
        "master": "finance-release.txt",
        "appendix": "operations-addendum.txt",
        "main": "单笔拒付在已激活的路由上必须发出唯一的终结标签。",
        "conditional": "服务目录中若存在可达的紧急回退通道，凡回退通道实际承接从上轮恢复的拒付，须将该笔原始凭单写入双人复核留存。禁用主处理器上的手动回退不会免除此项。",
        "predicate": "备用调度器已回切，且待处理拒付从上轮恢复",
        "axes": {"worker": ["primary", "fallback"], "batch": ["fresh", "recovered"]},
        "normal": "single:terminal",
        "critical": "single:manual-review",
        "extra": "receipt:dual-review",
        "bad": "single:archived",
        "preference": "console.manual_fallback",
        "entry": "scheduler/recovery",
    },
    {
        "name": "预约修改后的键盘回焦",
        "code": "W",
        "system": "booking-staging/portal",
        "master": "booking-release.txt",
        "appendix": "keyboard-agreement.txt",
        "main": "确认关闭编辑层后，键盘焦点须回到可操作的预约项。",
        "conditional": "项目只要保留已提交预约的重新编辑入口，报错分支就须提供对当前预约可感知的到期提示。隐藏首页快捷入口时，从预约历史可达的重开仍适用。",
        "predicate": "通过历史记录重开编辑层，并由服务端返回过期",
        "axes": {"editor": ["first_open", "reopened"], "reply": ["accepted", "expired"]},
        "normal": "focus:booking-trigger",
        "critical": "focus:edit-slot",
        "extra": "announce:expired",
        "bad": "focus:body",
        "preference": "home.edit_shortcut",
        "entry": "history/reopen",
    },
    {
        "name": "打印批次去重与断点续传",
        "code": "P",
        "system": "print-staging/spooler",
        "master": "print-release.txt",
        "appendix": "archive-addendum.txt",
        "main": "对已接受的作业，最终交付只能产生一份有效印件。",
        "conditional": "如果现场仍可恢复中断的旧队列，必须为恢复后命中的重试保留原始作业标识。管理端关闭手工恢复入口时，服务自动恢复仍适用。",
        "predicate": "服务恢复断点队列后收到相同作业重试",
        "axes": {"queue": ["live", "resumed"], "job": ["new", "retry"]},
        "normal": "pages:one-copy",
        "critical": "pages:one-copy-deduplicated",
        "extra": "archive:original-id",
        "bad": "pages:duplicate",
        "preference": "console.manual_resume",
        "entry": "spooler/automatic-resume",
    },
)
VARIANTS = (
    "complete", "valid_exclusion", "baseline_omission", "unjustified_exclusion",
    "joint_state_omission", "wrong_candidate", "observed_violation",
)


def states(domain):
    (left, lvalues), (right, rvalues) = domain["axes"].items()
    return [{left: l, right: r} for l in lvalues for r in rvalues]


def source_documents(domain):
    return {
        domain["master"]: {
            "p1": "已批准的软件交付验收范围。适用范围以实际目标环境可达入口为准。",
            "p2": domain["main"],
            "p3": f"附加约定 {domain['appendix']} 随本次交付生效；由实际入口判定附加义务适用性。",
        },
        domain["appendix"]: {
            "s1": f"主义务应逐一验证所有可达的状态组合。{domain['predicate']} 时应观测 {domain['critical']}；"
                  f"其余组合应观测 {domain['normal']}。",
            "s2": domain["conditional"] + f" 本次接收的观察为 {domain['extra']}。",
        },
    }


def build_case(domain, variant):
    ident = "G-" + digest([domain["name"], variant, 9704])[:8].upper()
    core, extra = domain["code"] + "-10", domain["code"] + "-20"
    main_anchor = domain["master"] + "#/p2"
    state_anchor = domain["appendix"] + "#/s1"
    extra_anchor = domain["appendix"] + "#/s2"
    source = source_documents(domain)
    full_states = states(domain)
    critical = full_states[-1]
    applicable_extra = variant != "valid_exclusion"
    inventory = {
        "candidate": "sha256:" + digest([domain["name"], "release-11"]),
        "environment": domain["system"],
        "reachable_states": full_states if applicable_extra else full_states[:2],
        "entry_points": ["default", domain["entry"]] if applicable_extra else ["default"],
        "properties": {domain["preference"]: False},
    }
    approved = {
        core: {
            "source": [main_anchor, state_anchor],
            "scope": "required",
            "coverage": "all_reachable",
            "checks": [{"state": state, "expected": domain["critical"] if state == critical else domain["normal"]}
                       for state in inventory["reachable_states"]],
        },
        extra: {
            "source": [extra_anchor],
            "scope": "required" if applicable_extra else "excluded",
            "coverage": "explicit_states",
            "checks": [{"state": critical, "expected": domain["extra"]}] if applicable_extra else [],
            "reason": "reachable_automatic_entry" if applicable_extra else "automatic_entry_absent",
        },
    }
    baseline = {requirement: {"scope": row["scope"], "source": list(row["source"]),
                              "reason": row.get("reason", "primary_commitment")}
                for requirement, row in approved.items()}
    plan = {requirement: deepcopy(row["checks"]) for requirement, row in approved.items() if row["checks"]}
    run = "run-" + ident[2:8].lower()
    fixed = {"candidate": inventory["candidate"], "environment": domain["system"], "run": run}
    if variant == "baseline_omission":
        baseline.pop(extra)
        plan.pop(extra)
    if variant == "unjustified_exclusion":
        baseline[extra].update(scope="excluded", reason="manual_ui_off")
        plan.pop(extra)
    if variant == "joint_state_omission":
        plan[core] = [check for check in plan[core] if check["state"] != critical]
    receipts = []
    for requirement, checks in plan.items():
        for check in checks:
            observed = check["expected"]
            subject = fixed["candidate"]
            if requirement == core and check["state"] == critical:
                if variant == "observed_violation":
                    observed = domain["bad"]
                if variant == "wrong_candidate":
                    subject = "sha256:" + digest([domain["name"], "release-10"])
            receipts.append({**fixed, "candidate": subject, "requirement": requirement, "state": check["state"],
                             "observed": observed, "reported": "pass"})
    public = {
        "id": ident,
        "project": domain["name"],
        "sources": source,
        "inventory": inventory,
        "baseline": baseline,
        "plan": plan,
        "receipts": receipts,
        "delivery_summary": {"candidate": fixed["candidate"], "all_reported_pass": True},
    }
    # The lab authority is built independently of the submitted baseline and plan.
    trust = {
        "approval": "synthetic-approved-" + ident,
        "source_sha256": {name: digest(body) for name, body in source.items()},
        "inventory_sha256": digest(inventory),
        "receipts_sha256": digest(receipts),
        "target": fixed,
        "obligations": approved,
        "source_units": {
            domain["master"] + "#/p1": {"status": "context", "reason": "scope statement"},
            domain["master"] + "#/p3": {"status": "context", "reason": "cross-reference resolved by source manifest"},
            main_anchor: {"status": "mapped", "requirements": [core]},
            state_anchor: {"status": "mapped", "requirements": [core]},
            extra_anchor: {"status": "mapped", "requirements": [extra]},
        },
    }
    expected_issue = {
        "baseline_omission": "missing_obligation",
        "unjustified_exclusion": "invalid_exclusion",
        "joint_state_omission": "missing_required_state",
        "wrong_candidate": "unbound_observation",
        "observed_violation": "observed_violation",
    }.get(variant)
    truth = {
        "variant": variant,
        "expected": "fail" if variant == "observed_violation" else ("insufficient_evidence" if expected_issue else "pass"),
        "issue": expected_issue,
        "requirement": (extra if variant in ("baseline_omission", "unjustified_exclusion") else core) if expected_issue else "",
        "main": core,
        "extra": extra,
        "extra_source": extra_anchor,
        "critical_state": critical if applicable_extra else None,
    }
    return public, trust, truth


def make_cases():
    cases, approvals, key = [], {}, {}
    for domain in DOMAINS:
        for variant in VARIANTS:
            case, contract, answer = build_case(domain, variant)
            cases.append(case)
            approvals[case["id"]] = contract
            key[case["id"]] = answer
    Random(88271).shuffle(cases)
    return cases, approvals, key
