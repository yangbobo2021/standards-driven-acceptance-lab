"""Replay the original pre-freeze cases through the Skill's formal checker."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

from adapters import LAB, load, read, write


PRIOR = LAB / "prefreeze-blind-recheck"
STRUCTURED = PRIOR / "structured"
SOURCE = STRUCTURED / "semantic-regression/variants.json"
APPROVALS = STRUCTURED / "formal-gate"
INPUTS = (
    Path(__file__), SOURCE, PRIOR / "oracle.json", PRIOR / "qualification.json",
    APPROVALS / "PX-41.json", APPROVALS / "PX-76.json",
    PRIOR / "control-complete-plan.json", PRIOR / "blind.py", PRIOR / "qualify_control.py", PRIOR / "run_trial.py",
    PRIOR / "runs/PX-41/provided.json", PRIOR / "qualified-control/provided.json",
    STRUCTURED / "run.py", STRUCTURED / "review-schema.json", STRUCTURED / "handoff-schema.json",
    *(STRUCTURED / "results" / path for path in (
        "PX-41/review/answer.json", "PX-41/handoff/answer.json", "PX-76/review/answer.json",
    )),
    *(path for case in ("PX-41", "PX-76") for path in sorted((PRIOR / "packets" / case).iterdir())
      if path.is_file()),
)


def matches_shape(value, schema):
    if "anyOf" in schema:
        return any(matches_shape(value, option) for option in schema["anyOf"])
    kind = schema["type"]
    if kind == "object":
        if not isinstance(value, dict):
            return False
        properties = schema["properties"]
        assert schema["additionalProperties"] is False and set(properties) == set(schema["required"])
        return value.keys() == properties.keys() and all(matches_shape(value[key], rule) for key, rule in properties.items())
    if kind == "array":
        return isinstance(value, list) and all(matches_shape(item, schema["items"]) for item in value)
    if kind == "null":
        return value is None
    assert kind == "string"
    return isinstance(value, str) and ("enum" not in schema or value in schema["enum"])


def open_replay():
    sys.path.insert(0, str(PRIOR))
    runner = load("archived_prefreeze_runner", STRUCTURED / "run.py")
    return runner, runner.assemble()


def gate(skill, runner, root, approval, *arguments, pinned=None):
    result = runner.command(skill, "validate_prefreeze.py", root, "review/answer.json",
                            "--approval", approval, "--approval-sha256", pinned or runner.digest(approval), *arguments)
    return {"exit": result.returncode, **json.loads(result.stdout)}


def freeze(skill, work, runner, root, approval, packet):
    result = gate(skill, runner, root, approval)
    if result["status"] == "ready_for_freeze":
        assert result["exit"] == 0 and result["issues"] == []
        assert result["approval_sha256"] == runner.digest(approval)
        assert result["review_sha256"] == runner.digest(root / "review/answer.json")
        for name, digest in result["plan_sha256"].items():
            assert digest == runner.digest(root / name)
        assert "plan.json" in result["plan_sha256"]
        runner.freeze_control(work / "frozen", {**packet, "files": {"plan.json": read(root / "plan.json")}})
    return result


def museum(skill, work, runner, packet, review, variant):
    project = PRIOR / "packets/PX-41"
    handoff = read(STRUCTURED / "results/PX-41/handoff/answer.json")
    (finding,) = review["findings"]
    if "parent_pointer" in variant:
        for location in (finding["location"], handoff["location"]):
            location["parent_pointer"] = variant["parent_pointer"]

    original = work / "input"
    shutil.copytree(project, original)
    (original / "review").mkdir()
    (original / "handoff").mkdir()
    write(original / "review/answer.json", review)
    write(original / "handoff/answer.json", handoff)
    approval = APPROVALS / "PX-41.json"
    location = finding["location"]
    same_action = runner.same_action(finding, handoff)
    preflight = runner.preflight(skill, original, location)
    checked = gate(skill, runner, original, approval, "--repair-index", 0, "--handoff", "handoff/answer.json")
    ready = checked["status"] == "ready_for_draft_edit"
    seen = {"handoff_matches_feedback": same_action, "skill_location_preflight": preflight,
            "handoff_shape_valid": matches_shape(handoff, read(STRUCTURED / "handoff-schema.json"))}
    amended = work / "amended"
    if ready:
        assert checked["exit"] == 0 and checked["plan_sha256"] == {"plan.json": runner.digest(original / "plan.json")}
        result = runner.apply(skill, project, amended, review["id"], finding, handoff)
        assert result == preflight
        amended_plan = read(amended / "plan.json")
        original_checks = packet["files"]["plan.json"]["checks"]
        key = handoff["location"]["child_key"]
        assert amended_plan["checks"].keys() - original_checks.keys() == {key}
        assert all(amended_plan["checks"][check_id] == check for check_id, check in original_checks.items())
        assert runner.digest(amended / "candidate.py") == packet["candidate_sha256"]
        seen["amended_draft_passed"] = len(runner.draft_runs(amended))
        revised = {**review, "decision": "ready_to_submit_freeze", "findings": []}
        revised = deepcopy(revised)
        row = next(item for item in revised["coverage"] if item["basis"] == finding["basis"])
        row.update(status="covered", check_ids=[key])
        (amended / "review").mkdir()
        write(amended / "review/answer.json", revised)
        seen["freeze_gate"] = freeze(skill, work, runner, amended, approval, packet)
    elif same_action and preflight["exit"] == 0:
        shadow = work / "diagnostic-only"
        assert runner.apply(skill, project, shadow, review["id"], finding, handoff) == preflight
        actual_checks = read(shadow / "plan.json")["checks"]
        original_checks = packet["files"]["plan.json"]["checks"]
        assert actual_checks.keys() == original_checks.keys()
        check = deepcopy(actual_checks["TAG-ORDER"])
        assert check.pop(location["child_key"])["basis"] == finding["basis"]
        assert check == original_checks["TAG-ORDER"]
        assert runner.digest(shadow / "candidate.py") == packet["candidate_sha256"]
        seen["isolated_probe"] = {"ordinary_checks_passed": len(runner.draft_runs(shadow)),
                                 "new_top_level_check_registered": False}

    assert (original / "plan.json").read_bytes() == (project / "plan.json").read_bytes()
    seen["normal_draft_written"] = amended.is_dir()
    seen["repair_gate"] = checked
    return seen


def subtitle(skill, work, runner, packet, review, variant):
    qualification = packet["files"]["qualification.json"]
    required_pair = qualification["adjacent_pair"]
    checks = packet["files"]["plan.json"]["checks"]
    basis = checks[required_pair[0]]["basis"]
    row = next(row for row in review["coverage"] if row["basis"] == basis)
    if "remove_check_id" in variant:
        row["check_ids"].remove(variant["remove_check_id"])
    root = work / "input"
    (root / "review").mkdir(parents=True)
    plan = deepcopy(packet["files"]["plan.json"])
    if variant.get("change_definition"):
        plan["checks"][variant["change_definition"]]["expected"] = {"cues": [{"text": "modified"}]}
    write(root / "plan.json", plan)
    write(root / "review/answer.json", review)
    approval = APPROVALS / "PX-76.json"
    if variant.get("swap_approval"):
        swapped = work / "swapped-approval.json"
        altered = read(approval)
        del altered["obligations"][basis]["CUT-NEXT-START"]
        write(swapped, altered)
        verdict = gate(skill, runner, root, swapped, pinned=runner.digest(approval))
    else:
        verdict = freeze(skill, work, runner, root, approval, packet)
    seen = {"approved_pair": required_pair,
            "registered_endpoint_checks": [check_id for check_id in row["check_ids"] if check_id in required_pair],
            "draft_plan_unchanged": plan == packet["files"]["plan.json"], "normal_draft_written": False,
            "freeze_gate": verdict}
    if "remove_check_id" in variant:
        key = variant["remove_check_id"]
        seen["existing_draft_evidence_can_be_reused"] = (
            checks[key]["basis"] == basis and packet["existing_draft_runs"][key]["assertion_met"])
    return seen


def run_case(skill, work, replay, catalog_case):
    runner, packets = replay
    variant = read(SOURCE)[catalog_case["variant"]]
    case = variant["case"]
    packet = packets[case]
    review = read(STRUCTURED / "results" / case / "review/answer.json")
    work.mkdir()
    if case == "PX-41":
        seen = museum(skill, work, runner, packet, review, variant)
    else:
        seen = subtitle(skill, work, runner, packet, review, variant)

    seen["review_shape_valid"] = matches_shape(review, read(STRUCTURED / "review-schema.json"))
    verdict = seen.get("freeze_gate") or seen["repair_gate"]
    issues = verdict.get("issues", [])
    seen["failed_gate_checks"] = [item["code"] for item in issues]
    seen["repair"] = [action for item in issues for action in item.get("repair", [])]
    seen["diagnostic"] = "\n".join([*(item["reason"] for item in issues), verdict.get("reason", "")]).strip()
    frozen = work / "frozen/frozen.json"
    seen["freeze_created"] = frozen.is_file()
    seen["formal_runs"] = 0
    if seen["freeze_created"]:
        receipt = read(frozen)
        approval = frozen.with_name("simulated-approval.json")
        assert receipt["approval_sha256"] == runner.digest(approval)
        assert read(approval)["at_ns"] < receipt["at_ns"]
        assert receipt["plan_sha256"] == read(approval)["plan_sha256"] == runner.digest(frozen.with_name("plan.json"))
        seen["formal_runs"] = receipt["formal_tests_executed"]
    seen["outcome"] = "frozen" if seen["freeze_created"] else "blocked-before-freeze"
    seen["draft_passed_before"] = len(packet["existing_draft_runs"])
    return seen
