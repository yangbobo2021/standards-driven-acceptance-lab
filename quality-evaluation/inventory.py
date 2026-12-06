"""Index the retained historical experiments and render the active coverage matrix."""
import csv
import json
from pathlib import Path
import subprocess
from collections import defaultdict

from adapters import LAB, read, write
from evaluate import ARCHIVE_REVISION, HERE, load_catalog


STAGES = {"scope": "标准与适用范围", "deliverables": "专用交付物", "plan": "测试方法、计划及冻结",
          "take_evidence": "执行、取证与复用", "audit": "审查、归因与放行", "close": "整改与复验关闭"}
LEVELS = {"release": "正式放行原件重放", "record": "结构化记录与复验校验",
          "execution": "实跑执行门槛", "repair": "实跑精确材料整改", "model": "模型覆盖组件重算",
          "tdd": "实跑开发测试", "browser": "实跑浏览器及正式放行", "profiles": "配置目录结构检查",
          "migrated": "实时取证及正式放行", "prefreeze": "正式冻结前校验",
          "front-half": "规划答复重放、原生交付物实跑及冻结前校验",
          "scope-reverse": "原始全绿记录及正式冻结前范围校验",
          "scope-retest": "新义务定向复验及原件复用核对", "native-evidence": "正式冻结前原始证据重算",
          "evidence-replacement": "独立批准摘要及提交原件替换",
          "method-adequacy": "实跑浏览器搭配独立评审重放，或正式冻结前证明口径校验",
          "ui-recovery-evidence": "实跑同次恢复取证及独立界面审查重放",
          "ui-recovery-reverse": "运行错绑校验、实际按钮行为和独立审查重放",
          "ui-recovery-replacement": "整套替换的正式运行绑定和最小原件恢复"}
GAPS = {
    "GAP-PROFILE": ("标准与专用交付物", "EPUB 和 SLSA 已纳入原生交付物、版本冲突及超范围声明正式校验。更多项目的开放式选标、原件摘录准确性及 DICOM 和 FHIR 专用内容仍待验证。"),
    "GAP-E2E": ("从需求到验收", "Agent 从零产出标准化计划、交付物和最终决定的独立端到端评估未重做。"),
    "GAP-METHOD": ("选法及换方法", "已覆盖 AI 界面评审选择、正反案及只交截图时的补证判断，也覆盖三条实测、三步有界检查不能替代完整证明。更多新项目上的方法选择、实际模型证明核验和独立评审稳定性仍待验证。"),
    "GAP-REVIEW": ("开放式证据审查", "未登记的关键状态、矛盾原件和证据推导不足能否在新盲卷发现，整改说明能否让新接手者一次补对。"),
    "GAP-MUTATION": ("测试有效性", "本轮测试运行绑定、必验状态和部署摘要七处校验削弱。其余门槛、组合故障和代码分支覆盖待扩展。"),
    "GAP-PERFORMANCE": ("质量合同专项", "已覆盖本地固定负荷、P95、账本及配置替换。真实部署网络、长时间负荷与其他工作负荷仍需新增项目证据。"),
    "GAP-ASSURANCE-RELEASE": ("高保证", "已验证 FAA Level A 台架的选定目标和新版正式放行。完整适航声明、全套适用目标及生产独立性仍未评估。"),
}


def corpus_index(cases):
    with (HERE / "history.tsv").open() as source:
        history = {row["source"]: row for row in csv.DictReader(source, delimiter="\t")}
    indexed = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "-z", ARCHIVE_REVISION], cwd=LAB)
    paths = sorted(Path(name) for name in indexed.decode().split("\0") if name)
    roots = defaultdict(list)
    for path in paths:
        if len(path.parts) > 1:
            roots[path.parts[0]].append(path)
    if set(history) != set(roots):
        raise ValueError(f"unclassified or stale historical roots: {sorted(set(history) ^ set(roots))}")
    known = {case["id"] for case in cases} | GAPS.keys()
    for row in history.values():
        if row["representative"] not in known:
            raise ValueError(f"unknown representative: {row['representative']}")
    result = {}
    for root, entries in sorted(roots.items()):
        assessments, results, readers = [], [], []
        for path in entries:
            leaf = path.name
            if leaf in {"DESIGN.md", "REPORT.md", "RUN.md", "README.md"}:
                readers.append(path.as_posix())
            if path.suffix != ".json":
                continue
            if any(term in leaf for term in ("result", "audit", "measurement", "summary")):
                results.append(path.as_posix())
            try:
                data = read(LAB / path)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and "decision" in data and isinstance(data.get("checks"), list):
                assessments.append(path.as_posix())
        result[root] = {**history[root], "tracked_files": len(entries), "assessment_records": assessments,
                        "result_material": results, "documentation": readers,
                        "active_source_cases": [case["id"] for case in cases if Path(case["source"]).parts[0] == root]}
    return result


def matrix(cases):
    lines = ["# 质量评估覆盖矩阵", "", "计数单位是当前目录中的评分用例。验证层级分别列出，记录校验、组件复算和产品实跑各自保留其结论范围。", "",
             "| 阶段 | 标准或样例 | 验证层级 | 用例数 | 用例编号 |", "| --- | --- | --- | --- | --- |"]
    for stage, title in STAGES.items():
        groups = defaultdict(list)
        for case in cases:
            if case["stage"] == stage:
                groups[(case["profile"], case["kind"])].append(case["id"])
        for (profile, kind), ids in sorted(groups.items()):
            lines.append(f"| {title} | {profile} | {LEVELS[kind]} | {len(ids)} | {', '.join(ids)} |")
    lines.extend(["", "## 尚未纳入当前分母", "", "| 缺口 | 能力 | 待评估内容 |", "| --- | --- | --- |"])
    lines.extend(f"| {key} | {title} | {body} |" for key, (title, body) in GAPS.items())
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cases = load_catalog()
    groups = corpus_index(cases)
    write(HERE / "archive-index.json", {"revision": ARCHIVE_REVISION, "groups": groups})
    (HERE / "COVERAGE.md").write_text(matrix(cases))
    print(f"Indexed {len(groups)} historical groups and {len(cases)} active cases.")
