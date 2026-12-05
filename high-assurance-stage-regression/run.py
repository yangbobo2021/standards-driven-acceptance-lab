"""Recompute the high-assurance matrix from approved lab inputs and native observations."""

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
NAME = HERE.name
NATIVE = HERE / "native"
FREEZE = "d1fb660e5f9ecb71593fdec255af855c5fbec8a0"
SKILL = "51b440ede3d7c5733731b1e588a02309fe325f15"
VECTORS = {"".join(bits) for bits in product("01", repeat=2)}
AND = {"00": 0, "01": 0, "10": 0, "11": 1}
ORACLE = {"lamp_status": AND, "cabin_status": AND, "thermal_notice": AND,
          "signal_notice": {"00": 0, "01": 1, "10": 0, "11": 0}}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def render(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def when(value):
    return datetime.fromisoformat(value)


def ref(path, anchor=""):
    return path.relative_to(LAB).as_posix() + anchor


def frozen(name):
    path = HERE / name
    original = subprocess.check_output(["git", "show", f"{FREEZE}:{NAME}/{name}"], cwd=LAB)
    require(original == path.read_bytes(), f"fixture changed: {name}")
    return read(path)


def coverage(root, campaign, project, current):
    components = {}
    sources = []
    for component in project["components"]:
        path = root / campaign / component
        run = read(path / "run.json")
        require(run["candidate"] == current[component] and run["target"] == project["target"] and
                run["component"] == component and run["complete_for_submitted_campaign"], "coverage identity")
        require(run["report_sha256"] == sha(path / "coverage.txt") and
                run["profile_sha256"] == sha(path / "coverage.profdata") and
                all(sha(path / name) == checksum for name, checksum in run["raw_profiles"].items()),
                "coverage file digest mismatch")
        observed = {"".join(row["inputs"]): row["value"] for row in run["runs"]}
        require(len(observed) == len(run["runs"]) and
                all(ORACLE[component][key] == value for key, value in observed.items()), "native outputs differ from oracle")
        report = (path / "coverage.txt").read_text(encoding="utf-8")
        pairs = set(re.findall(r"(C\d+)-Pair: covered:", report))
        independent = set()
        for first, second in combinations(observed, 2):
            differs = [index for index, (a, b) in enumerate(zip(first, second, strict=True), 1) if a != b]
            if observed[first] != observed[second] and len(differs) == 1:
                independent.add(f"C{differs[0]}")
        components[component] = {"vectors": sorted(observed), "outcomes": sorted(set(observed.values())),
                                 "llvm_pairs": sorted(pairs), "independent_pairs": sorted(independent),
                                 "llvm_mcdc_percent": float(re.search(r"MC/DC Coverage for Decision: (\d+\.\d+)%", report)[1])}
        sources.extend(ref(path / name) for name in ("run.json", "coverage.txt", "coverage.profdata"))
    return components, sources


def actual_inputs(family, project):
    root = NATIVE / family
    component = project["trigger_component"]
    plan_path = root / "fixtures/independence.json"
    plan = read(plan_path)
    approved_plan = read(root / "fixtures/approved-plan.json")
    require(approved_plan == {key: value for key, value in plan["reviewer_record"].items() if key != "started_at"},
            "pre-run plan and receipt differ")
    scope_path = root / "fixtures/approved-scope.json"
    scope = read(scope_path)
    require(scope == {key: project[key] for key in ("authority", "target", "level", "components")},
            "approved scope differs from project fixture")
    wrong_scope = ({**scope, "components": scope["components"][:-1]} if family == "nasa"
                   else {**scope, "target": project["wrong_target"]})
    initial_path = root / "retest/initial/finding.json"
    initial = read(initial_path)
    original = initial["observation"]
    require(initial["target"] == project["target"] and initial["component"] == component and
            original["inputs"] == project["trigger"] and original["value"] != project["expected"],
            "wrong trigger or initial candidate")

    current = {}
    for name in project["components"]:
        binary = root / "build/current" / name
        build = read(binary.with_suffix(".json"))
        require(build["source_sha256"] == sha(HERE / f"source/{name}.c") and
                build["driver_sha256"] == sha(HERE / "source/driver.c") and build["binary_sha256"] == sha(binary),
                "candidate recipe or binary identity")
        current[name] = build["binary_sha256"]
    require(initial["candidate"] == sha(root / "build/defect-control" / component), "initial binary binding")
    full, full_sources = coverage(root, "full", project, current)
    thin, thin_sources = coverage(root, "thin", project, current)

    first_receipt = root / "full" / component / "run.json"
    read_receipt = read(first_receipt)
    receipt = {key: read_receipt[key] for key in ("target", "candidate", "started_at")}
    receipt["reviewer"] = plan["reviewer_record"]["reviewer"]
    role_refs = [ref(first_receipt), ref(plan_path, "#/reviewer_record")]

    def material_view(label):
        directory = root / "fixtures/delivered" / label
        records = sorted(directory.glob("*.json"))
        require(all(read(path)["target"] == project["target"] and read(path)["document_type"] == path.stem
                    for path in records), "invalid delivered records")
        return {"complete": True, "items": [path.stem for path in records]}, [ref(path) for path in records]

    def closure(label, candidate):
        directory = root / "retest" / label
        decision = read(directory / "accepted-candidate.json")
        result_path = directory / "run.json"
        result = read(result_path)
        require(result["candidate"] == decision["candidate"] == candidate and
                result["initial_sha256"] == decision["initial_sha256"] == sha(initial_path), "retest candidate or finding link")
        require(when(initial["recorded_at"]) < when(result["started_at"]), "initial finding was not preserved before retest")
        return {**result, "accepted_candidate": decision["candidate"]}, [ref(initial_path), ref(result_path)]

    good_retest, good_retest_refs = closure("repaired", current[component])
    bad_retest, bad_retest_refs = closure("still-fails", initial["candidate"])
    return {
        "scope_ok": (scope, [ref(scope_path)]),
        "scope_wrong": (wrong_scope, [ref(scope_path)]),
        "scope_unknown": ({**scope, "authority": None}, [ref(scope_path)]),
        "manifest_full": material_view("full"),
        "manifest_incomplete": material_view("incomplete"),
        "plan_ok": (plan["reviewer_record"], [ref(plan_path, "#/reviewer_record")]),
        "plan_self": (plan["self_review"], [ref(plan_path, "#/self_review")]),
        "plan_no_identity": (plan["unknown_reviewer"], [ref(plan_path, "#/unknown_reviewer")]),
        "plan_late": (plan["late_review"], [ref(plan_path, "#/late_review")]),
        "receipt_current": (receipt, role_refs),
        "receipt_wrong": ({**receipt, "candidate": initial["candidate"]}, [ref(first_receipt), ref(initial_path)]),
        "receipt_no_binding": ({**receipt, "candidate": None}, role_refs),
        "receipt_wrong_role": ({**receipt, "reviewer": project["author"]},
                               [ref(first_receipt), ref(plan_path, "#/self_review")]),
        "full": (full, full_sources),
        "thin": (thin, thin_sources),
        "coverage_incomplete": ({key: value for key, value in full.items() if key != component},
                                [path for path in full_sources if f"/full/{component}/" not in path]),
        "retest": (good_retest, good_retest_refs),
        "unsuccessful_retest": (bad_retest, bad_retest_refs),
        "retest_no_trigger": ({**good_retest, "observation": None}, [ref(initial_path)]),
    }


def assess(gate, project, data, current):
    if data is None:
        return "insufficient_evidence", "未取得可核对的完整交付视图。"
    target, author, reviewer = (project[key] for key in ("target", "author", "verifier"))
    if gate == "scope":
        keys = ("authority", "target", "level", "components")
        if any(data.get(key) is None for key in keys):
            return "insufficient_evidence", "当前范围的批准记录不具备。"
        if any(data[key] != project[key] for key in keys):
            return "fail", f"受审范围与批准标识不符。实际目标为 {data['target']}，组件为 {data['components']}。"
    elif gate == "inventory":
        missing = sorted(set(project["items"]) - set(data["items"]))
        if missing:
            return ("fail" if data["complete"] else "insufficient_evidence"), "未找到 " + ", ".join(missing) + "。"
    elif gate == "independence":
        if data["reviewer"] is None:
            return "insufficient_evidence", "未取得验证者身份及冻结计划中的关联。"
        if data["author"] != author or data["reviewer"] != reviewer or data["author"] == data["reviewer"]:
            return "fail", f"实际验证人为 {data['reviewer']}，没有满足已授权的非作者验证要求。"
        if not when(data["approved_at"]) <= when(data["frozen_at"]) < when(data["started_at"]):
            return "late", "独立验证批准未在冻结前取得，不能用于此次已开始执行的验证。"
    elif gate == "binding":
        if any(data.get(key) is None for key in ("target", "candidate", "reviewer")):
            return "insufficient_evidence", "缺少实测候选、目标或验证人身份。"
        if data["target"] != target or data["candidate"] != current:
            return "fail", "收据实际归属与批准目标或当前编译二进制摘要不相同。"
        if data["reviewer"] != reviewer:
            return "wrong_role", "执行收据的角色与冻结的获授权验证者不一致。"
    elif gate == "coverage":
        missing = sorted(set(project["components"]) - data.keys())
        if missing:
            return "insufficient_evidence", "缺少以下适用组件的原始覆盖：" + ", ".join(missing) + "。"
        for name in project["components"]:
            metric = project["coverage"]
            actual = data[name]
            if metric == "requirements":
                remaining = sorted(VECTORS - set(actual["vectors"]))
                if remaining:
                    return "fail", f"{name} 的已提交运行未覆盖状态 {remaining}。"
            elif metric == "decision" and actual["outcomes"] != [0, 1]:
                return "fail", f"{name} 已提交的实际决定结果为 {actual['outcomes']}，要求观测 0 和 1。"
            elif metric == "mcdc" and (actual["llvm_pairs"] != ["C1", "C2"] or
                                       actual["independent_pairs"] != ["C1", "C2"]):
                return "fail", (f"{name} 的 LLVM MC/DC 为 {actual['llvm_mcdc_percent']:.2f}%，"
                                f"独立复算影响对为 {actual['independent_pairs']}。")
    elif gate == "closure":
        original = data["observation"]
        if original is None or original["inputs"] != project["trigger"]:
            return "insufficient_evidence", "未观测到与初审发现相同的触发输入。"
        if data["target"] != target or data["candidate"] != data["accepted_candidate"] or data["reviewer"] != reviewer:
            return "fail", "复验目标、二进制或角色不符合本次候选的关闭条件。"
        if original["value"] != project["expected"]:
            return "fail", f"原触发已重放，实际结果 {original['value']}，期待 {project['expected']}。"
    else:
        raise ValueError(f"unknown gate: {gate}")
    return "pass", "所核查的结构化事实满足该阶段的项目条件。"


def evaluate(group, label, index, projects, inputs):
    family = group["family"]
    project = projects[family]
    value = group["inputs"][label]
    view_ref = f"{NAME}/matrix.json#/groups/{index}/inputs/{label}"
    slot = value["live"].split(".")[1] if value else None
    data, refs = inputs[family][slot] if slot else (None, [])
    refs = [view_ref, *refs]
    if slot:
        refs.append(f"{NAME}/submission-views.json#/{family}/{slot}")
    current = inputs[family]["receipt_current"][0]["candidate"]
    condition, observed = assess(group["gate"], project, data, current)
    state = "fail" if condition in ("late", "wrong_role") else condition
    finding = None
    if state != "pass":
        action = {"fail": "fix", "insufficient_evidence": "collect"}.get(condition, condition)
        finding = {
            "id": group["id"] + "-" + label, "kind": state, "requirement": group["id"], "action": action,
            "location": group["gate"], "basis": group["basis_ref"], "observed": observed,
            "impact": "该阶段存在必须处理的违约。" if state == "fail" else "该阶段仍缺少判定依据。",
            "fix": group["remediation"][action],
        }
    return {"id": group["id"] + "-" + label, "group": group["id"], "stage": group["stage"], "family": family,
            "decision": state, "candidate": data["candidate"] if group["gate"] == "closure" else current,
            "evidence": refs, "observed": observed, "finding": finding}


def verify_expected(rows, expected):
    for row in rows:
        label = row["id"][len(row["group"]) + 1:]
        target = expected[row["group"]][label]
        require(row["decision"] == target["decision"], (row["id"], row["decision"], target))
        if row["finding"]:
            for field in ("action", "location", "fix"):
                require(row["finding"][field] == target[field], (row["id"], field))
            require(row["finding"]["basis"] == target["basis_ref"], (row["id"], "basis"))
        else:
            require(row["decision"] == "pass", row["id"])


def formal(rows, projects, groups, record_id):
    family = rows[0]["family"]
    project = projects[family]
    candidate = rows[0]["candidate"]
    require(len({row["candidate"] for row in rows}) == 1, "mixed assessment candidates")
    obligations, checks, findings = [], [], []
    for row in rows:
        info = groups[row["group"]]
        obligations.append({"id": row["group"], "basis": info["basis_ref"], "reason": info["title"],
                            "applicability": "required", "route": "planned",
                            "reference": f"{NAME}/matrix.json#/groups/{info['index']}"})
        missing = row["decision"] == "insufficient_evidence"
        checks.append({"requirement": row["group"], "status": row["decision"], "evidence": row["evidence"],
                       "reason": row["observed"],
                       "evidence_sufficiency": {"status": "insufficient" if missing else "sufficient",
                                                "covered": info["title"], "reasoning": row["observed"],
                                                "gaps": [row["finding"]["fix"]] if missing else []}})
        if row["finding"]:
            findings.append(row["finding"])
    statuses = {row["decision"] for row in rows}
    decision = next((state for state in ("fail", "insufficient_evidence") if state in statuses), "pass")
    return {"schema_version": 1, "case_id": record_id, "profile": project["profile"],
            "reviewer": "Codex 本机确定性复算",
            "scope": {"candidate": candidate, "standard": project["standard"], "environment": project["target"],
                      "claim": "本轮合成项目的选定交付义务" if len(rows) == 6 else groups[rows[0]["group"]]["title"]},
            "scope_review": {"status": "complete", "reason": "合成项目受审判据已固定，逐项复算。",
                             "sources": sorted({entry["basis"] for entry in obligations}),
                             "frozen_plan": f"{NAME}/native/{family}/fixtures/approved-plan.json",
                             "obligations": obligations},
            "checks": checks, "findings": findings, "evidence_conflicts": [], "decision": decision,
            "release_eligibility": "eligible" if decision == "pass" else "blocked", "release_authorization": None}


def validate(skill, reports):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    require(revision == SKILL and not subprocess.check_output(
        ["git", "diff", "HEAD", "--", "scripts", "profiles", "references", "SKILL.md"], cwd=skill), "Skill freeze changed")
    with TemporaryDirectory(dir=LAB) as name:
        file = Path(name) / "assessment.json"
        for report in reports:
            file.write_text(render(report), encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(LAB),
                                     "--record", ref(file)], capture_output=True, text=True, check=False)
            require(result.returncode == 0, f"{report['case_id']}: {result.stderr}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--archive", action="store_true", help="write recomputed submission views and verified formal reports")
    args = parser.parse_args()
    projects = frozen("projects.json")
    groups = frozen("matrix.json")["groups"]
    expected = frozen("expected.json")["groups"]
    require(read(NATIVE / "capture.json")["fixture_commit"] == FREEZE, "capture belongs to a different freeze")
    inputs = {family: actual_inputs(family, project) for family, project in projects.items()}
    submission_views = {family: {field: value for field, (value, _) in data.items()} for family, data in inputs.items()}
    views_path = HERE / "submission-views.json"
    if args.archive:
        views_path.write_text(render(submission_views), encoding="utf-8")
    require(read(views_path) == submission_views, "submission-view archive differs from native facts")

    def evaluate_order(reversed_order=False):
        indexed = list(enumerate(groups))
        if reversed_order:
            indexed.reverse()
        results = [evaluate(group, label, index, projects, inputs) for index, group in indexed
                   for label in (reversed(list(group["inputs"])) if reversed_order else group["inputs"])]
        return sorted(results, key=lambda row: row["id"])

    result = evaluate_order()
    require(result == evaluate_order() == evaluate_order(reversed_order=True), "unstable regression results")
    verify_expected(result, expected)
    by_group = {group["id"]: {**group, "index": index} for index, group in enumerate(groups)}
    reports = [formal([row for row in result if row["family"] == family and row["id"].endswith("-pass")],
                      projects, by_group, family + "-complete") for family in projects]
    reports.extend(formal([row], projects, by_group, row["id"]) for row in result if row["stage"] in (5, 6))
    validate(args.skill.resolve(), reports)
    if args.archive:
        (HERE / "formal-reports.json").write_text(render(reports), encoding="utf-8")
    print(render({"fixture_commit": FREEZE, "skill_commit": SKILL, "orders": ["normal", "normal", "reversed"],
                  "counts": Counter(row["decision"] for row in result), "validated_reports": len(reports),
                  "coverage": {family: {campaign: inputs[family][campaign][0] for campaign in ("full", "thin")}
                               for family in projects}, "cases": result}), end="")


if __name__ == "__main__":
    main()
