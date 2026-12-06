"""Independently replay the matched release decisions from both archived workflows."""
import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from compare import REVISION, TDD, APPROVAL, binding_fixture, digest, plan, read, write


def verify_mode(skill, archive, label, scratch):
    area = archive/label
    result = read(area/"acceptance.json")
    assert result["skill"] == REVISION
    final = area/"final/release"
    root = final/"submission"
    candidate = area/"candidate/booking.html"
    assert (final/"verified/payload/booking.html").read_bytes() == candidate.read_bytes()
    assert digest(candidate) == result["candidate"]
    contract = read(final/"quality.json")
    approval = read(final/APPROVAL)
    matrix = plan(read(TDD/"requirements.json"))
    assert set(contract["conditions"]) == {item["id"] for item in matrix.values()}
    assert read(root/"review/assessment.json")["release_authorization"] is None

    actual_runs = {}
    for sample,case in matrix.items():
        execution = area/"executions"/sample
        recorded = read(execution/"result.json")
        receipt_path = recorded["receipt"]
        evidence = read(execution/"submission"/receipt_path)
        gate = evidence["execution_gate"]
        assert gate["approved_at_ns"] < gate["frozen_at_ns"] <= gate["checked_at_ns"] <= evidence["started_at_ns"]
        assert evidence["started_at_ns"] < gate["expires_at_ns"] and evidence["candidate"] == result["candidate"]
        assert list(evidence["action"]["assertion"]["conditions"]) == [case["id"]]
        assert recorded["unapproved"]["exit"] != 0 and recorded["native_calls"] == 1
        binding = approval["obligations"][case["requirement"]]["conditions"][case["id"]]["run_binding"]
        assert binding["run_id"] == recorded["run_id"] == result["frozen_runs"][sample]
        assert (root/receipt_path).read_bytes() == (execution/"submission"/receipt_path).read_bytes()
        actual_runs[sample] = recorded["run_id"]
    assert result["formal_browser_invocations"] == len(actual_runs) == 4
    assert result["keyboard_reused_run"] == actual_runs["keyboard-ci"]

    incomplete = area/"keyboard-only/release"
    assert (incomplete/"submission/evidence/keyboard-ci.json").read_bytes() == (
        root/"evidence/keyboard-ci.json").read_bytes()
    for field in ("frozen-plan.json","instruction.json"):
        path = "execution/keyboard-ci/"+field
        assert (incomplete/"submission"/path).read_bytes() == (root/path).read_bytes()
    path = "run-approvals/keyboard-ci.json"
    assert (incomplete/path).read_bytes() == (final/path).read_bytes()
    wrong = area/"wrong-receipt/release"
    assert read(wrong/"submission/review/assessment.json")["decision"] == "pass"
    proof = "downloads/booking-527/receipt.txt"
    assert (wrong/"submission"/proof).read_bytes() == b"BOOKED-002"
    assert digest(wrong/"submission"/proof) == read(wrong/APPROVAL)["captures"][proof]
    assert (root/proof).read_bytes() == b"BOOKED-527"
    decisions = {"final":(final,result["gate"]["final"],0),
                 "missing_receipt":(incomplete,result["gate"]["keyboard_only"],1),
                 "wrong_receipt":(wrong,read(wrong.parent/"result.json"),1)}
    statuses = {}
    for name,(original,known,code) in decisions.items():
        release = scratch/label/name/"release"
        shutil.copytree(original,release,ignore=shutil.ignore_patterns("verified"))
        again = binding_fixture.formal(skill,release)
        assert again == known and again["exit_code"] == code
        statuses[name] = code
    return {"candidate":result["candidate"],"formal_runs":actual_runs,"formal_gate_exits":statuses,
            "keyboard_reused_run":result["keyboard_reused_run"]},contract


def audit(skill, archive):
    tdd = read(archive/"tdd/audit.json")
    assert [tdd["development"][phase]["component_failures"] for phase in ("red","green","refactor")] == [2,0,0]
    assert [tdd["development"][phase]["browser_assertion"] for phase in ("red","green","refactor")] == [1,0,0]
    assert tdd["formal_results"]["green"]["exit_code"] == tdd["formal_results"]["refactor"]["exit_code"] == 1
    assert tdd["retrospective_approval_rejected"]["exit_code"] == 1
    with TemporaryDirectory(prefix="booking-mode-audit-") as temp:
        left, left_contract = verify_mode(skill,archive,"tdd",Path(temp).resolve())
        right, right_contract = verify_mode(skill,archive,"standard",Path(temp).resolve())
    assert left["candidate"] == right["candidate"] == read(archive/"standard/intake.json")["candidate"]
    assert left_contract == right_contract
    assert not (set(left["formal_runs"].values()) & set(right["formal_runs"].values()))
    assert all(not (archive/"standard"/stage).exists() for stage in ("red","green","refactor"))
    left.update({"development_browser_runs":3,"development_component_failures":[2,0,0],
                 "older_candidate_exit":tdd["formal_results"]["green"]["exit_code"],
                 "unapproved_development_exit":tdd["formal_results"]["refactor"]["exit_code"],
                 "late_approval_exit":tdd["retrospective_approval_rejected"]["exit_code"]})
    right["development_browser_runs"] = 0
    return {"tdd":left,"standard":right,"shared_quality_contract":True,"browser_calls_during_audit":0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    write(args.archive/"audit.json",audit(args.skill.resolve(),args.archive.resolve()))
