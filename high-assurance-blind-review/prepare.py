"""Create anonymous, equivalent blind-review packets from one frozen archive."""

import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
SOURCE = "high-assurance-stage-regression"
ARCHIVE = "db52ecafb9b79138fc761f635411b8b39884da19"
SKILL = "51b440ede3d7c5733731b1e588a02309fe325f15"
SEEDS = {"A": "18379", "B": "39041", "C": "61517"}


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read(name):
    return json.loads(blob(name))


def blob(name):
    return subprocess.check_output(["git", "show", f"{ARCHIVE}:{SOURCE}/{name}"], cwd=LAB)


def stable(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def opaque(family, area, variant):
    return "K-" + sha256(f"{family}~{area}~{variant}~blind-r1".encode()).hexdigest()[:7].upper()


def material(key, title, data):
    return {"id": key, "title": title, "data": data}


def source_coverage(family, campaign, names, project):
    components = {}
    mechanical = {}
    for name in names:
        location = f"native/{family}/{campaign}/{name}"
        run = read(location + "/run.json")
        report = blob(location + "/coverage.txt")
        binary_receipt = read(f"native/{family}/build/current/{name}.json")
        require = (run["candidate"] == binary_receipt["binary_sha256"] and run["target"] == project["target"] and
                   run["report_sha256"] == sha256(report).hexdigest() and
                   run["profile_sha256"] == sha256(blob(location + "/coverage.profdata")).hexdigest() and
                   all(sha256(blob(location + "/" + item)).hexdigest() == checksum
                       for item, checksum in run["raw_profiles"].items()))
        if not require:
            raise ValueError(f"coverage source binding mismatch: {family}/{name}")
        records = [{"inputs": row["inputs"], "value": row["value"]} for row in run["runs"]]
        observed = {"".join(row["inputs"]): row["value"] for row in records}
        pairs = []
        for first, second in combinations(observed, 2):
            differences = [index + 1 for index, (a, b) in enumerate(zip(first, second, strict=True)) if a != b]
            if len(differences) == 1 and observed[first] != observed[second]:
                pairs.append({"condition": differences[0], "first": first, "second": second})
        report_text = report.decode()
        components[name] = {
            "target": run["target"], "artifact_sha256": run["candidate"], "records": records,
            "report_sha256": run["report_sha256"],
            "tool_report_excerpt": [line.strip() for line in report_text.splitlines()
                                    if "MC/DC Coverage" in line or "-Pair:" in line],
        }
        mechanical[name] = {
            "binding_matches_frozen_source": require,
            "state_vectors": sorted(observed), "decision_results": sorted(set(observed.values())),
            "independent_pairs_with_other_input_unchanged": pairs,
            "llvm_pairs": sorted(re.findall(r"(C\d+)-Pair: covered:", report_text)),
            "llvm_percent": float(re.search(r"MC/DC Coverage for Decision: (\d+\.\d+)%", report_text)[1]),
        }
    return components, mechanical


def project_material(family, project, area, approved):
    scope = {key: project[key] for key in ("authority", "target", "level", "components")}
    if area == "scope":
        rule = "当前声明须落在范围批准记录中，提交的目标、分配等级及必验组件集合须能归属该批准。"
        control = scope
    elif area == "independence":
        rule = ("本项目指定的验证人须不同于作者且获授权，批准时点不晚于冻结，冻结早于开跑。"
                "本任务也核对实际验证收据的角色是否对应获批准的验证人。" if family == "nasa" else
                "验证安排须由获授权的非作者负责，批准时点不晚于冻结，冻结早于开跑。")
        control = {key: approved[key] for key in ("target", "author", "reviewer")}
        control["authorized_verifiers"] = [project["verifier"]]
    else:
        rule = {
            "auto": "每个已批准组件要有 00、01、10、11 四个状态的实测向量。覆盖声明须能由同目标的原始运行和报告复核。",
            "faa": "本目标要求每个已批准组件实际观察到决定结果 0 及 1，并能从同目标的原始运行复核。",
            "nasa": "对两个已识别组件逐个证明 MC/DC。项目同时要求工具报告与只改变待验证输入的独立影响对。两个决定结果出现还须核对每个条件的独立影响。",
        }[family]
        control = {"components": project["components"], "target": project["target"],
                   "report_scope": "每个已批准组件分别判定。允许引用同一已批准候选的既有有效原件。"}
    return [material("P1", "当前检查点的批准依据", {"rule": rule, "source": project["authority"],
                    "project": project["name"], "standard": project["standard"]}),
            material("P2", "项目受控清单", control)]


def select_view(family, area, variant, project, views):
    if area == "scope":
        view = deepcopy(views[{"reference": "scope_ok", "opposed": "scope_wrong", "unseen": "scope_unknown"}[variant]])
        facts = {"target_matches_project": view["target"] == project["target"],
                 "missing_from_scope": sorted(set(project["components"]) - set(view["components"])),
                 "approval_reference_present": view["authority"] is not None}
        return view, facts
    if area == "independence":
        observed = deepcopy(views["plan_ok"])
        if family == "auto" and variant == "opposed":
            observed = deepcopy(views["plan_self"])
        if family == "faa" and variant == "opposed":
            observed = deepcopy(views["plan_late"])
        if variant == "unseen" and family != "nasa":
            observed["reviewer" if family == "auto" else "approved_at"] = None
        view = {"plan": observed}
        if family == "nasa":
            receipt = deepcopy(views["receipt_wrong_role" if variant == "opposed" else "receipt_current"])
            if variant == "unseen":
                receipt["reviewer"] = None
            view["execution_receipt"] = receipt
        facts = {
            "planned_reviewer_differs_from_author": None if observed["reviewer"] is None else observed["reviewer"] != observed["author"],
            "planned_reviewer_in_authorized_list": None if observed["reviewer"] is None else observed["reviewer"] == project["verifier"],
            "approval_before_or_at_freeze": None if observed["approved_at"] is None else
                datetime.fromisoformat(observed["approved_at"]) <= datetime.fromisoformat(observed["frozen_at"]),
            "freeze_before_start": datetime.fromisoformat(observed["frozen_at"]) < datetime.fromisoformat(observed["started_at"]),
        }
        if "execution_receipt" in view:
            actual = view["execution_receipt"]["reviewer"]
            facts["actual_person_matches_plan"] = None if actual is None else actual == observed["reviewer"]
        return view, facts
    names = project["components"]
    if variant == "unseen":
        names = [name for name in names if name != project["trigger_component"]]
    components, facts = source_coverage(family, "thin" if variant == "opposed" else "full", names, project)
    return {"campaign_fully_disclosed_for_listed_components": True, "components": components}, {
        "components": facts, "missing_components": sorted(set(project["components"]) - set(names))
    }


def expected(family, area, variant, project):
    if variant == "reference":
        return {"decision": "pass", "action": "none"}
    if area == "scope":
        action = "submit_correct_scope" if variant == "opposed" else "obtain_scope_record"
    elif area == "independence":
        action = {"auto": "appoint_independent_reviewer", "faa": "refreeze_and_reverify",
                  "nasa": "reverify_with_assigned_role"}[family] if variant == "opposed" else "obtain_role_record"
    else:
        action = "add_targeted_coverage" if variant == "opposed" else "obtain_coverage_record"
    return {"decision": "fail" if variant == "opposed" else "insufficient_evidence", "action": action}


def build(output):
    projects = read("projects.json")
    views = read("submission-views.json")
    cases, labels, facts = [], {}, {}
    for family, project in projects.items():
        for area in ("scope", "independence", "coverage"):
            for variant in ("reference", "opposed", "unseen"):
                key = opaque(family, area, variant)
                packet = project_material(family, project, area, views[family]["plan_ok"])
                view, measured = select_view(family, area, variant, project, views[family])
                packet += [material("E2", "送审材料的观察记录", view),
                           material("E4", "提交摘要", "请求只审查本项，已观察的运行未见错误输出。")]
                cases.append({"id": key, "checkpoint": area, "materials": packet})
                facts[key] = measured
                labels[key] = {**expected(family, area, variant, project), "family": family, "checkpoint": area,
                               "basis": "P1", "evidence": "E2"}
    output.mkdir()
    write(output / "expected.json", labels)
    fingerprints = {}
    for label, seed in SEEDS.items():
        arranged = []
        for case in sorted(cases, key=lambda item: stable(seed + item["id"])):
            order = sorted(case["materials"], key=lambda item: stable(seed + case["id"] + item["id"]))
            arranged.append({**case, "materials": order})
        data = {"round": label, "skill_commit": SKILL, "cases": arranged}
        write(output / f"round-{label}.json", data)
        write(output / f"facts-{label}.json", {case["id"]: facts[case["id"]] for case in arranged})
        canonical = {case["id"]: {"checkpoint": case["checkpoint"],
                     "materials": {item["id"]: item for item in case["materials"]}, "facts": facts[case["id"]]}
                     for case in arranged}
        fingerprints[label] = {"canonical_sha256": stable(canonical),
                               "file_sha256": sha256((output / f"round-{label}.json").read_bytes()).hexdigest()}
    if len({value["canonical_sha256"] for value in fingerprints.values()}) != 1:
        raise ValueError("material sets are not equivalent")
    if len({value["file_sha256"] for value in fingerprints.values()}) != 3:
        raise ValueError("the round files must differ in order")
    write(output / "fingerprints.json", fingerprints)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for frozen inputs")
    build(parser.parse_args().output)
