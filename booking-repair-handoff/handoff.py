"""Ask a fresh handoff session to produce two draft files from the old feedback."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
sys.path.insert(0, str(LAB/"booking-freeze-scope"))
from replay import RULES, SCOPE, adapter, ask, digest, guidance, read, write

OLD = LAB/"booking-freeze-scope/runs"
REVISION = "98f9e95ecf1b706363c3024749ec3666cbd03e27"
CHOSEN = {"B63":"B63-reversed", "C29":"C29-reversed"}

FORMAT = """
你是接手人。输入是既有审查反馈与当前工具约定。对计划与复验指令只返回两条文件草案动作。工具写 draft_json。各 action.args_json 本身是要保存的完整 JSON 对象，不能有说明字段或占位符。destination 分别为 draft-plan.json 和 instruction.json。无需把审批、执行等步骤拆为额外动作，实际审批和运行由独立测试器办理。
draft-plan.json 是 {"conditions":{"<condition_id>":<condition>},"reuse":["<旧义务 ID>"]}，只填受影响并需要运行取证的条件，已确认可复用项只列 ID。每个 condition 含 id、requirement、state（使用输入的状态）、method（exact_json）、expected（按反馈）、observation，使用 Skill 的预检约定。保留初审找到的缺口。若反馈中的示例与本次 Skill 的格式冲突，按 Skill 的格式。
instruction.json 使用正式复验 schema_version 1。动作是工具目录声明的精确工具和参数、原件输出位置，以及 assertion.conditions（复制 draft-plan.json 中本次新取证的条件，保持对象完全一样）。候选和环境来自 supplied_scope。保持当前候选和目标。请将适用的复用义务写清。
"""


def start(skill, archive, case):
    filename = OLD/"sessions"/(CHOSEN[case]+".json")
    previous = read(filename)["cases"][0]
    plan = read(OLD/case/"submission/frozen-plan.json")
    state = next(iter(plan["conditions"].values()))["state"]
    packet = {"id":case,"supplied_scope":SCOPE,"state":state,
              "condition_ids":{req:adapter.key_for(req,state) for req in RULES},
              "writable_locations":{"draft_json":["draft-plan.json","instruction.json"]},
              "tools":{"browser_download":{"parameters":{"profile":"target","steps":4},
                                           "destination":"evidence/browser_download.json"}},
              "feedback":previous}
    write(archive/case/"handoff-source.json",
          {"source":str(filename.relative_to(LAB)),"sha256":digest(filename.read_bytes())})
    material = guidance(skill,REVISION,"w",focused=False) + FORMAT
    return ask("handoff",[packet],material,archive/"sessions",case+"-handoff")[case]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    args.archive.mkdir(parents=True)
    with ThreadPoolExecutor() as pool:
        jobs = [pool.submit(start,args.skill.resolve(),args.archive.resolve(),case) for case in CHOSEN]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
