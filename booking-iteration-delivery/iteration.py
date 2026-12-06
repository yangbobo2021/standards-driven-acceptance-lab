"""Exercise a receipt-only TDD iteration with the released Skill and real browser."""
import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
BASE = LAB / "booking-delivery-modes/runs/standard"
TDD = LAB / "booking-tdd-acceptance"
sys.path.insert(0, str(TDD))
from acceptance import APPROVAL, OBS, binding_fixture, capture, plan, prepare_release
from develop import digest, read, write

SKILL_REV = "c0af1a0cbecf094ffe6ab57ffc7fe188d29263e6"
BASE_REV = "bdbab43607b53d7513d95cdabcfee9cf192a0df2"
KEYBOARD = "keyboard-ci"
STALE = "booking-527"
OLD_LINE = b'  link.href = "data:text/plain," + encodeURIComponent(id);'
NEW_LINE = b'  link.href = "data:text/plain," + encodeURIComponent("Reservation: " + id);'
PREFIX = "Reservation: "


def require_skill(skill):
    assert subprocess.check_output(["git", "-C", str(skill), "rev-parse", "HEAD"], text=True).strip() == SKILL_REV
    assert not subprocess.check_output(["git", "-C", str(skill), "status", "--porcelain"])


def assert_baseline_file(path):
    ref = f"{BASE_REV}:{path.relative_to(LAB).as_posix()}"
    assert path.read_bytes() == subprocess.check_output(["git", "show", ref], cwd=LAB), path


def clone(source, destination):
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("verified"))


def unit(archive, phase, candidate, requirements_file):
    folder = archive / "development" / phase
    folder.mkdir(parents=True)
    shutil.copyfile(TDD / "receipt.test.cjs", folder / "receipt.test.cjs")
    shutil.copyfile(requirements_file, folder / "requirements.json")
    shutil.copyfile(candidate, folder / "booking.html")
    started = time.time_ns()
    result = subprocess.run(["node", "--test-reporter=tap", "receipt.test.cjs", "booking.html"],
                            cwd=folder, text=True, capture_output=True, check=False)
    stdout = result.stdout.replace(str(folder) + "/", "")
    write(folder / "result.json", {"exit_code": result.returncode, "stdout": stdout,
                                  "stderr": result.stderr.replace(str(folder) + "/", ""),
                                  "started_at_ns": started, "candidate": digest(candidate),
                                  "requirements_sha256": digest(requirements_file)})
    red = phase == "red"
    assert result.returncode == int(red) and "# tests 3" in stdout
    assert f"# fail {3 if red else 0}" in stdout
    if red:
        assert stdout.count("wrong booking in receipt bytes") == 3, stdout
        for sample in read(requirements_file)["W-KEY"]["samples"]:
            expected = sample["text"]
            assert f"expected: {expected!r}" in stdout and f"actual: {expected.removeprefix(PREFIX)!r}" in stdout
    return 3 if red else 0


def impact(archive, old, new, original, updated, matrix):
    assert old.read_bytes().count(OLD_LINE) == 1
    assert old.read_bytes().replace(OLD_LINE, NEW_LINE, 1) == new.read_bytes()
    assert original["W-PATH"] == updated["W-PATH"]
    assert matrix[KEYBOARD] == plan(original)[KEYBOARD]
    release = BASE / "final/release"
    approval = read(release / APPROVAL)
    rule = matrix[KEYBOARD]
    raw = release / "submission/evidence/keyboard-ci.json"
    trace = read(raw)["W-PATH"]
    assert digest(raw) == approval["captures"]["evidence/keyboard-ci.json"]
    assert {f"/{name}": value for name, value in trace["data"].items()} == rule["expected"]
    assert trace["state"] == rule["state"] and trace["candidate"] == digest(old)
    assert trace["environment"] == approval["scope"]["environment"]
    item = approval["obligations"]["W-PATH"]["conditions"][rule["id"]]["run_binding"]
    assert item["run_id"] == trace["run_id"]
    entry = {"reviewer": "lab-independent-change-reviewer", "reviewed_at_ns": time.time_ns(),
             "previous_release": BASE_REV, "previous_candidate": digest(old), "candidate": digest(new),
             "environment": trace["environment"], "unchanged": ["W-PATH"], "changed": ["W-KEY"],
             "reason": "The single byte patch changes the payload in a download URL for the fixed string IDs. "
                       "The page sequence, rendering, focus, handler, filename and link activation stay the same.",
             "scope": "Reuse proposed only for the old keyboard observation of pages and focus. "
                      "Download bytes require fresh approved runs from the new candidate.",
             "keyboard": {"run_binding": item, "original_sha256": digest(raw), "expected": rule["expected"],
                          "old_values_recomputed": trace["data"]}}
    write(archive / "impact-review.json", entry)
    return entry


def assemble(archive, tag, candidate, requirements, matrix, captures, sources, change):
    release = archive / tag / "release"
    with tempfile.TemporaryDirectory() as directory:
        staging = Path(directory)
        for label, source in sources.items():
            shutil.copytree(source, staging / "executions" / label)
        prepare_release(staging, release, candidate, requirements, matrix, captures)
    root = release / "submission"
    review_path = root / "review/assessment.json"
    record = read(review_path)
    approval = read(release / APPROVAL)
    observations = read(root / OBS)
    for label, run in captures.items():
        projection = observations["conditions"][matrix[label]["id"]]
        projection["candidate"] = run["original"]["candidate"]
    for check in record["checks"]:
        keyboard = check["requirement"] == "W-PATH"
        reason = ("Candidate comparison scopes the historical keyboard trace to unchanged path and focus." if keyboard
                  and captures[KEYBOARD]["original"]["candidate"] == change["previous_candidate"] else
                  "Condition confirmed in a controlled execution against the new candidate.")
        check["reason"] = reason
        check["evidence_sufficiency"].update(reasoning=reason, covered=check["requirement"])
        if keyboard:
            check["evidence"].append("review/impact-review.json")
    write(root / "review/impact-review.json", change)
    approval["captures"]["review/impact-review.json"] = digest(root / "review/impact-review.json")
    write(root / OBS, observations)
    approval["captures"][OBS] = digest(root / OBS)
    approval["approval_ref"] = f"booking-iteration-{tag}"
    write(release / APPROVAL, approval)
    write(review_path, record)
    return release


def reviewed_packet(source, destination, key):
    clone(source, destination)
    root = destination / "submission"
    approval = read(destination / APPROVAL)
    approved = approval["obligations"]["W-PATH"]["conditions"][key]
    observations = read(root / OBS)
    obs = observations["conditions"][key]
    original = approved["run_binding"]["original"]
    criterion = "Old trace meets the unchanged path and focus requirements under the scoped impact review."
    review_run = f"keyboard-impact-review-{time.time_ns()}"
    approval["runs"].remove(approved["run_binding"]["run_id"])
    approval["runs"].append(review_run)
    approved["run_binding"] = {"run_id": review_run, "observation": approved["run_binding"]["observation"]}
    approved.update(method="reviewed_evidence", criterion=criterion)
    approved.pop("expected")
    approved.pop("observation")
    approval["quality_evidence"].pop(key)
    obs.update(method="reviewed_evidence", criterion=criterion, decision="pass", run=review_run, run_id=review_run,
               candidate=approval["scope"]["candidate"], reviewer="lab-independent-change-reviewer", reason=criterion,
               evidence=[original, "review/impact-review.json"])
    obs.pop("observed")
    frozen = read(root / "plan.json")
    frozen["conditions"][key] = {"id": key, "requirement": "W-PATH", "state": approved["state"],
                                 "method": "reviewed_evidence", "criterion": criterion}
    write(root / "plan.json", frozen)
    write(root / OBS, observations)
    approval["frozen_plan"]["sha256"] = digest(root / "plan.json")
    approval["captures"][OBS] = digest(root / OBS)
    write(destination / APPROVAL, approval)


def stale_run(source, destination, key):
    clone(source, destination)
    old = BASE / "final/release"
    root = destination / "submission"
    approval = read(destination / APPROVAL)
    old_approval = read(old / APPROVAL)
    condition = approval["obligations"]["W-KEY"]["conditions"][key]
    old_binding = old_approval["obligations"]["W-KEY"]["conditions"][key]["run_binding"]
    approval["runs"].remove(condition["run_binding"]["run_id"])
    approval["runs"].append(old_binding["run_id"])
    condition["run_binding"] = deepcopy(old_binding)
    receipt = old_binding["original"].partition("#")[0]
    artifact = read(old / "submission" / receipt)["W-KEY"]["artifact"]
    freeze = str(Path(old_binding["instruction"]).with_name("frozen-plan.json"))
    for path in (receipt, artifact, old_binding["instruction"], freeze):
        shutil.copyfile(old / "submission" / path, root / path)
    permit = old_binding["execution_approval"]["file"]
    shutil.copyfile(old / permit, destination / permit)
    observations = read(root / OBS)
    observations["conditions"][key] = read(old / "submission" / OBS)["conditions"][key]
    write(root / OBS, observations)
    for path in (receipt, artifact, OBS):
        approval["captures"][path] = digest(root / path)
    write(destination / APPROVAL, approval)


def stale_file(source, destination):
    clone(source, destination)
    filename = "downloads/booking-527/receipt.txt"
    path = destination / "submission" / filename
    shutil.copyfile(BASE / "final/release/submission" / filename, path)
    approval = read(destination / APPROVAL)
    approval["captures"][filename] = digest(path)
    write(destination / APPROVAL, approval)


def gate(skill, release):
    result = binding_fixture.formal(skill, release)
    write(release.parent / "result.json", result)
    return result


def experiment(skill, archive):
    require_skill(skill)
    archive.mkdir(parents=True)
    old = BASE / "candidate/booking.html"
    old_release = BASE / "final/release"
    for file in old_release.rglob("*"):
        if file.is_file():
            assert_baseline_file(file)
    assert_baseline_file(old)
    assert_baseline_file(TDD / "receipt.test.cjs")
    baseline = archive / "BASE/release"
    clone(old_release, baseline)
    results = {"BASE": gate(skill, baseline)}
    assert results["BASE"]["exit_code"] == 0
    original = read(baseline / "submission/sources/booking.json")
    requirements = deepcopy(original)
    requirements["W-KEY"]["promise"] = "回执字节为 Reservation: 加空格后紧跟本次预约编号。"
    for sample in requirements["W-KEY"]["samples"]:
        sample["text"] = PREFIX + sample["text"]
    requirement_file = archive / "requirements.json"
    write(requirement_file, requirements)
    red = unit(archive, "red", old, requirement_file)
    candidate = archive / "candidate/booking.html"
    candidate.parent.mkdir()
    candidate.write_bytes(old.read_bytes().replace(OLD_LINE, NEW_LINE, 1))
    green = unit(archive, "green", candidate, requirement_file)
    matrix = plan(requirements)
    change = impact(archive, old, candidate, original, requirements, matrix)
    scopes = {"receipt_conditions": [rule["id"] for rule in matrix.values() if rule["requirement"] == "W-KEY"],
              "reuse_condition": matrix[KEYBOARD]["id"], "impact_sha256": digest(archive / "impact-review.json"),
              "candidate": digest(candidate), "requirements_sha256": digest(requirement_file)}
    write(archive / "intake.json", scopes)
    old_keyboard = BASE / "executions" / KEYBOARD
    assert_baseline_file(old_keyboard / "result.json")
    captures = {KEYBOARD: read(old_keyboard / "result.json")}
    sources = {KEYBOARD: old_keyboard}
    for label, rule in matrix.items():
        if label != KEYBOARD:
            captures[label] = capture(skill, archive, candidate, label, rule)
            sources[label] = archive / "executions" / label
    reuse = assemble(archive, "REUSE", candidate, requirements, matrix, captures, sources, change)
    results["REUSE"] = gate(skill, reuse)
    reviewed = archive / "REVIEW/release"
    reviewed_packet(reuse, reviewed, matrix[KEYBOARD]["id"])
    results["REVIEW"] = gate(skill, reviewed)
    positive = reuse
    new_keyboard = 0
    if results["REUSE"]["exit_code"] != 0:
        captures[KEYBOARD] = capture(skill, archive, candidate, KEYBOARD, matrix[KEYBOARD])
        sources[KEYBOARD] = archive / "executions" / KEYBOARD
        positive = assemble(archive, "FRESH", candidate, requirements, matrix, captures, sources, change)
        results["FRESH"] = gate(skill, positive)
        assert results["FRESH"]["exit_code"] == 0
        new_keyboard = captures[KEYBOARD]["native_calls"]
    for tag, make in (("STALE-RUN", lambda dest: stale_run(positive, dest, matrix[STALE]["id"])),
                      ("STALE-FILE", lambda dest: stale_file(positive, dest))):
        release = archive / tag / "release"
        make(release)
        results[tag] = gate(skill, release)
        assert results[tag]["exit_code"] == 1, results[tag]
    write(archive / "results.json", {"skill": SKILL_REV, "baseline": BASE_REV, "old_candidate": digest(old),
                                    "candidate": digest(candidate), "development_failures": [red, green],
                                    "new_receipt_runs": sum(item["native_calls"] for label, item in captures.items()
                                                            if label != KEYBOARD),
                                    "new_keyboard_runs_before_reuse_decision": 0, "extra_keyboard_runs": new_keyboard,
                                    "released_bundle": positive.parent.name, "results": results})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    experiment(args.skill.resolve(), args.archive.resolve())
