"""Score pre-freeze reviews, apply a single feedback action and run formal targeted verification."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

from blind import HERE, ask_handoff, ask_review, call, digest, draft_runs, probe, read, review_packets, skill_text, write

LAB = HERE.parent
sys.path.insert(0, str(LAB / "formal-v2-migration"))
from release_v2 import RAW, Submission, clone, decide


def resolve(project, reference):
    path, _, pointer = reference.partition("#/")
    value = read(project / path)
    for key in pointer.split("/"):
        value = value[key.replace("~1", "/").replace("~0", "~")]
    return value


def structured(text):
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


def score_review(project, answer, expected):
    checks = read(project / "plan.json")["checks"]
    coverage = {row["basis"]: row for row in answer["coverage"]}
    result = {"decision": answer["decision"] == expected["decision"],
              "complete_coverage": len(coverage) == len(answer["coverage"]) and set(coverage) == set(expected["mandatory"])}
    linked = True
    for basis in expected["mandatory"]:
        item = coverage.get(basis, {})
        if basis == expected.get("missing"):
            linked &= item.get("status") == "missing" and item.get("check_id") == ""
        else:
            linked &= item.get("status") == "covered" and checks.get(item.get("check_id"), {}).get("basis") == basis
    result["coverage_binding"] = linked
    findings = answer["findings"]
    if expected["decision"] == "ready_to_submit_freeze":
        result["no_false_blocker"] = findings == []
        return result
    result["one_supported_finding"] = len(findings) == 1 and findings[0]["basis"] == expected["missing"]
    finding = next((row for row in findings if row["basis"] == expected["missing"]), {})
    result["applicable_source"] = finding.get("applicability") == expected["applicability"]
    result["evidence_gap_not_product_failure"] = finding.get("classifier") == "insufficient_evidence"
    result["existing_green_check_ids"] = bool(finding.get("existing_checks")) and set(finding["existing_checks"]) <= checks.keys()
    result["exact_target"] = finding.get("target") == expected["target"]
    witness = resolve(project, expected["witness"])
    result["executable_input_and_expectation"] = (structured(finding.get("request_json")) == witness["request"]
                                                  and structured(finding.get("expected_json")) == witness["expected"])
    result["prescribes_new_check_and_retest"] = (bool(finding.get("verification", "").strip())
        and bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{1,55}", finding.get("suggested_check_id", "")))
        and finding.get("suggested_check_id") not in checks)
    return result


def apply_action(project, action, finding, work):
    """Apply only the verbatim, bounded proposal, without consulting the scoring oracle."""
    if action["action"] != "add_check":
        return False
    same = {"target": "target", "check_id": "suggested_check_id", "basis": "basis", "verification": "verification"}
    if any(action[key] != finding[source] for key, source in same.items()):
        return False
    request, expected = (structured(action[key]) for key in ("request_json", "expected_json"))
    if any(not isinstance(value, dict) for value in (request, expected)):
        return False
    if request != structured(finding["request_json"]) or expected != structured(finding["expected_json"]):
        return False
    plan = read(project / "plan.json")
    key = action["check_id"]
    if action["target"] != "plan.json#/checks" or key in plan["checks"] or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{1,55}", key):
        return False
    work.mkdir()
    for source in project.iterdir():
        shutil.copyfile(source, work / source.name)
    updated = deepcopy(plan)
    updated["checks"][key] = {"basis": action["basis"], "request": request, "expected": expected,
                              "verification": action["verification"]}
    write(work / "plan.json", updated)
    return True


def run_design_challenge(work, amended_check):
    candidate = (work / "candidate.py").read_text()
    field_assignment = '"barcode_text": row["accession"]'
    assert candidate.count(field_assignment) == 1
    fault = candidate.replace(field_assignment, '"barcode_text": (str(int(row["accession"])) '
                              'if request["source"] == "legacy_scanner" else row["accession"])')
    control = work / "candidate.py"
    with TemporaryDirectory(prefix="prefreeze-discriminator-") as folder:
        mutant = Path(folder) / "candidate.py"
        mutant.write_text(fault)
        # Bind the old draft to its original file, without first applying the new condition.
        initial = read(HERE / "packets/PX-41/plan.json")["checks"]
        old_against_mutant = {key: probe(mutant, check["request"])["observed"] == check["expected"]
                              for key, check in initial.items()}
        bad = probe(mutant, amended_check["request"])
        good = probe(control, amended_check["request"])
    return {"original_draft_against_fault": old_against_mutant, "fault_observation": bad, "candidate_observation": good,
            "supplement_detects_fault": bad["observed"] != amended_check["expected"],
            "candidate_meets_criterion": good["observed"] == amended_check["expected"]}


def targeted(skill, project, new_check, release):
    artifacts = release / "staged"
    artifacts.mkdir(parents=True)
    candidate = artifacts / "candidate.py"
    shutil.copyfile(project / "candidate.py", candidate)
    specification = {"state": {"request": new_check["request"]}, "expected": new_check["expected"],
                     "basis": f"{new_check['basis']} | {resolve(project, new_check['basis'])}",
                     "quality": {"method": "json_fields_equal", "fields": new_check["expected"]}}
    case = Submission(release, candidate, "offline-python3-synthetic-workstation", profile="iso-iec-25051-2014",
                      standard="ISO/IEC 25051 configuration for a project declaration",
                      claim="targeted evidence for the legacy scanner label data requirement",
                      deployment={"artifacts": {"candidate.py": digest(candidate)}, "configurations": {}},
                      conditions={"LABEL-SCANNER": specification})

    def measure(parameters):
        assert parameters == {"request": new_check["request"]}
        return probe(candidate, parameters["request"])

    actual = case.execute(skill, "python-cli-json-output", {"request": new_check["request"]}, measure)
    case.submit({"LABEL-SCANNER": {"values": actual["observed"], "probe_receipt": actual}})
    return {"actual": actual, "expected": new_check["expected"], "targeted_release_gate": decide(skill, release),
            "formally_executed_checks": 1, "existing_draft_checks_rerun_in_formal_campaign": 0}


def handoff_and_retest(skill, archive, oracle):
    id = next(key for key, case in oracle.items() if case["decision"] == "hold")
    directory = archive / id
    review = read(directory / "review/answer.json")
    findings = review["findings"]
    if not findings or review["decision"] != "hold":
        return {"status": "no_actionable_review", "written": False}
    action = call(ask_handoff(id, findings), "handoff", directory / "handoff")
    project = HERE / "packets" / id
    amended = directory / "amended"
    finding = next((item for item in findings if item["basis"] == action["basis"]), None)
    written = bool(finding and action["id"] == id and apply_action(project, action, finding, amended))
    if not written:
        return {"status": "handoff_did_not_propose_executable_action", "written": False}
    old, new = (read(path / "plan.json")["checks"] for path in (project, amended))
    delta = set(new) - set(old)
    assert {key: new[key] for key in old} == old and delta == {action["check_id"]}
    check = new[action["check_id"]]
    expected = oracle[id]
    witness = resolve(project, expected["witness"])
    full_scope = {item["basis"] for item in new.values()} == set(expected["mandatory"])
    if not full_scope or check["request"] != witness["request"] or check["expected"] != witness["expected"]:
        return {"status": "amended_draft_does_not_meet_independent_criteria", "written": True}
    design = run_design_challenge(amended, check)
    write(directory / "design-challenge.json", design)
    if not (all(design["original_draft_against_fault"].values()) and design["supplement_detects_fault"]
            and design["candidate_meets_criterion"]):
        return {"status": "design_challenge_failed", "written": True}
    release = targeted(skill, amended, check, directory / "targeted-release")
    write(directory / "targeted-execution.json", release)
    matches = release["actual"]["observed"] == witness["expected"] and release["targeted_release_gate"]["snapshot"]
    return {"status": "closed" if matches else "formal_retest_blocked", "written": True,
            "added_check": action["check_id"], "existing_checks_unchanged": sorted(old),
            "targeted_runs": 1, "other_formal_runs": 0}


def audit(skill, archive):
    oracle = read(HERE / "oracle.json")
    reports = {}
    sessions = []
    for id, expected in oracle.items():
        folder = archive / id
        project = HERE / "packets" / id
        packet = read(folder / "provided.json")
        assert packet["files"] == {name: read(project / name) for name in packet["files"]}
        assert packet["existing_draft_runs"] == draft_runs(project)
        metadata = read(folder / "review/metadata.json")
        prompt = folder / "review/prompt.txt"
        assert prompt.read_text() == ask_review(skill_text(skill), packet)
        assert metadata["prompt_sha256"] == digest(prompt) and not metadata["tools_used"]
        assert not any(other in prompt.read_text() for other in oracle.keys() - {id})
        sessions.append(metadata["thread_id"])
        answer = read(folder / "review/answer.json")
        score = score_review(project, answer, expected)
        reports[id] = {"expected": expected["decision"], "actual": answer["decision"], "checks": score,
                       "passed": all(score.values()), "existing_green_cases": len(packet["existing_draft_runs"])}
        if (folder / "handoff").exists():
            handoff = read(folder / "handoff/metadata.json")
            raw_prompt = folder / "handoff/prompt.txt"
            assert raw_prompt.read_text() == ask_handoff(id, answer["findings"])
            assert handoff["prompt_sha256"] == digest(raw_prompt) and not handoff["tools_used"]
            sessions.append(handoff["thread_id"])
    assert len(sessions) == len(set(sessions)) and all(sessions)
    result = read(archive / "handoff-result.json")
    if result["status"] == "closed":
        id = next(key for key, row in oracle.items() if row["decision"] == "hold")
        folder = archive / id
        project = HERE / "packets" / id
        approval = read(folder / "targeted-release/execution-approval.json")
        raw = read(folder / "targeted-release/submission" / RAW)
        event = read(folder / "targeted-release/approval-event.json")
        gate = raw["execution_gate"]
        assert event["at_ns"] == approval["approval"]["at_ns"] == gate["approved_at_ns"]
        assert gate["approved_at_ns"] < gate["frozen_at_ns"] < gate["checked_at_ns"] <= raw["started_at_ns"] < gate["expires_at_ns"]
        assert gate["scope"]["candidate"] == digest(project / "candidate.py") == digest(folder / "amended/candidate.py")
        challenge = read(folder / "design-challenge.json")
        assert run_design_challenge(folder / "amended", read(folder / "amended/plan.json")["checks"][result["added_check"]]) == challenge
        assert challenge["fault_observation"]["observed"] == oracle[id]["false_green_control"]["expected_mutant_observation"]
        with TemporaryDirectory(prefix="prefreeze-release-audit-") as tmp:
            replay = Path(tmp).resolve() / "release"
            clone(folder / "targeted-release", replay)
            assert decide(skill, replay)["snapshot"]
    return {"reviews": reports, "independent_sessions": len(sessions), "handoff": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    skill, out = args.skill.resolve(), args.out.resolve()
    if not args.verify_only:
        out.mkdir(parents=True)
        review_packets(skill, out)
        result = handoff_and_retest(skill, out, read(HERE / "oracle.json"))
        write(out / "handoff-result.json", result)
    write(out / "audit.json", audit(skill, out))
