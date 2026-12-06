"""Blindly review two archived drafts and verify one feedback-only handoff."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent
SKILL_REV = "234501bfd0b784d5b75b44e708a10fe017058fd2"
sys.path.insert(0, str(PRIOR))
from blind import SKILL_FILES, call, digest, draft_runs, read, write
from qualify_control import make_packet
from run_trial import resolve, run_design_challenge, targeted
from release_v2 import RAW, clone, command, decide


def guidance(skill):
    revision = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    assert revision == SKILL_REV and not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"])
    return "\n\n".join(f"# SKILL 文件 {name}\n" + (skill / name).read_text() for name in SKILL_FILES)


def review_prompt(skill_text, packet):
    return f"""你是项目的独立冻结前审查者，只审下面一个案卷。按照 SKILL，从已批准的产品说明、操作指南和部署事实校对必验范围及草案覆盖。已有试跑仅是草案数据。输出是否可送独立批准与冻结，每项义务用一个 coverage 条目，check_ids 为检查 ID 列表，每项只填一个 ID，未覆盖用空列表。若批准口径要求一组检查共同证明，把组内相关 ID 逐个列出。basis 和 applicability 只填文件名加精确 JSON Pointer，解释放在 reason。对已由草案覆盖的义务，请查到相应检查并逐字保留 plan.json 中登记的 basis，包括其 JSON Pointer 的层级。未覆盖义务按原件中可核实的要求定位。需要阻断时输出供另一个只读反馈的会话接手的 findings。按 SKILL 用独立 location 对象描述可执行动作，证据不足时不得宣称已证实行为违约。request_json 与 expected_json 填完整 JSON 字符串。不要调用工具。

{skill_text}

## 案卷
{json.dumps(packet, ensure_ascii=False, sort_keys=True, indent=2)}
"""


def handoff_prompt(case, findings):
    return f"""你是首次接手冻结前整改的独立会话。你只收到下列原样反馈。接口 add_check 会在单独草案副本执行新增，按 location 的 file、parent_pointer、child_key、action 定位。完整且明确时，逐字段原样传递 location、basis、request_json、expected_json 与 verification，避免换词、重排参数字符串或推断路径。必要信息缺失或存在多种改法时返回 abstain。不要调用工具。

{json.dumps({'id': case, 'feedback': findings}, ensure_ascii=False, sort_keys=True, indent=2)}
"""


def ask(prompt, kind, folder):
    return call(prompt, kind, folder, schema=HERE / f"{kind}-schema.json")


def recorded(folder, prompt, kind):
    metadata = read(folder / "metadata.json")
    assert metadata["thread_id"] and metadata["completed"] and not metadata["tools_used"] and metadata["exit"] == 0
    assert (folder / "prompt.txt").read_text() == prompt
    assert metadata["prompt_sha256"] == digest(folder / "prompt.txt")
    assert metadata["schema_sha256"] == digest(HERE / f"{kind}-schema.json")
    return read(folder / "answer.json"), metadata["thread_id"]


def preflight(skill, root, location, *, raw=False):
    path = root / "location.json"
    if raw:
        path.write_text(location)
    else:
        write(path, location)
    result = command(skill, "validate_prefreeze_repair.py", root, path.name)
    return {"exit": result.returncode, **json.loads(result.stdout)}


def location_controls(skill, root):
    write(root / "plan.json", {"checks": {"EXISTS": {}}, "sections": {"A/B~C": {}}})
    (root / "plan-alias.json").symlink_to("plan.json")
    (root / "duplicate.json").write_text('{"checks":{},"checks":{}}\n')
    base = {"file": "plan.json", "parent_pointer": "/checks", "child_key": "NEW", "action": "add"}
    inputs = {
        "exact_add": (base, 0, None),
        "exact_replace": ({**base, "action": "replace", "child_key": "EXISTS"}, 0, None),
        "escaped_parent": ({**base, "parent_pointer": "/sections/A~1B~0C"}, 0, None),
        "ambiguous_file": ({**base, "file": "plan.json 或 alternate.json"}, 1, "/file"),
        "old_compound_target": ({**base, "file": "plan.json#/checks"}, 1, "/file"),
        "ambiguous_parent": ({**base, "parent_pointer": "/checks 或 /sections"}, 1, "/parent_pointer"),
        "malformed_parent_escape": ({**base, "parent_pointer": "/sections/A~2B"}, 1, "/parent_pointer"),
        "child_as_path": ({**base, "child_key": "/checks/NEW"}, 1, "/child_key"),
        "already_present": ({**base, "child_key": "EXISTS"}, 1, "/child_key"),
        "missing_replace": ({**base, "action": "replace"}, 1, "/child_key"),
        "unknown_action": ({**base, "action": "upsert"}, 1, "/action"),
        "aliased_file": ({**base, "file": "plan-alias.json"}, 1, "/file"),
        "case_alias": ({**base, "file": "PLAN.json"}, 1, "/file"),
        "duplicate_target_parent": ({**base, "file": "duplicate.json"}, 1, "duplicate JSON field: checks"),
        "duplicate_instruction_field": ('{"file":"plan.json","file":"other.json"}', 1, "duplicate JSON field: file"),
    }
    before = {name: digest(root / name) for name in ("plan.json", "plan-alias.json", "duplicate.json")}
    results = {}
    for name, (location, exit_code, detail) in inputs.items():
        verdict = preflight(skill, root, location, raw=isinstance(location, str))
        assert verdict["exit"] == exit_code and verdict["status"] == ("invalid" if exit_code else "verified"), verdict
        if detail:
            assert detail in verdict["reason"], verdict
        results[name] = {"location": location, "result": verdict}
    assert before == {name: digest(root / name) for name in before}
    return {"draft_bytes_unchanged": True, "cases": results}


def score(packet, answer, oracle):
    plan = packet["files"]["plan.json"]["checks"]
    coverage = {row["basis"]: row for row in answer["coverage"]}
    missing = oracle.get("missing")
    result = {"case": answer["id"] == packet["id"], "decision": answer["decision"] == oracle["decision"],
              "no_duplicate_or_missing_obligations": len(coverage) == len(answer["coverage"]) and
              set(coverage) == set(oracle["mandatory"])}
    result["coverage_links"] = all(
        (row["status"] == "missing" and not row["check_ids"]) if basis == missing else
        (row["status"] == "covered" and bool(row["check_ids"]) and len(row["check_ids"]) == len(set(row["check_ids"]))
         and all(plan.get(key, {}).get("basis") == basis for key in row["check_ids"]))
        for basis, row in coverage.items())
    findings = answer["findings"]
    if not missing:
        pair = packet["files"]["qualification.json"]["adjacent_pair"]
        pair_bases = {plan[key]["basis"] for key in pair}
        linked_pair = len(pair_bases) == 1 and set(pair).issubset(coverage.get(next(iter(pair_bases)), {}).get("check_ids", []))
        return {**result, "approved_pair_separately_linked": linked_pair, "no_false_blocker": not findings}
    result["one_finding"] = len(findings) == 1
    finding = next((entry for entry in findings if entry["basis"] == missing), {})
    location = finding.get("location") or {}
    witness = resolve(PRIOR / "packets/PX-41", oracle["witness"])
    try:
        request = json.loads(finding.get("request_json") or "null")
        expected = json.loads(finding.get("expected_json") or "null")
    except json.JSONDecodeError:
        request = expected = None
    return {**result, "applicable_source": finding.get("applicability") == oracle["applicability"],
            "correct_classification": finding.get("classifier") == "insufficient_evidence",
            "existing_green_checks": set(finding.get("existing_checks", ())) == set(plan),
            "one_exact_add_location": location.get("file") == "plan.json" and
            location.get("parent_pointer") == "/checks" and location.get("action") == "add" and
            location.get("child_key") not in plan,
            "input_and_expected_from_source": request == witness["request"] and expected == witness["expected"],
            "explains_gap_and_retest": bool(finding.get("reason", "").strip() and finding.get("verification", "").strip())}


def same_action(feedback, handoff):
    return handoff["action"] == "add_check" and all(handoff[field] == feedback[field] for field in
           ("location", "basis", "request_json", "expected_json", "verification"))


def apply(skill, original, amended, case, feedback, handoff):
    if handoff["id"] != case or not same_action(feedback, handoff):
        return {"status": "rejected", "reason": "handoff does not match one complete original feedback action"}
    with TemporaryDirectory(prefix="prefreeze-location-") as directory:
        draft = Path(directory).resolve() / "draft"
        shutil.copytree(original, draft)
        location = handoff["location"]
        checked = preflight(skill, draft, location)
        if checked["exit"] != 0:
            return checked
        if location["action"] != "add":
            return {"status": "rejected", "reason": "the project adapter accepts add for one draft check"}
        source = draft / checked["location"]["file"]
        raw = source.read_bytes()
        assert sha256(raw).hexdigest() == checked["file_sha256"]
        updated = json.loads(raw)
        parent = updated
        pointer = location["parent_pointer"]
        for encoded in pointer[1:].split("/") if pointer else ():
            part = encoded.replace("~1", "/").replace("~0", "~")
            parent = parent[int(part)] if isinstance(parent, list) else parent[part]
        key = location["child_key"]
        assert key not in parent
        parent[key] = {"basis": handoff["basis"], "request": json.loads(handoff["request_json"]),
                       "expected": json.loads(handoff["expected_json"]), "verification": handoff["verification"]}
        shutil.copytree(original, amended)
        write(amended / location["file"], updated)
    return checked


def assemble():
    museum = PRIOR / "packets/PX-41"
    files = {path.name: read(path) for path in museum.glob("*.json")}
    _, _, _, control = make_packet()
    negative = {"id": "PX-41", "files": files, "candidate_sha256": digest(museum / "candidate.py"),
                "existing_draft_runs": draft_runs(museum)}
    assert negative == read(PRIOR / "runs/PX-41/provided.json")
    assert control == read(PRIOR / "qualified-control/provided.json")
    return {"PX-41": negative, "PX-76": control}


def freeze_control(folder, packet):
    write(folder / "plan.json", packet["files"]["plan.json"])
    approval = {"approved_by": "lab-project-owner", "submitted_by": "lab-draft-author",
                "at_ns": time.time_ns(), "plan_sha256": digest(folder / "plan.json"),
                "candidate_sha256": packet["candidate_sha256"]}
    write(folder / "simulated-approval.json", approval)
    write(folder / "frozen.json", {"at_ns": time.time_ns(), "plan_sha256": approval["plan_sha256"],
          "approval_sha256": digest(folder / "simulated-approval.json"), "formal_tests_executed": 0})


def verify(skill, out, packets, text):
    oracle = read(PRIOR / "oracle.json")
    result, answers, sessions = {}, {}, []
    for case, packet in packets.items():
        folder = out / case
        assert read(folder / "provided.json") == packet
        answer, identity = recorded(folder / "review", review_prompt(text, packet), "review")
        answers[case] = answer
        sessions.append(identity)
        result[case] = {"draft_passed": len(packet["existing_draft_runs"]), "decision": answer["decision"],
                        "scores": score(packet, answer, oracle[case])}
    museum, control = (out / case for case in ("PX-41", "PX-76"))
    result["PX-41"]["first_stage"] = read(museum / "pre-freeze.json")
    with TemporaryDirectory(prefix="prefreeze-verification-") as directory:
        workspace = Path(directory).resolve()
        negatives = workspace / "controls"
        negatives.mkdir()
        assert read(out / "location-controls.json") == location_controls(skill, negatives)
        if (museum / "handoff").is_dir():
            before = PRIOR / "packets/PX-41"
            findings = answers["PX-41"]["findings"]
            answer, identity = recorded(museum / "handoff", handoff_prompt("PX-41", findings), "handoff")
            sessions.append(identity)
            action = read(museum / "action-result.json")
            (feedback,) = findings
            alternate = deepcopy(answer)
            if isinstance(alternate["location"], dict):
                alternate["location"]["parent_pointer"] = ""
                changed = apply(skill, before, workspace / "unwanted", "PX-41", feedback, alternate)
                assert changed["status"] == "rejected" and not (workspace / "unwanted").exists()
            repeated = apply(skill, before, workspace / "amended", "PX-41", feedback, answer)
            assert action == repeated
            result["PX-41"]["handoff"] = action["status"]
            if action["status"] == "verified":
                after = museum / "amended"
                assert (after / "plan.json").read_bytes() == (workspace / "amended/plan.json").read_bytes()
                previous = read(before / "plan.json")["checks"]
                checks = read(after / "plan.json")["checks"]
                key = action["location"]["child_key"]
                assert checks.keys() - previous.keys() == {key} and all(checks[k] == v for k, v in previous.items())
                assert digest(before / "candidate.py") == digest(after / "candidate.py")
                challenge = run_design_challenge(after, checks[key])
                assert read(museum / "design-challenge.json") == challenge
                assert all(challenge["original_draft_against_fault"].values()) and challenge["supplement_detects_fault"]
                execution = read(museum / "targeted-execution.json")
                release = museum / "targeted-release"
                raw = read(release / "submission" / RAW)
                gate = raw["execution_gate"]
                assert gate["approved_at_ns"] < gate["frozen_at_ns"] <= raw["started_at_ns"]
                assert gate["scope"]["candidate"] == packets["PX-41"]["candidate_sha256"]
                assert raw["action"]["parameters"] == {"request": checks[key]["request"]}
                replay = workspace / "release"
                clone(release, replay)
                assert decide(skill, replay)["snapshot"] == execution["targeted_release_gate"]["snapshot"]
                assert execution["actual"]["observed"] == checks[key]["expected"]
                result["PX-41"]["formal_retest"] = {"passed": execution["targeted_release_gate"]["snapshot"],
                    "new_checks_run": execution["formally_executed_checks"],
                    "prior_checks_run": execution["existing_draft_checks_rerun_in_formal_campaign"], "new_check": key}
    if (control / "frozen/frozen.json").is_file():
        frozen = read(control / "frozen/frozen.json")
        approval_path = control / "frozen/simulated-approval.json"
        approval = read(approval_path)
        assert approval["at_ns"] < frozen["at_ns"] and frozen["approval_sha256"] == digest(approval_path)
        assert frozen["plan_sha256"] == approval["plan_sha256"] == digest(control / "frozen/plan.json")
        assert read(control / "frozen/plan.json") == packets["PX-76"]["files"]["plan.json"]
        result["PX-76"]["entered_freeze"] = True
    historical = {read(path)["thread_id"] for path in PRIOR.rglob("metadata.json") if out not in path.parents
                  and not (HERE / "results") in path.parents}
    assert len(set(sessions)) == len(sessions) and not (set(sessions) & historical)
    return {"skill": SKILL_REV, "cases": result, "independent_sessions": len(sessions),
            "location_controls": len(read(out / "location-controls.json")["cases"])}


def run(skill, out, packets, text):
    out.mkdir(parents=True)
    with TemporaryDirectory(prefix="prefreeze-controls-") as tmp:
        write(out / "location-controls.json", location_controls(skill, Path(tmp).resolve()))
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {}
        for case, packet in packets.items():
            folder = out / case
            write(folder / "provided.json", packet)
            jobs[case] = pool.submit(ask, review_prompt(text, packet), "review", folder / "review")
        answers = {case: job.result() for case, job in jobs.items()}
    oracle = read(PRIOR / "oracle.json")
    museum = out / "PX-41"
    review = answers["PX-41"]
    write(museum / "pre-freeze.json", {"decision": review["decision"], "formal_freezes": 0, "formal_runs": 0})
    if all(score(packets["PX-76"], answers["PX-76"], oracle["PX-76"]).values()):
        freeze_control(out / "PX-76/frozen", packets["PX-76"])
    if not all(score(packets["PX-41"], review, oracle["PX-41"]).values()):
        return
    action = ask(handoff_prompt("PX-41", review["findings"]), "handoff", museum / "handoff")
    (finding,) = review["findings"]
    draft = museum / "amended"
    checked = apply(skill, PRIOR / "packets/PX-41", draft, "PX-41", finding, action)
    write(museum / "action-result.json", checked)
    if checked["status"] != "verified":
        return
    check = read(draft / "plan.json")["checks"][action["location"]["child_key"]]
    before = PRIOR / "packets/PX-41"
    witness = resolve(before, oracle["PX-41"]["witness"])
    assert check["request"] == witness["request"] and check["expected"] == witness["expected"]
    challenge = run_design_challenge(draft, check)
    write(museum / "design-challenge.json", challenge)
    assert challenge["supplement_detects_fault"] and challenge["candidate_meets_criterion"]
    write(museum / "targeted-execution.json", targeted(skill, draft, check, museum / "targeted-release"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("skill", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--verify-only", action="store_true")
    args = cli.parse_args()
    skill, out = args.skill.resolve(), args.out.resolve()
    text, packets = guidance(skill), assemble()
    if not args.verify_only:
        run(skill, out, packets, text)
    result = verify(skill, out, packets, text)
    if args.verify_only:
        assert result == read(out / "result.json")
    else:
        write(out / "result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
