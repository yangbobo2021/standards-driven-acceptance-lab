"""Recheck archived test history, approved run scope and release decisions."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from acceptance import APPROVAL, OBS, binding_fixture, plan
from develop import HERE, LAB, digest, read, write


def git_bytes(revision, file):
    return subprocess.check_output(["git","show",f"{revision}:booking-tdd-acceptance/{file}"],cwd=LAB)


def development(archive):
    stages = {}
    stamp = None
    for name in ("red","green","refactor"):
        area = archive/name
        meta = read(area/"manifest.json")
        test = read(area/"component.json")
        browser = read(area/"browser.json")
        candidate = area/"booking.html"
        assert digest(candidate) == meta["candidate"] == test["candidate"] == browser["candidate"]
        assert browser["started_at_ns"] >= meta["component_started_at_ns"]
        assert stamp is None or meta["component_started_at_ns"] > stamp
        stamp = browser["started_at_ns"]
        assert git_bytes(meta["source_revision"],"booking.html") == candidate.read_bytes()
        assert sha256(git_bytes(meta["source_revision"],"requirements.json")).hexdigest() == meta["requirements_sha256"]
        assert sha256(git_bytes(meta["source_revision"],"receipt.test.cjs")).hexdigest() == meta["test_sha256"]
        assert test["exit"] == browser["assertion_exit"] == int(name == "red")
        assert "# tests 3" in test["stdout"] and f"# fail {2 if name == 'red' else 0}" in test["stdout"]
        repeated = subprocess.run(["node","--test-reporter=tap",str(HERE/"receipt.test.cjs"),str(candidate)],
                                  capture_output=True,text=True,check=False)
        assert repeated.returncode == test["exit"]
        assert "# tests 3" in repeated.stdout and f"# fail {2 if name == 'red' else 0}" in repeated.stdout
        file = area/"downloads/receipt.txt"
        assert digest(file) == browser["actual"]["sha256"]
        actual = file.read_text()
        assert actual == ("BOOKED-001" if name == "red" else "BOOKED-527")
        stages[name] = {"candidate":meta["candidate"],"component_failures":2 if name=="red" else 0,
                        "browser_assertion":browser["assertion_exit"],"downloaded":actual,
                        "tests_sha256":meta["test_sha256"]}
    assert len({stage["candidate"] for stage in stages.values()}) == 3
    assert len({stage["tests_sha256"] for stage in stages.values()}) == 1
    return stages


def replay_release(skill, archive, scratch, results, matrix):
    locations = {"keyboard_only":archive/"keyboard-only/release","green":archive/"controls/green/release",
                 "refactor":archive/"controls/refactor/release","final":archive/"final/release"}
    for name, archived in locations.items():
        copy = scratch/name/"release"
        shutil.copytree(archived,copy,ignore=shutil.ignore_patterns("verified"))
        assert binding_fixture.formal(skill,copy) == results["gate"][name],name

    # Even an otherwise valid approval and freeze from a later run cannot authorize the developer start.
    late = scratch/"late-authority/release"
    shutil.copytree(locations["refactor"],late)
    rule = matrix["booking-527"]
    approved = read(late/APPROVAL)
    condition = approved["obligations"]["W-KEY"]["conditions"][rule["id"]]
    ref = condition["run_binding"]["original"].split("#")[0]
    source = read(locations["final"]/"submission"/ref)
    prior = read(late/"submission"/ref)
    assert prior["started_at_ns"] < source["execution_gate"]["approved_at_ns"]
    prior.update(action=source["action"],execution_gate=source["execution_gate"])
    write(late/"submission"/ref,prior)
    approved["captures"][ref] = digest(late/"submission"/ref)
    write(late/APPROVAL,approved)
    blocked = binding_fixture.formal(skill,late)
    assert blocked["exit_code"] != 0 and not blocked["snapshot_created"]
    assert "actual start must be at or after the gate check" in blocked["stderr"]
    return blocked


def audit(skill, archive):
    stages = development(archive)
    results = read(archive/"acceptance.json")
    revision = subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip()
    assert results["skill"] == revision and results["candidate"] == stages["refactor"]["candidate"]
    assert results["candidate"] == digest(archive/"candidate/booking.html")
    matrix = plan(read(HERE/"requirements.json"))
    authority = read(archive/"final/release"/APPROVAL)
    pending = read(archive/"keyboard-only/release"/APPROVAL)
    assert pending["obligations"]["W-PATH"] == authority["obligations"]["W-PATH"]
    finals = archive/"final/release/submission"
    pending_files = archive/"keyboard-only/release/submission"
    for item in ("evidence/keyboard-ci.json","execution/keyboard-ci/instruction.json","execution/keyboard-ci/frozen-plan.json"):
        assert (finals/item).read_bytes() == (pending_files/item).read_bytes()
    permit = Path("run-approvals/keyboard-ci.json")
    assert (finals.parent/permit).read_bytes() == (pending_files.parent/permit).read_bytes()
    details = {}
    for label,rule in matrix.items():
        area = archive/"executions"/label
        submitted = area/"submission"
        file = read(area/"result.json")
        runtime = read(submitted/file["receipt"])
        assert runtime["candidate"] == results["candidate"]
        assert file["run_id"] == results["frozen_runs"][label]
        gate = runtime["execution_gate"]
        assert gate["approved_at_ns"] < gate["frozen_at_ns"] <= gate["checked_at_ns"] <= runtime["started_at_ns"]
        assert runtime["started_at_ns"] < gate["expires_at_ns"]
        assert list(runtime["action"]["assertion"]["conditions"]) == [rule["id"]]
        assert file["preflight"]["exit"] == 0 and file["unapproved"]["exit"] != 0 and file["native_calls"] == 1
        approved = authority["obligations"][rule["requirement"]]["conditions"][rule["id"]]["run_binding"]
        assert approved["run_id"] == file["run_id"]
        assert digest(finals/file["receipt"]) == digest(submitted/file["receipt"])
        details[label] = {"run_id":file["run_id"],"candidate":runtime["candidate"],
                          "actual_start_ns":runtime["started_at_ns"],"approved_ns":gate["approved_at_ns"],
                          "frozen_ns":gate["frozen_at_ns"]}
    assert results["formal_browser_invocations"] == len(matrix) == 4
    assert results["keyboard_reused_run"] == details["keyboard-ci"]["run_id"]
    with TemporaryDirectory(prefix="tdd-audit-") as tmp:
        late = replay_release(skill,archive,Path(tmp).resolve(),results,matrix)
    return {"development":stages,"formal_runs":details,"formal_results":results["gate"],
            "retrospective_approval_rejected":late,"keyboard_run_reused":results["keyboard_reused_run"],
            "browser_calls_during_audit":0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    write(args.archive/"audit.json",audit(args.skill.resolve(),args.archive.resolve()))
