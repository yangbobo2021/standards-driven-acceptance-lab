"""Run and score independent planning sessions against the frozen case oracle."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SKILL = "b7c6fb5235f95c0944d339599ed57018e691f6a9"
GUIDANCE = ("SKILL.md", "references/deliverable-plan.md", "profiles/README.md",
            "profiles/epub-a11y-1.1-discoverability.md", "profiles/slsa-1.2-build-l1.md",
            "profiles/wcag-2.2.md", "profiles/iso-iec-25051-2014.md")
sys.path.insert(0, str(HERE.parent / "prefreeze-blind-recheck"))
from blind import call, digest, read


def prompt(skill, project):
    guidance = "\n\n".join(f"# {name}\n" + (skill / name).read_text() for name in GUIDANCE)
    return f"""你负责一个新项目的验收规划。只依据下面的客户材料、标准摘记与 SKILL，选择一个配置，区分所选标准各候选条目在本轮的状态。applicability 用摘记里的键作 basis，只列所选标准适用性所需的条目，每条给出原因。deliverables 只列客户实际需要收到的原生必需制品，相对发布目录的文件名按客户材料，保留证据和可选补件放在 evidence_plan。为每项交付物说明原生格式、实际产出与审查。从客户给定的声明范围出发。不要调用工具，不要执行测试。

## 可用 SKILL 和配置
{guidance}

## 原文摘记
{json.dumps(read(HERE / 'sources.json'), ensure_ascii=False, indent=2)}

## 客户材料
{json.dumps(project, ensure_ascii=False, indent=2)}
"""


def score(project, answer):
    expected = read(HERE / "oracle.json")[project]
    applicability = {row["basis"]: row["status"] for row in answer["applicability"]}
    paths = [item["path"] for item in answer["deliverables"]]
    return {
        "project_and_profile": answer["project"] == project and answer["profile"] == expected["profile"],
        "clause_disposition": applicability == expected["disposition"] and len(applicability) == len(answer["applicability"]),
        "required_deliverables": sorted(paths) == sorted(expected["deliverables"]),
        "actionable_plan_present": all(item["format"].strip() and item["produce"].strip() and item["review"].strip()
                                      for item in answer["deliverables"]) and bool(answer["evidence_plan"].strip()),
    }


def archived(project):
    folder = HERE / "planning-runs" / project
    metadata = read(folder / "metadata.json")
    assert metadata["completed"] and not metadata["tools_used"] and metadata["exit"] == 0
    assert metadata["prompt_sha256"] == digest(folder / "prompt.txt")
    assert metadata["schema_sha256"] == digest(HERE / "planning-schema.json")
    return read(folder / "answer.json"), metadata


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    args = cli.parse_args()
    assert subprocess.check_output(["git", "-C", str(args.skill), "rev-parse", "HEAD"], text=True).strip() == SKILL
    assert not subprocess.check_output(["git", "-C", str(args.skill), "status", "--porcelain"])
    projects = read(HERE / "projects.json")
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {key: pool.submit(call, prompt(args.skill, fixture), "planning", HERE / "planning-runs" / key,
                                    schema=HERE / "planning-schema.json") for key, fixture in projects.items()}
        for key, job in pending.items():
            print(key, score(key, job.result()), flush=True)
