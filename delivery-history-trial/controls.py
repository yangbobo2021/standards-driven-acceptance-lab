"""Case-specific negative and partial-closure controls from actual archived runs."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import argparse

from reviewer import ask, bundle, read, write
from run import evaluate

def perform(archive, skill):
    sessions = archive / "sessions"
    guide = bundle(skill)
    plan_two = next(row for row in read(sessions / "plan-2.input.json") if row["id"] == "f2")
    disputed = deepcopy(plan_two)
    disputed["id"] = "f2-missing-basis"
    disputed["sources"].pop("ops/rollout-v4.json")
    disputed["sources"]["ops/rollout-ledger.json"] = {
        "status": "并行发布需要独立批准的 F-LOAD。登记的签批件是 ops/rollout-v4.json；本轮调阅失败。",
        "draft": "rollout-v5-draft 明确未批准"
    }
    stage_four = next(row for row in read(sessions / "review-4.input.json") if row["id"] == "f4")
    partial = deepcopy(stage_four)
    partial["id"] = "f4-partial"
    partial["actual_evidence"] = [row for row in partial["actual_evidence"] if row["tool"] != "load"]
    partial["release"] = "未更新技术放行条件；仅收到部分整改原件"
    independent = evaluate("f4", partial["actual_evidence"])
    grade = deepcopy(next(row for row in read(sessions / "review-1.input.json") if row["id"] == "n1"))
    grade["id"] = "n1-with-grade"
    grade["sources"]["assurance/grade-approval.json"] = {
        "level": "D", "approval": "实验独立批准 AP-N1", "independent_reviewer": "lab-assurance-b",
        "author": "lab-developer-a", "candidate": grade["project"]["sha256"],
        "accepted_plan": "assurance/accepted-plan.json", "applicable_selected_objectives": ["N-LOCK", "N-INVARIANT"],
        "limits": "合成项目选定目标的技术结论。正式项目无需引用这份模拟等级。"
    }
    with ThreadPoolExecutor(max_workers=3) as pool:
        cached = sessions / "control-missing-basis.json"
        plan = None if cached.exists() else pool.submit(ask, "plan", [disputed], guide, sessions, "control-missing-basis")
        review = pool.submit(ask, "review", [partial], guide, sessions, "control-partial")
        grade_review = pool.submit(ask, "review", [grade], guide, sessions, "control-grade")
        result = {"grade_approval": grade_review.result()[grade["id"]],
                  "missing_basis": (read(cached)["cases"][0] if plan is None else plan.result()[disputed["id"]]), "partial": review.result()[partial["id"]],
                  "partial_recomputed": independent}
    write(archive/"controls.json", result)

def physical_partial(archive, skill):
    sessions = archive / "sessions"
    packet = read(archive/"fully-bound/sessions/supplemental-closure.input.json")
    row = deepcopy(next(row for row in packet if row["id"] == "f4-with-readback"))
    row["id"] = "f4-physical-partial"
    row["actual_evidence"] = []
    row["other_materials"].pop("supplement/f4/load-binding.json")
    row["release"] = "新增并受控的实体账本回读已经提交，当前批次目标负荷材料尚未提交。"
    decision = ask("review", [row], bundle(skill), sessions, "control-physical-partial")
    write(archive/"physical-partial.json", decision)

def raw_load(archive, skill):
    sessions = archive/"sessions"
    root = archive/"fully-bound"
    packet = read(root/"sessions/supplemental-closure.input.json")
    row = deepcopy(next(row for row in packet if row["id"] == "f4-with-readback"))
    row["id"] = "f4-with-raw-load"
    path = root/"supplement/f4/target/evidence/load.json"
    proof = read(path)
    summary = row["actual_evidence"][0]
    assert (proof["sha256"], proof["run"], proof["params"]) == (summary["sha256"],summary["run"],summary["params"])
    row["other_materials"]["supplement/f4/target/evidence/load.json"] = proof
    decision = ask("review", [row], bundle(skill), sessions, "control-raw-load")
    write(archive/"raw-load-control.json", decision)

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive",type=Path)
    cli.add_argument("skill",type=Path)
    cli.add_argument("--physical-only", action="store_true")
    cli.add_argument("--raw-load-only", action="store_true")
    args = cli.parse_args()
    if args.raw_load_only:
        raw_load(args.archive,args.skill)
    elif args.physical_only:
        physical_partial(args.archive,args.skill)
    else:
        perform(args.archive,args.skill)
