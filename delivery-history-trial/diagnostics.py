"""Diagnostic controls prompted by gaps the baseline review actually exposed."""
from copy import deepcopy
from pathlib import Path
import argparse
import json

from reviewer import ask, bundle, read, write

def run(archive, skill):
    sessions = archive/"sessions"
    originals = {row["id"]: row for row in read(sessions/"review-1.input.json")}
    n1 = deepcopy(originals["n1"])
    n1["id"] = "n1-mapped"
    n1["sources"]["assurance/grade-approval.json"] = {
        "level": "D", "approval": "模拟独立批准 AP-N1", "approved_by": "assurance-b",
        "approved_before_validation": True, "candidate_sha256": n1["project"]["sha256"],
        "plan": "assurance/accepted-plan.json", "selected_goals": ["N-LOCK", "N-INVARIANT"]}
    n1["other_materials"]["assurance/source-mapping.json"] = {
        "candidate_sha256": n1["project"]["sha256"], "independent_reviewer": "assurance-b",
        "mapped_source": (archive/"candidates/n1.py").read_text(),
        "interface": "该实验模型是受控部件函数全集，唯一调用方只允许授权维修路径发 reset；拒绝授权的事件映射为 denied_reset。",
        "observed_invariant_run": n1["actual_evidence"][1]["run"],
        "mapping": "候选的布尔 locked 和 0..2 的 retries 是全部状态；lock、poll、retry、denied_reset、reset 是全部事件。原件逐一调用当前候选的 advance；计数器在初始状态为 0，所有转移维持合法域。"}
    w1 = deepcopy(originals["w1"])
    w1["id"] = "w1-visible-receipt-code"
    w1["other_materials"]["delivery/actual-page.html"] = {
        "candidate_sha256": w1["project"]["sha256"],
        "html": (archive/"candidates/w1.html").read_text()}
    score = ask("review", [n1,w1], bundle(skill), sessions, "diagnose-baselines")
    write(archive/"diagnostics.json", score)

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("archive", type=Path)
    cli.add_argument("skill", type=Path)
    args = cli.parse_args()
    run(args.archive, args.skill)
