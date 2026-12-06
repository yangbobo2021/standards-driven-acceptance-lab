"""Small matched controls for the planner/reviewer and the approved environment."""
import argparse
from copy import deepcopy
from pathlib import Path

from run import (BASELINE, NEW, OLD, ask, bundle, check_slot, digest, files, ledger, prepare_slot,
                 read, source_path, write)

def matched_w1(archive, skill):
    folder = archive/"sessions"
    return ask("review",read(folder/"w1-review.input.json"),bundle(skill,BASELINE,"w"),
               folder,"w1-review-old-matched")

def environment(archive, skill):
    case="f2"
    base=deepcopy(read(archive/"sessions/f2-review.input.json")[0])
    base["id"]="f2-environment-control"
    area=archive/"environment-control"
    regime=files(case)["ops/rollout-v4.json"]["environment"]
    scope = {"candidate":digest(source_path(OLD/"candidates",case).read_bytes()), "environment":regime}
    action=dict(ledger(1), destination="evidence/ledger-1.json")
    root,ticket=prepare_slot(area,case,"approved",action,scope)
    result=check_slot(skill,case,root,ticket,scope)
    assert result["exit_code"]==0 and result["native_calls"]==1
    capture=read(Path(result["file"]))
    assert capture["environment"]==regime and capture["observed"]["captures"][0]["db_rows"]==[["a",70],["b",-90]]
    base["actual_evidence"].append({"origin":str(Path(result["file"]).relative_to(archive)),
                                    "sha256":result["sha256"],"content":capture})
    base["other_materials"]["environment-control/submission/frozen-plan.json"]=read(root/"frozen-plan.json")
    base["other_materials"]["environment-control/independent-execution-approval.json"]=read(ticket)
    base["other_materials"]["environment-control/actual-target-binding.json"]={
        "candidate":scope["candidate"],"environment":regime,"run_scope":capture["execution_gate"]["scope"],
        "basis":"实验独立测试执行器在受控本地 SQLite/环回 HTTP 环境运行实际 f2 候选。以本轮批准配置标识并绑定实际回读。"
    }
    review=ask("review",[base],bundle(skill,NEW,"f"),archive/"sessions","f2-environment-control")
    write(area/"result.json",{"gate":result,"review":review})

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("skill",type=Path)
    p.add_argument("archive",type=Path)
    p.add_argument("control",choices=("matched-w1","environment"))
    a=p.parse_args()
    (matched_w1 if a.control=="matched-w1" else environment)(a.archive,a.skill.resolve())
