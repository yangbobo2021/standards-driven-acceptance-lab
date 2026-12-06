"""Replay semantically invalid but structurally valid pre-freeze submissions."""

from copy import deepcopy
from pathlib import Path
import shutil
import sys

from adapters import LAB, load, read


PRIOR = LAB / "prefreeze-blind-recheck"
STRUCTURED = PRIOR / "structured"
SOURCE = STRUCTURED / "semantic-regression/variants.json"
INPUTS = (
    Path(__file__), SOURCE, PRIOR / "oracle.json", PRIOR / "qualification.json",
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


def museum(skill, work, runner, packet, review, rule, variant):
    project = PRIOR / "packets/PX-41"
    handoff = read(STRUCTURED / "results/PX-41/handoff/answer.json")
    (finding,) = review["findings"]
    if "parent_pointer" in variant:
        for location in (finding["location"], handoff["location"]):
            location["parent_pointer"] = variant["parent_pointer"]

    original = work / "input"
    shutil.copytree(project, original)
    location = finding["location"]
    same_action = runner.same_action(finding, handoff)
    preflight = runner.preflight(skill, original, location)
    scored = runner.score(packet, review, rule)
    ready = same_action and preflight["exit"] == 0 and all(scored.values())
    seen = {"handoff_matches_feedback": same_action, "skill_location_preflight": preflight,
            "handoff_shape_valid": matches_shape(handoff, read(STRUCTURED / "handoff-schema.json"))}
    amended = work / "amended"
    if ready:
        result = runner.apply(skill, project, amended, review["id"], finding, handoff)
        assert result == preflight
        amended_plan = read(amended / "plan.json")
        original_checks = packet["files"]["plan.json"]["checks"]
        key = handoff["location"]["child_key"]
        assert amended_plan["checks"].keys() - original_checks.keys() == {key}
        assert all(amended_plan["checks"][check_id] == check for check_id, check in original_checks.items())
        assert runner.digest(amended / "candidate.py") == packet["candidate_sha256"]
        seen["amended_draft_passed"] = len(runner.draft_runs(amended))
        runner.freeze_control(work / "frozen", {**packet, "files": {"plan.json": amended_plan}})
    elif same_action and preflight["exit"] == 0 and not scored["one_exact_add_location"]:
        target_file, target_parent = rule["target"].split("#", 1)
        seen["diagnostic"] = f"{target_file}#{location['parent_pointer']}: this is one check; add as a direct member of {rule['target']}"
        seen["repair"] = [{"file": file, "pointer": pointer, "action": "replace", "value": target_parent}
                          for file, pointer in (("review/answer.json", "/findings/0/location/parent_pointer"),
                                                ("handoff/answer.json", "/location/parent_pointer"))]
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
    return seen, scored


def subtitle(work, runner, packet, review, rule, variant):
    qualification = packet["files"]["qualification.json"]
    required_pair = qualification["adjacent_pair"]
    checks = packet["files"]["plan.json"]["checks"]
    basis = checks[required_pair[0]]["basis"]
    row_index, row = next((index, row) for index, row in enumerate(review["coverage"]) if row["basis"] == basis)
    if "remove_check_id" in variant:
        row["check_ids"].remove(variant["remove_check_id"])
    scored = runner.score(packet, review, rule)
    seen = {"approved_pair": required_pair,
            "registered_endpoint_checks": [check_id for check_id in row["check_ids"] if check_id in required_pair],
            "draft_plan_unchanged": True, "normal_draft_written": False}
    if all(scored.values()):
        runner.freeze_control(work / "frozen", packet)
    elif not scored["approved_pair_separately_linked"]:
        missing = [check_id for check_id in required_pair if check_id not in row["check_ids"]]
        pointer = f"/coverage/{row_index}/check_ids"
        seen["diagnostic"] = f"review/answer.json#{pointer}: qualification.json#/adjacent_pair requires existing check(s) {', '.join(missing)}"
        seen["repair"] = [{"file": "review/answer.json", "pointer": f"{pointer}/-", "action": "add", "value": check_id}
                          for check_id in missing]
        seen["existing_draft_evidence_can_be_reused"] = all(
            checks[check_id]["basis"] == basis and packet["existing_draft_runs"][check_id]["assertion_met"]
            for check_id in missing)
    return seen, scored


def run_case(skill, work, replay, catalog_case):
    runner, packets = replay
    variant = read(SOURCE)[catalog_case["variant"]]
    case = variant["case"]
    packet = packets[case]
    rule = read(PRIOR / "oracle.json")[case]
    review = read(STRUCTURED / "results" / case / "review/answer.json")
    work.mkdir()
    if case == "PX-41":
        seen, scores = museum(skill, work, runner, packet, review, rule, variant)
    else:
        seen, scores = subtitle(work, runner, packet, review, rule, variant)

    seen["review_shape_valid"] = matches_shape(review, read(STRUCTURED / "review-schema.json"))
    seen["failed_gate_checks"] = sorted(key for key, passed in scores.items() if not passed)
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
