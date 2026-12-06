"""Recompute the experiment from the archived input and replay the released Skill."""
import argparse
from pathlib import Path
import shutil
import tempfile

from iteration import (APPROVAL, KEYBOARD, NEW_LINE, OBS, OLD_LINE, PREFIX, STALE, binding_fixture,
                 clone, digest, plan, read, require_skill, write)


def origin(release, requirement, key):
    root = release / "submission"
    approval = read(release / APPROVAL)
    binding = approval["obligations"][requirement]["conditions"][key]["run_binding"]
    raw, pointer = binding["original"].split("#/")
    file = root / raw
    instruction = root / binding["instruction"]
    freeze = instruction.with_name("frozen-plan.json")
    permit = release / binding["execution_approval"]["file"]
    report = read(file)
    observation = report[pointer]
    receipt = report["execution_gate"]
    assert receipt["approval_sha256"] == binding["execution_approval"]["sha256"] == digest(permit)
    assert receipt["instruction_sha256"] == digest(instruction)
    assert receipt["frozen_plan_sha256"] == digest(freeze)
    assert read(freeze)["frozen_at_ns"] == receipt["frozen_at_ns"]
    assert approval["captures"][raw] == digest(file)
    assert observation["run_id"] == binding["run_id"]
    assert receipt["scope"]["candidate"] == observation["candidate"] == report["candidate"]
    assert receipt["scope"]["environment"] == observation["environment"] == report["environment"]
    assert receipt["approved_at_ns"] < receipt["frozen_at_ns"] <= receipt["checked_at_ns"]
    assert receipt["checked_at_ns"] <= report["started_at_ns"] < receipt["expires_at_ns"]
    return observation, (file, instruction, freeze, permit), report


def compare_files(paths, others):
    assert len(paths) == len(others)
    assert all(left.read_bytes() == right.read_bytes() for left, right in zip(paths, others))


def gate_audit(skill, archive, scratch, summary):
    expected = {"BASE": 0, "REUSE": 1, "REVIEW": 1, "FRESH": 0, "STALE-RUN": 1, "STALE-FILE": 1}
    assert set(summary) == set(expected)
    for case, status in expected.items():
        original = archive / case / "release"
        replay = scratch / case / "release"
        clone(original, replay)
        actual = binding_fixture.formal(skill, replay)
        assert actual == summary[case] == read(original.parent / "result.json"), case
        assert actual["exit_code"] == status and actual["snapshot_created"] == (status == 0)
        if status == 0:
            assert (replay / "verified/payload/booking.html").read_bytes() == (original / "staged/booking.html").read_bytes()
    assert "original observation must match" in summary["REUSE"]["stderr"]
    assert "independent observation method and source" in summary["REVIEW"]["stderr"]
    assert "original observation must match" in summary["STALE-RUN"]["stderr"]
    assert "produced artifact bytes differ" in summary["STALE-FILE"]["stderr"]
    return expected


def audit(skill, archive):
    require_skill(skill)
    summary = read(archive / "results.json")
    baseline, reuse, reviewed, fresh, stale_run, stale_file = (
        archive / label / "release" for label in ("BASE", "REUSE", "REVIEW", "FRESH", "STALE-RUN", "STALE-FILE"))
    old = baseline / "staged/booking.html"
    new = archive / "candidate/booking.html"
    assert old.read_bytes().count(OLD_LINE) == 1 and old.read_bytes().replace(OLD_LINE, NEW_LINE, 1) == new.read_bytes()
    assert digest(old) != digest(new)
    assert (digest(old), digest(new)) == (summary["old_candidate"], summary["candidate"])
    assert (fresh / "staged/booking.html").read_bytes() == new.read_bytes()
    requirements_file = archive / "requirements.json"
    matrix = plan(read(requirements_file))
    keyboard = matrix[KEYBOARD]["id"]
    before = read(baseline / "submission/sources/booking.json")
    assert before["W-PATH"] == read(requirements_file)["W-PATH"]
    old_key, old_files, _ = origin(baseline, "W-PATH", keyboard)
    reused_key, reused_files, _ = origin(reuse, "W-PATH", keyboard)
    new_key, _, new_report = origin(fresh, "W-PATH", keyboard)
    assert old_key == reused_key and old_key["candidate"] == digest(old)
    assert old_key["data"] == new_key["data"] and new_key["candidate"] == digest(new)
    assert old_key["run_id"] != new_key["run_id"]
    compare_files(old_files, reused_files)
    assert (reuse / "quality.json").read_bytes() == (reviewed / "quality.json").read_bytes()
    assert read(reuse / "quality.json")["conditions"][keyboard] == read(baseline / "quality.json")["conditions"][keyboard]
    impact = read(archive / "impact-review.json")
    assert impact["keyboard"]["original_sha256"] == digest(old_files[0])
    assert impact["previous_candidate"] == digest(old) and impact["candidate"] == digest(new)
    expected = {example["case"]: example["text"] for example in read(requirements_file)["W-KEY"]["samples"]}
    old_expected = {example["case"]: example["text"] for example in before["W-KEY"]["samples"]}
    developments = []
    for phase, candidate, failures in (("red", old, 3), ("green", new, 0)):
        folder = archive / "development" / phase
        result = read(folder / "result.json")
        assert result["candidate"] == digest(folder / "booking.html") == digest(candidate)
        assert result["requirements_sha256"] == digest(folder / "requirements.json") == digest(requirements_file)
        assert result["exit_code"] == int(failures > 0) and f"# fail {failures}" in result["stdout"]
        developments.append(result["started_at_ns"])
    assert developments[0] < developments[1] < impact["reviewed_at_ns"]
    new_receipts = {}
    for case, text in expected.items():
        key = matrix[case]["id"]
        assert text == PREFIX + old_expected[case]
        after, files, report = origin(fresh, "W-KEY", key)
        from_reuse, earlier, _ = origin(reuse, "W-KEY", key)
        compare_files(files, earlier)
        assert after == from_reuse and after["candidate"] == digest(new)
        assert impact["reviewed_at_ns"] < report["execution_gate"]["approved_at_ns"] < new_report["started_at_ns"]
        assert report["started_at_ns"] < new_report["execution_gate"]["approved_at_ns"]
        assert report["observed"]["browser"] == "Chrome/149.0.7827.55"
        assert after["state"] == matrix[case]["state"]
        assert (fresh / "submission" / after["artifact"]).read_bytes() == text.encode()
        assert (reuse / "submission" / after["artifact"]).read_bytes() == text.encode()
        new_receipts[case] = after["run_id"]
    assert len(set(new_receipts.values())) == 3
    assert {directory.name for directory in (archive / "executions").iterdir()} == {*expected, KEYBOARD}
    for label in (*expected, KEYBOARD):
        assert read(archive / "executions" / label / "result.json")["native_calls"] == 1
    wrong_key = matrix[STALE]["id"]
    wrong, wrong_files, _ = origin(stale_run, "W-KEY", wrong_key)
    historical, historical_files, _ = origin(baseline, "W-KEY", wrong_key)
    compare_files(wrong_files, historical_files)
    assert wrong == historical and wrong["candidate"] == digest(old)
    assert wrong["run_id"] != new_receipts[STALE]
    raw_path = Path("submission") / wrong["artifact"]
    assert (stale_run / raw_path).read_bytes() == (stale_file / raw_path).read_bytes() == old_expected[STALE].encode()
    assert (stale_file / "submission" / OBS).read_bytes() == (fresh / "submission" / OBS).read_bytes()
    with tempfile.TemporaryDirectory() as directory:
        scratch = Path(directory).resolve()
        exits = gate_audit(skill, archive, scratch, summary["results"])
        restored = {}
        for case, packet in (("STALE-RUN", stale_run), ("STALE-FILE", stale_file)):
            suspect = scratch / case / "release"
            differences = [path.relative_to(packet) for path in sorted(packet.rglob("*"))
                           if path.is_file() and path.read_bytes() != (fresh / path.relative_to(packet)).read_bytes()]
            for path in differences:
                shutil.copyfile(fresh / path, suspect / path)
            assert binding_fixture.formal(skill, suspect)["exit_code"] == 0
            restored[case] = [path.as_posix() for path in differences]
    return {"git_skill_revision": summary["skill"], "old_candidate": digest(old), "new_candidate": digest(new),
            "formal_gate_exit_codes": exits, "receipt_runs_reused_between_reuse_and_fresh": new_receipts,
            "historical_keyboard_run": old_key["run_id"], "new_keyboard_run": new_key["run_id"],
            "fresh_keyboard_values_equal_historical": True, "keyboard_same_bytes_in_base_and_reuse": True,
            "files_restored_without_product_rerun": restored, "browser_calls_during_audit": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    output = audit(args.skill.resolve(), args.archive.resolve())
    write(args.archive / "audit.json", output)
