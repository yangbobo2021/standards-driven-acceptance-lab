"""Run cross-candidate booking reuse through the formal release validator."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
PRIOR = LAB / "booking-iteration-delivery"
sys.path.insert(0, str(PRIOR))
from iteration import (APPROVAL, BASE, KEYBOARD, NEW_LINE, OLD_LINE, STALE, assemble, binding_fixture,
                       capture, clone, digest, gate, impact, plan, read, stale_file, stale_run, unit, write)
from develop import observe, path_values

METHOD = "static_html_download_prefix_v1"
IMPACT_FILE = "review/keyboard-impact.json"
IMPACT_REF = IMPACT_FILE + "#/conditions/keyboard"
PREVIOUS = "evidence/artifacts/previous.html"
CURRENT = "evidence/artifacts/current.html"
MUTATION = (b'["slot", "details", "confirm", "done"]', b'["slot", "confirm", "details", "done"]')
EXPECTED = {
    "baseline": None,
    "receipt-only": None,
    "missing-impact-artifact": "independently pin both impact artifacts",
    "unapproved-reviewer": "impact evidence must match the independent reviewer",
    "wrong-impact-run": "impact evidence must match the independent reviewer, condition, original run",
    "contract-disallows": "independent quality contract must allow",
    "keyboard-changed": "actual candidate bytes changed outside the allowed download text prefix",
    "old-receipt-run": "original observation must match",
    "old-receipt-file": "produced artifact bytes differ from the approved assertion",
    "altered-keyboard-trace": "original observation does not meet the independent requirement",
}


def action_approval(release, matrix):
    approval = read(release / APPROVAL)
    key = matrix[KEYBOARD]["id"]
    return approval, approval["obligations"]["W-PATH"]["conditions"][key]["run_binding"]


def approve_impact(release, old, new, matrix):
    root = release / "submission"
    approved, binding = action_approval(release, matrix)
    source = digest(old)
    binding["reuse"] = {"method": METHOD, "source_candidate": source, "impact": IMPACT_REF}
    condition = matrix[KEYBOARD]
    report = {"id": condition["id"], "requirement": condition["requirement"], "state": condition["state"],
              "method": METHOD, "reviewer": approved["independent_reviewer"], "source_candidate": source,
              "target_candidate": digest(new), "environment": approved["scope"]["environment"],
              "previous_artifact": PREVIOUS, "current_artifact": CURRENT,
              "original": binding["original"], "run_id": binding["run_id"]}
    (root / PREVIOUS).parent.mkdir()
    shutil.copyfile(old, root / PREVIOUS)
    shutil.copyfile(new, root / CURRENT)
    write(root / IMPACT_FILE, {"conditions": {"keyboard": report}})
    for name in (PREVIOUS, CURRENT, IMPACT_FILE):
        approved["captures"][name] = digest(root / name)
    assessment = root / "review/assessment.json"
    record = read(assessment)
    next(check for check in record["checks"] if check["requirement"] == "W-PATH")["evidence"].append(IMPACT_REF)
    write(assessment, record)
    write(release / APPROVAL, approved)
    contract_path = release / "quality.json"
    contract = read(contract_path)
    contract["conditions"][condition["id"]]["cross_candidate_reuse"] = {"method": METHOD, "artifact": "booking.html"}
    write(contract_path, contract)


def capture_receipts(skill, folder, candidate, matrix):
    keyboard = BASE / "executions" / KEYBOARD
    sources = {KEYBOARD: keyboard}
    captures = {KEYBOARD: read(keyboard / "result.json")}
    for label, rule in matrix.items():
        if label != KEYBOARD:
            captures[label] = capture(skill, folder, candidate, label, rule)
            sources[label] = folder / "executions" / label
    return captures, sources


def fault(release, matrix, case):
    root = release / "submission"
    approved, binding = action_approval(release, matrix)
    if case == "contract-disallows":
        contract = read(release / "quality.json")
        contract["conditions"][matrix[KEYBOARD]["id"]].pop("cross_candidate_reuse")
        write(release / "quality.json", contract)
        return
    if case == "altered-keyboard-trace":
        name = binding["original"].partition("#")[0]
        document = read(root / name)
        document["W-PATH"]["data"]["pages"][1] = "incorrect"
    else:
        name = IMPACT_FILE
        document = read(root / name)
        row = document["conditions"]["keyboard"]
        if case == "missing-impact-artifact":
            row.pop("previous_artifact")
        elif case == "unapproved-reviewer":
            row["reviewer"] = approved["submitted_by"]
        elif case == "wrong-impact-run":
            row["run_id"] = next(run for run in approved["runs"] if run != binding["run_id"])
    write(root / name, document)
    approved["captures"][name] = digest(root / name)
    write(release / APPROVAL, approved)


def decision(skill, release):
    case = release.parent.name
    result = gate(skill, release)
    message = EXPECTED[case]
    assert result["exit_code"] == int(message is not None), result
    if message is not None:
        assert message in result["stderr"], result
    return result


def verify(skill, archive):
    from tempfile import TemporaryDirectory

    results = read(archive / "results.json")
    assert set(results["decisions"]) == set(EXPECTED)
    old = BASE / "final/release"
    passing = archive / "receipt-only/release"
    changed = archive / "keyboard-changed/release"
    rules = plan(read(archive / "requirements.json"))
    approval, binding = action_approval(passing, rules)
    _, original_binding = action_approval(old, rules)
    assert {field: value for field, value in binding.items() if field != "reuse"} == original_binding
    direct_evidence = binding["original"].partition("#")[0]
    for path in (direct_evidence, binding["instruction"], "execution/keyboard-ci/frozen-plan.json"):
        assert (passing / "submission" / path).read_bytes() == (old / "submission" / path).read_bytes()
    authorization = binding["execution_approval"]["file"]
    assert (passing / authorization).read_bytes() == (old / authorization).read_bytes()
    origin = read(passing / "submission" / direct_evidence)
    assert origin["candidate"] == binding["reuse"]["source_candidate"] != approval["scope"]["candidate"]
    assert digest(passing / "verified/payload/booking.html") == approval["scope"]["candidate"]
    for case, release in (("receipt-only", passing), ("keyboard-changed", changed)):
        executions = archive / case / "executions"
        assert {path.name for path in executions.iterdir()} == rules.keys() - {KEYBOARD}
        for directory in executions.iterdir():
            result = read(directory / "result.json")
            receipt = read(directory / "submission" / result["receipt"])
            guard = receipt["execution_gate"]
            assert result["native_calls"] == 1
            assert guard["approved_at_ns"] < guard["frozen_at_ns"] <= guard["checked_at_ns"] <= receipt["started_at_ns"]
            checksum = digest(directory / "submission" / result["original"]["artifact"])
            assert checksum == rules[directory.name]["expected"]["sha256"]
            assert receipt["candidate"] == digest(release / "staged/booking.html")
    actual = read(archive / "keyboard-changed/keyboard-diagnostic.json")
    assert path_values(actual["browser"]) == actual["observed"] != rules[KEYBOARD]["expected"]
    with TemporaryDirectory() as directory:
        scratch = Path(directory).resolve()
        for case, recorded in results["decisions"].items():
            release = scratch / case / "release"
            clone(archive / case / "release", release)
            fresh = binding_fixture.formal(skill, release)
            assert fresh == recorded == read(archive / case / "result.json"), (case, fresh)
    return {"exit_codes": {case: result["exit_code"] for case, result in results["decisions"].items()},
            "old_keyboard_run": binding["run_id"], "old_candidate": origin["candidate"],
            "new_candidate": approval["scope"]["candidate"], "keyboard_evidence_unchanged_bytes": True,
            "formal_keyboard_runs_receipt_only": 0, "formal_receipt_runs_receipt_only": 3,
            "changed_keyboard_route": actual["observed"]["/pages"], "audit_browser_invocations": 0}


def experiment(skill, archive):
    revision = subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip()
    assert not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"])
    baseline = archive / "baseline/release"
    clone(BASE / "final/release", baseline)
    outcomes = {"baseline": decision(skill, baseline)}
    old = baseline / "staged/booking.html"
    requirement_file = archive / "requirements.json"
    shutil.copyfile(PRIOR / "runs/requirements.json", requirement_file)
    requirements = read(requirement_file)
    old_requirements = read(baseline / "submission/sources/booking.json")
    matrix = plan(requirements)
    red = unit(archive, "red", old, requirement_file)
    candidate = archive / "receipt-only/booking.html"
    candidate.parent.mkdir()
    candidate.write_bytes(old.read_bytes().replace(OLD_LINE, NEW_LINE, 1))
    green = unit(archive, "green", candidate, requirement_file)
    analysis = impact(archive, old, candidate, old_requirements, requirements, matrix)
    selected_run, run_inputs = capture_receipts(skill, candidate.parent, candidate, matrix)
    passing = assemble(archive, "receipt-only", candidate, requirements, matrix, selected_run, run_inputs, analysis)
    approve_impact(passing, old, candidate, matrix)
    outcomes["receipt-only"] = decision(skill, passing)

    changed = archive / "keyboard-changed/booking.html"
    changed.parent.mkdir()
    assert candidate.read_bytes().count(MUTATION[0]) == 1
    changed.write_bytes(candidate.read_bytes().replace(*MUTATION, 1))
    trace = observe(changed, None)
    assert path_values(trace) != matrix[KEYBOARD]["expected"]
    write(changed.parent / "keyboard-diagnostic.json", {"candidate": digest(changed), "browser": trace,
                                                        "observed": path_values(trace), "purpose": "diagnostic only"})
    changed_run, changed_inputs = capture_receipts(skill, changed.parent, changed, matrix)
    claimed = {"reviewer": analysis["reviewer"], "candidate": digest(changed), "previous_candidate": digest(old),
               "claim": "keyboard unchanged", "purpose": "fault injection"}
    release = assemble(archive, "keyboard-changed", changed, requirements, matrix, changed_run, changed_inputs, claimed)
    approve_impact(release, old, changed, matrix)
    outcomes["keyboard-changed"] = decision(skill, release)

    for case in EXPECTED.keys() - outcomes.keys():
        release = archive / case / "release"
        if case == "old-receipt-run":
            stale_run(passing, release, matrix[STALE]["id"])
        elif case == "old-receipt-file":
            stale_file(passing, release)
        else:
            clone(passing, release)
            fault(release, matrix, case)
        outcomes[case] = decision(skill, release)
    ordered = {case: outcomes[case] for case in EXPECTED}
    write(archive / "results.json", {"skill_revision": revision, "tdd_failures": [red, green], "decisions": ordered})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    skill, archive = args.skill.resolve(), args.archive.resolve()
    if not args.verify_only:
        experiment(skill, archive)
    write(archive / "audit.json", verify(skill, archive))
