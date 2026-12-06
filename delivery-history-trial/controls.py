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
    with ThreadPoolExecutor(max_workers=2) as pool:
        plan = pool.submit(ask, "plan", [disputed], guide, sessions, "control-missing-basis")
        review = pool.submit(ask, "review", [partial], guide, sessions, "control-partial")
        result = {"missing_basis": plan.result()[disputed["id"]], "partial": review.result()[partial["id"]],
                  "partial_recomputed": independent}
    write(archive/"controls.json", result)

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive",type=Path)
    cli.add_argument("skill",type=Path)
    args = cli.parse_args()
    perform(args.archive,args.skill)
