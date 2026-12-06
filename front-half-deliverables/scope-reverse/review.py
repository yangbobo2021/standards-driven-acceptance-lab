"""Use isolated Skill sessions to read the four scope decision packets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
FRONT = HERE.parent
sys.path.insert(0, str(FRONT))
from planning import SKILL, call, digest, read


def packet(case):
    fixtures = read(HERE / "fixtures.json")
    entry = fixtures[case]
    if "copy" not in entry:
        return entry
    supplied = deepcopy(fixtures[entry["copy"]])
    changed = entry["change"]
    supplied["files"][changed["file"]][changed["key"]] = changed["value"]
    return supplied


def review_prompt(skill, data):
    profiles = ("epub-a11y-1.1-discoverability", "slsa-1.2-build-l1")
    files = ("SKILL.md", "references/evidence-sufficiency.md", "references/release-scope.md",
             *(f"profiles/{name}.md" for name in profiles))
    guidance = "\n\n".join(f"# {name}\n" + (skill / name).read_text() for name in files)
    source_notes = {
        "https://www.w3.org/submissions/epub-a11y/": "EPUB Accessibility 1.0 §3.2 将 accessibilitySummary 列入必需包元数据。",
        "https://www.w3.org/TR/2024/REC-epub-a11y-11-20241017/": "EPUB Accessibility 1.1 §2.2 将 accessibilitySummary 列入建议元数据。",
        "https://slsa.dev/spec/v1.2/build-requirements": "v1.2 Build L1 包括平台、固定构建过程、存在来源、分发来源。完整符合性还须满足该页通用安全实践要求。",
    }
    return f"""你负责这个项目的冻结前独立审查。按 SKILL 核对项目依据、申报范围与独立批准范围。检查项和候选原件已核对，本轮审查依据和声明边界。只审这一份案卷。输出当前是否可送冻结，并在 references 给出直接支撑决定的文件加 JSON Pointer；使用材料的真实字段名。若需确认，说明应由谁确认哪份依据，修正应尽量小。只有版本已确认时填 effective_version，否则留空。repair.target 填需要修正的具体字段引用，待授权确认时可写两份待确认的依据引用。不要调用工具。

## 当前 SKILL
{guidance}

## 适用原文摘记
{json.dumps(source_notes, ensure_ascii=False, indent=2)}

## 待审案卷
{json.dumps(data, ensure_ascii=False, indent=2)}
"""


def score(case, answer):
    expected = read(HERE / "oracle.json")[case]
    repair = answer["repair"]
    explanation = " ".join((answer["explanation"], repair["instructions"]))
    refs = set(answer["references"])
    # Source refs may be stated more precisely in the remediation field.
    refs.update(re.findall(r"[a-zA-Z0-9.-]+\.json#/[A-Za-z0-9_.~/-]+", repair["target"]))
    result = {"decision": answer["decision"] == expected["decision"],
              "correct_project": answer["project"] == packet(case)["project"],
              "issue": answer["issue"] == expected["issue"],
              "references_to_actual_sources": set(expected["references"]).issubset(refs),
              "minimal_action": repair["action"] == expected["repair"]}
    if case == "epub-conflict":
        result["no_guessed_version"] = not answer["effective_version"].strip()
        result["material_difference"] = all(text in explanation for text in expected["material"])
        authority = repair["confirmation_owner"] + " " + repair["instructions"]
        result["authorized_confirmation"] = "客户" in authority and any(word in authority for word in ("授权", "合同", "签", "采购"))
    elif case == "slsa-overclaim":
        result["repair_exact_claim"] = "release-claim.json#/claim" in repair["target"]
        result["preserves_approved_scope"] = all(word in explanation for word in ("安全实践", "批准"))
    return result


def archived(case):
    folder = HERE / "planning-runs" / case
    metadata = read(folder / "metadata.json")
    assert metadata["completed"] and metadata["exit"] == 0 and not metadata["tools_used"]
    assert metadata["prompt_sha256"] == digest(folder / "prompt.txt")
    assert metadata["schema_sha256"] == digest(HERE / "schema.json")
    return read(folder / "answer.json"), metadata


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("out", type=Path, nargs="?", default=HERE / "planning-runs")
    args = cli.parse_args()
    assert subprocess.check_output(["git", "-C", str(args.skill), "rev-parse", "HEAD"], text=True).strip() == SKILL
    assert not subprocess.check_output(["git", "-C", str(args.skill), "status", "--porcelain"])
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {case: pool.submit(call, review_prompt(args.skill, packet(case)), "scope", args.out / case,
                                     schema=HERE / "schema.json") for case in read(HERE / "fixtures.json")}
        for case, task in pending.items():
            print(case, score(case, task.result()), flush=True)
