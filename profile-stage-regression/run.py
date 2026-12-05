"""Evaluate the frozen profile matrix and validate formal reports deterministically."""

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
FOLDER = "profile-stage-regression"
LIVE = FOLDER + "/live"
FREEZE = "3bcd7c0a4ea8a42815e4cbf1ccf61f07098add24"
SKILL = "51b440ede3d7c5733731b1e588a02309fe325f15"
PROFILES = {
    "finance": ("jrt-0364-2026", "JR/T 0364—2026", "本地合成输入 CLI", "RCN-001 的三个约定义务"),
    "booking": ("wcag-2.2-keyboard", "WCAG 2.2", "本地 Chrome，无查询参数", "两个正常预约分支的 2.1.1 和 2.1.2"),
    "slsa": ("slsa-1.2-build-l1", "SLSA v1.2 Build L1", "批准的本机 HTTP 消费者渠道", "2.0 的来源生成、绑定及分发"),
}


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def freeze_file(name):
    path = HERE / name
    archived = subprocess.check_output(["git", "show", f"{FREEZE}:{FOLDER}/{name}"], cwd=LAB)
    require(path.read_bytes() == archived, f"changed frozen input: {name}")
    return path


def lookup(value, observations):
    if isinstance(value, dict):
        family, field = value["live"].split(".")
        return observations[family][field]
    return value


def archive_digest(path):
    return sha256(path.read_bytes()).hexdigest()


def timestamp(value):
    return datetime.fromisoformat(value)


def trace_step(path, step):
    for line, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        row = json.loads(raw)
        if row["id"] == step:
            return line, row
    raise ValueError(f"missing trace step {step}: {path}")


def recalculate_live():
    root = HERE / "live"
    fin = read(root / "finance.json")
    finance_current = json.loads(fin["current_trigger"]["stdout"])
    finance_old = json.loads(fin["old_trigger"]["stdout"])
    finance_initial = read(root / "finance-initial.json")
    require(finance_initial["finding"] == "FIN-NEG-EQUAL" and finance_initial["evidence"] == fin["old_trigger"] and
            timestamp(fin["started_at"]) <= timestamp(finance_initial["at"]) < timestamp(fin["ended_at"]),
            "finance retest cannot be linked to its actual initial finding")
    require(finance_current["difference"] == finance_old["difference"] == "-0.10", "different finance trigger")
    require(len(fin["checks"]) == 93 and all(item["matched"] for item in fin["checks"]), "finance plan results")
    require(fin["candidate_sha256"] == archive_digest(LAB / "end-to-end-check/inputs/finance/compare.py") and
            fin["older_sha256"] == archive_digest(LAB / "experiment/candidates/float_compare.py"),
            "finance candidate provenance")
    current, older = finance_current["manual_review"], finance_old["manual_review"]
    finance = {"current_sha": fin["candidate_sha256"], "old_sha": fin["older_sha256"],
               "normal_equal": current, "float_equal": older, "current_trigger_ok": not current,
               "old_trigger_ok": not older, "executed_plan_count": len(fin["checks"])}

    booking, trace_refs = {}, {}
    for label, field in (("normal", "normal"), ("without-feedback", "negative")):
        directory = root / "booking" / label
        receipt = read(directory / "run.json")
        trace = directory / "trace.jsonl"
        line, event = trace_step(trace, "S-07")
        require(event["action"] == "Space" and event["after"]["note"] == "" and
                event["assertions"]["trustedKeydown"], "unbound blank-note activation")
        require(receipt["outputSha256"]["trace.jsonl"] == archive_digest(trace) and
                receipt["freezeSha256"] == archive_digest(directory / "freeze.json"), "trace and run identity")
        require(receipt["candidateBefore"] == receipt["candidateAfter"], "candidate changed during run")
        if label == "normal":
            _, exit_event = trace_step(trace, "S-08")
            require(exit_event["after"]["focus"] == "note", "missing exit after confirmation")
            initial = read(root / "booking/initial.json")
            require(initial["finding"] == "WCAG-BLANK-FEEDBACK" and
                    timestamp(initial["at"]) < timestamp(receipt["startedAt"]),
                    "browser retest did not follow the recorded initial finding")
        booking["normal_feedback" if label == "normal" else "without_feedback"] = event["after"]["outcomeVisible"]
        booking[field + "_steps"] = receipt["recordCount"]
        trace_refs[label] = f"{trace.relative_to(LAB).as_posix()}#L{line}"
        if label == "normal":
            booking["chrome"] = receipt["chrome"]["product"]

    slsa_root = root / "slsa"
    old_phase = slsa_root / "default-run/http"
    new_phase = slsa_root / "retest-run/http"
    zip_sha = archive_digest(new_phase / "package.body")
    require(zip_sha == archive_digest(old_phase / "package.body") ==
            archive_digest(slsa_root / "build/2.0/converter.zip"), "consumer bytes changed")
    original_build = read(slsa_root / "build-run/post.json")["build_tree"]
    require(original_build == read(slsa_root / "retest-run/post.json")["build_tree"], "retest silently rebuilt output")
    initial = read(slsa_root / "initial.json")
    require(initial["finding"] == "PROV-DIST-001" and
            timestamp(initial["at"]) < timestamp(read(slsa_root / "retest-run/publish.json")["started_at"]),
            "publish follow-up did not follow the recorded initial finding")
    require(archive_digest(new_phase / "statement.body") ==
            archive_digest(slsa_root / "build/2.0/converter.zip.intoto.json"), "consumer provenance differs")

    def response(directory, name):
        return int((directory / f"{name}.headers").read_text().splitlines()[0].split()[1])

    require(response(old_phase, "package") == response(new_phase, "package") == 200, "consumer view not established")
    slsa = {"initial_status": response(old_phase, "statement"), "retest_status": response(new_phase, "statement"),
            "consumer_sha": zip_sha,
            "older_subject": read(slsa_root / "build/1.0/converter.zip.intoto.json")["subject"][0]["digest"]["sha256"],
            "retest_subject": read(new_phase / "statement.body")["subject"][0]["digest"]["sha256"]}
    references = {
        "finance.current_sha": f"{LIVE}/finance.json#/candidate_sha256",
        "finance.old_sha": f"{LIVE}/finance.json#/older_sha256",
        "finance.normal_equal": f"{LIVE}/finance.json#/current_trigger",
        "finance.float_equal": f"{LIVE}/finance.json#/old_trigger",
        "finance.current_trigger_ok": f"{LIVE}/finance.json#/current_trigger",
        "finance.old_trigger_ok": f"{LIVE}/finance.json#/old_trigger",
        "booking.normal_feedback": trace_refs["normal"],
        "booking.without_feedback": trace_refs["without-feedback"],
        "slsa.initial_status": f"{LIVE}/slsa/default-run/http/statement.headers#L1",
        "slsa.retest_status": f"{LIVE}/slsa/retest-run/http/statement.headers#L1",
        "slsa.older_subject": f"{LIVE}/slsa/build/1.0/converter.zip.intoto.json#/subject/0/digest/sha256",
        "slsa.retest_subject": f"{LIVE}/slsa/retest-run/http/statement.body#/subject/0/digest/sha256",
    }
    actual = {"finance": finance, "booking": booking, "slsa": slsa}
    require(actual == read(root / "observations.json"), "summarized evidence differs from native observations")
    return actual, references


def assess(group, index, label, observations, references):
    raw = group["inputs"][label]
    actual = lookup(raw, observations)
    required = lookup(group["required"], observations)
    passed = set(required) <= set(actual) if actual is not None and group["op"] == "covers" else actual == required
    if actual is None:
        status, action = "insufficient_evidence", "collect"
    elif passed:
        status, action = "pass", None
    else:
        status, action = "fail", "fix"
    field = group["field"]
    reference = f"{FOLDER}/matrix.json#/groups/{index}/inputs/{label}"
    evidence = [reference]
    if isinstance(raw, dict):
        family, key = raw["live"].split(".")
        evidence.append(f"{LIVE}/observations.json#/{family}/{key}")
        evidence.append(references[raw["live"]])
    finding = None
    if action:
        explained = ("没有取得该字段的观察。" if actual is None else
                     f"实际 {json.dumps(actual, ensure_ascii=False)}；判据 {json.dumps(required, ensure_ascii=False)}。")
        finding = {"id": group["id"] + "-" + action, "kind": status, "requirement": group["id"],
                   "location": field, "basis": group["basis"], "observed": explained,
                   "impact": ("当前阶段的义务尚无法判定。" if actual is None else "当前阶段的义务已有证据显示不满足。"),
                   "action": action, "fix": group["remediation"][action]}
    return {"id": f"{group['id']}-{label}", "group": group["id"], "profile": group["profile"],
            "stage": group["stage"], "name": group["name"], "decision": status, "value": actual,
            "expected_condition": required, "evidence": evidence, "finding": finding,
            "eligibility": ("eligible" if status == "pass" else "blocked") if group["stage"] >= 5 else "not_assessed"}


def score(expected, observations):
    for row in observations:
        label = row["id"].rsplit("-", 1)[1]
        gold = expected[row["group"]][label]
        require(row["decision"] == gold["state"], row["id"])
        if gold["state"] == "pass":
            require(row["finding"] is None, row["id"])
        else:
            require(all(row["finding"][field] == gold[field] for field in ("action", "basis", "location", "fix")), row["id"])


def formal_report(rows, groups, candidate, record_id):
    family = rows[0]["profile"]
    profile, version, environment, claim = PROFILES[family]
    obligations, checks, findings = [], [], []
    for row in rows:
        index, group = groups[row["group"]]
        status = row["decision"]
        sufficient = status != "insufficient_evidence"
        reason = ("所示值满足冻结判据。" if status == "pass" else row["finding"]["observed"])
        obligations.append({"id": row["group"], "basis": group["basis"], "applicability": "required",
                            "reason": group["name"], "route": "planned",
                            "reference": f"{FOLDER}/matrix.json#/groups/{index}"})
        checks.append({"requirement": row["group"], "status": status, "evidence": row["evidence"], "reason": reason,
                       "evidence_sufficiency": {"status": "sufficient" if sufficient else "insufficient",
                                                "covered": group["name"], "reasoning": reason,
                                                "gaps": [] if sufficient else [row["finding"]["fix"]]}})
        if row["finding"]:
            findings.append(row["finding"])
    statuses = {row["decision"] for row in rows}
    decision = next((status for status in ("fail", "insufficient_evidence") if status in statuses), "pass")
    return {"schema_version": 1, "case_id": record_id, "profile": profile, "reviewer": "确定性实验回放",
            "scope": {"candidate": candidate, "standard": version, "environment": environment,
                      "claim": claim if len(rows) == 6 else "独立检查项： " + rows[0]["name"]},
            "scope_review": {"status": "complete", "reason": "按已冻结的实验项目义务和受审范围反查。",
                             "sources": sorted({item["basis"] for item in obligations}),
                             "frozen_plan": f"{LIVE}/capture-plan.json", "obligations": obligations},
            "checks": checks, "findings": findings, "evidence_conflicts": [], "decision": decision,
            "release_eligibility": "eligible" if decision == "pass" else "blocked", "release_authorization": None}


def stage_packets(rows, groups, observations):
    packets = {}
    live_sources = {
        "finance": [f"{LIVE}/finance-initial.json", f"{LIVE}/finance.json"],
        "booking": [f"{LIVE}/booking/initial.json", f"{LIVE}/booking/normal/trace.jsonl"],
        "slsa": [f"{LIVE}/slsa/initial.json", f"{LIVE}/slsa/retest-run/http/statement.headers"],
    }
    for family in PROFILES:
        phases = [row for row in rows if row["profile"] == family and row["id"].endswith("-a")]
        require([row["stage"] for row in phases] == list(range(1, 7)), f"missing profile stage: {family}")
        require(all(row["decision"] == "pass" for row in phases), f"positive chain failed: {family}")
        if family == "finance":
            candidate = observations[family]["current_sha"]
        elif family == "booking":
            candidate = read(HERE / "live/booking/normal/run.json")["candidateBefore"]["confirm.html"]
        else:
            candidate = observations[family]["consumer_sha"]
        packets[family] = {"stages": phases, "initial_finding_and_retest": live_sources[family],
                           "assessment": formal_report(phases, groups, candidate, family + "-complete")}
    return packets


def compare_orders(groups, observations, references):
    def evaluate(indices, labels):
        return sorted([assess(groups[index], index, label, observations, references)
                       for index in indices for label in labels], key=lambda row: row["id"])

    order = list(range(len(groups)))
    first = evaluate(order, "abc")
    second = evaluate(order, "abc")
    reversed_order = evaluate(reversed(order), "cba")
    require(first == second == reversed_order, "the same inputs produced unstable outcomes")
    return first


def validate(skill, reports):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=skill, text=True).strip()
    require(revision == SKILL and not subprocess.check_output(
        ["git", "diff", "HEAD", "--", "scripts", "SKILL.md", "references", "profiles"], cwd=skill),
        "Skill checkout differs from frozen revision")
    with TemporaryDirectory(dir=LAB) as name:
        record = Path(name) / "assessment.json"
        for report in reports:
            record.write_text(json_text(report), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(skill / "scripts/validate_assessment.py"), str(LAB),
                 "--record", record.relative_to(LAB).as_posix()], capture_output=True, text=True, check=False)
            require(result.returncode == 0, f"{report['case_id']}: {result.stderr}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("--packets", type=Path, help="new directory for the three complete profiles")
    parser.add_argument("--reports", type=Path, help="JSON file for all validated formal reports")
    args = parser.parse_args()
    matrix_path = freeze_file("matrix.json")
    groups = read(matrix_path)["groups"]
    expected = read(freeze_file("expected.json"))["groups"]
    freeze = read(HERE / "live/capture-plan.json")
    require(sha256(matrix_path.read_bytes()).hexdigest() == freeze["matrix_sha256"] and
            freeze["matrix_commit"] == FREEZE, "runtime capture used an unfrozen matrix")
    observations, references = recalculate_live()
    rows = compare_orders(groups, observations, references)
    score(expected, rows)
    lookup = {group["id"]: (index, group) for index, group in enumerate(groups)}
    packets = stage_packets(rows, lookup, observations)
    reports = [packet["assessment"] for packet in packets.values()]
    for row in rows:
        if row["stage"] >= 5:
            candidate = packets[row["profile"]]["assessment"]["scope"]["candidate"]
            if row["id"].endswith("-b") and row["profile"] == "finance":
                candidate = observations["finance"]["old_sha"]
            elif row["id"].endswith("-b") and row["profile"] == "booking":
                candidate = read(HERE / "live/booking/without-feedback/run.json")["candidateBefore"]["confirm.html"]
            reports.append(formal_report([row], lookup, candidate, row["id"]))
    validate(args.skill.resolve(), reports)
    if args.packets:
        args.packets.mkdir()
        for key, packet in packets.items():
            (args.packets / f"{key}.json").write_text(json_text(packet), encoding="utf-8")
    if args.reports:
        with args.reports.open("x", encoding="utf-8") as file:
            file.write(json_text(reports))
    print(json_text({"skill_commit": SKILL, "matrix_commit": FREEZE, "execution": observations,
                     "stable_orders": ["normal", "normal", "reversed"], "decision_counts": Counter(row["decision"] for row in rows),
                     "validated_reports": [report["case_id"] for report in reports], "cases": rows}), end="")


if __name__ == "__main__":
    main()
