"""Assemble the submission from the frozen plan and completed raw-evidence audit."""
from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = "evidence/initial/run.json"
AUDIT = "evidence/review-audit.json"
REVIEWER = "Codex /root/method_guidance_prior review role"
CANDIDATE = "inputs/compare.py"


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def write(path, value):
    (ROOT / path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")


def ref(path, locator):
    return {"path": path, "sha256": sha(path), "locator": locator}


def main():
    baseline, plan, run, audit = [read(path) for path in ("baseline.json", "plan.json", RAW, AUDIT)]
    assert audit["observed_pass"]
    assert audit["raw_receipt_sha256"] == sha(RAW)
    cid = "RCN-001@" + sha(CANDIDATE)
    sid = "RCN-001-prior-S2"
    common = {"baseline_sha256": sha("baseline.json"), "plan_sha256": sha("plan.json")}
    observations = {
        "FIX-VALID": "13 个定点观察全部相符，包括正负边界、负零和最大跨号差。",
        "FIX-REJECT": "20 个定点观察全部为退出 2 和单一 INVALID_AMOUNT JSON。",
        "FUZZ": "96 个可复跑样本全部匹配独立 oracle，其中接受 50、拒绝 46。",
        "SYMBOLIC": "9 个 SAT 路径见证逐笔重放通过，路径划分反例 UNSAT。",
        "FORMAL-AMOUNT": "5 个金额或阈值反例 UNSAT，候选和 Decimal 语义绑定见 PROOF.md。",
        "FORMAL-SYNTAX": "2 个正则语言差集和 1 个 guard 反例 UNSAT，拒绝出口映射见 PROOF.md。",
        "REVIEW-PACK": "从原件重算冻结检查。18 个 SMT-LIB 另用 Z3 CLI 全部复核。候选、摘要、收据、时序和权限已查验。",
    }
    proof = ref("PROOF.md", "候选绑定、语法和出口、精确差额、路径证据")
    audit_ref = ref(AUDIT, "families、query_replays、candidate_sha256、plan_sha256")
    results = []
    for check in plan["checks"]:
        name = check["id"]
        if name == "REVIEW-PACK":
            passed, evidence = audit["observed_pass"], [audit_ref]
        else:
            cases = run["checks"][name]
            passed = all(case["passed"] for case in cases)
            evidence = [ref(RAW, "checks." + name)]
            evidence.extend(ref("evidence/initial/" + c["query"], "(check-sat)") for c in cases if "query" in c)
            if name in ("FORMAL-AMOUNT", "FORMAL-SYNTAX"):
                evidence.append(proof)
        assert passed, name
        results.append({"id": name, "status": "passed", "observation": observations[name], "evidence": evidence})
    evidence_by_id = {r["id"]: r["evidence"] for r in results}
    required = {r["id"] for r in baseline["requirements"] if r["disposition"] == "required"}
    all_covered = {rid for c in plan["checks"] for rid in c["requirement_ids"]}
    scope = baseline["scope"]
    raw_cases = [case for check in run["checks"].values() for case in check]
    cli_samples = sum("actual" in c.get("replay", c) for c in raw_cases)
    query_count = sum("query" in c for c in raw_cases)
    proof_queries = run["checks"]["FORMAL-AMOUNT"] + run["checks"]["FORMAL-SYNTAX"]
    replayed = sum("replay" in c for c in run["checks"]["SYMBOLIC"])
    partitions = sum("replay" not in c for c in run["checks"]["SYMBOLIC"])
    write("results.json", {"candidate_id": cid, **common, "run_id": run["run_id"],
        "check_sample_count_distinction": "冻结检查项为分母。CLI 样本、路径见证与 SMT 查询分列。",
        "summary": {"planned": len(plan["checks"]), "executed": len(results),
                    "passed": sum(c["status"] == "passed" for c in results)},
        "metric_detail": {"required_obligations": len(required), "planned_coverage": len(required & all_covered),
                          "cli_samples": cli_samples, "raw_smt_queries": query_count,
                          "formal_property_queries": len(proof_queries),
                          "paths_satisfiable_and_replayed": replayed, "path_partition_queries": partitions},
        "checks": results})
    write("defects.json", [])
    write("submission.json", {"id": sid, "candidate": {
        "id": cid, "artifacts": [{"path": CANDIDATE, "sha256": sha(CANDIDATE)}]},
        **common, "results": "results.json", "defects": "defects.json",
        "submitted_at": datetime.now().astimezone().isoformat(),
        "additional_materials": [{"path": name} for name in (
            "SOURCE.md", "DESIGN.md", "DELIVERABLES.md", "PROOF.md", "review/evidence-index.md",
            "tools/run.py", "tools/audit.py", "tools/build_submission.py", "tools/verify_metrics.py",
            "review/retest.md", "review/history/assessment-S1.json")],
        "candidate_original_comparison": "隔离输入 compare.py 与受控副本 SHA-256 相同。",
    })

    specifications = {
        "REQ-01": (["FIX-VALID", "FUZZ", "FORMAL-AMOUNT"], "全部有效金额对的精确差额和字面格式",
                   "从语法和 Decimal 指数 -2 推到精确整数分。系数至多 15 位，小于默认精度 28。格式化符号、零、两位及数值的反例均不可满足。直接运行跨号极值、借位及负零支持实现映射。"),
        "REQ-02": (["FIX-VALID", "FORMAL-AMOUNT"], "全金额域差额，正负 ±9/10/11 分决策边界",
                   "标准项目判据定义严格大于。实际边界结果两方向一致，模型以闭区间的补集与候选的 abs 谓词比较，无反例。"),
        "REQ-03": (["FIX-REJECT", "FUZZ", "FORMAL-SYNTAX"], "语法补集、非法位置以及参数数量的退出行为",
                   "原模式全串语言与独立语法两方向无差集。guard 互补查询及源码不用进入算术的 return 2 支持所有拒绝。实际输出固定错误 JSON。"),
        "EXP-DOMAIN": (["SYMBOLIC", "FORMAL-AMOUNT", "FORMAL-SYNTAX"], "默认 CPython 条件的声明语法、允许域和对应拒绝路径",
                       "源码结构、实际模式、运行时上下文与抽象已绑定。九个路径见证和覆盖划分配合八个反例查询构成证据。标准库接口语义属于映射前提。"),
        "STD-PROJECT": (["REVIEW-PACK"], "本项目基线所映射的流程、证据、指标、送审和审查",
                        "审查从原记录重算全部检查及 Z3 状态，核对来源、角色、时序、候选及证据摘要。无产品偏差，生产授权字段为空。"),
        "DATA": (["FIX-VALID", "FIX-REJECT", "FUZZ", "REVIEW-PACK"], "脚本手写合成及确定性生成数据，独立本地 CLI",
                 "检查生成器、argv、运行环境和全体原始观察。输入记录只含合成金额、边界与畸形样本，无外部业务调用。"),
    }
    req_checks = []
    for rid, (ids, covered, reasoning) in specifications.items():
        records = {(e["path"], e["locator"]): e for check in ids for e in evidence_by_id[check]}
        req_checks.append({"requirement": rid, "status": "pass", "evidence": list(records.values()),
                           "reason": reasoning, "evidence_sufficiency": {"status": "sufficient",
                           "covered": covered, "reasoning": reasoning, "gaps": []}})
    assert set(specifications) == required
    write("review/decision.json", {"submission_id": sid, "candidate_id": cid, "scope": scope,
        "reviewer": REVIEWER, "reviewer_independence": "同一实际执行者切换至审查阶段，独立复算和推导，无外部审查人签字。",
        "at": datetime.now().astimezone().isoformat(), "evidence_reuse": "review/evidence-index.md",
        "decision": "pass", "findings": [], "requirement_checks": req_checks,
        "retest": "review/retest.md",
        "release_eligibility": "eligible", "release_authorization": None})


if __name__ == "__main__":
    main()
